# Contexto do projeto para o agente (Claude Code)

Este ficheiro é lido pelo agente no início de cada sessão. Mantém-no atualizado: quando uma decisão muda, muda aqui também.

## O projeto

MetroIsJustABus: sistema distribuído para uma rede urbana de autocarros (consulta da rede e horários, perturbações, bilhetes e validação, lotação, subscrições e notificações). Projeto da unidade curricular Engenharia de Software Automatizada, 2026/2027.

- Requisitos: `docs/requisitos/especificacao-requisitos-m1.pdf` (RF-xx funcionais, RNF-xx não funcionais, A-xx pressupostos).
- Enunciado: `docs/enunciado/enunciado-v1.0.pdf`.

## Arquitetura

| Componente | Pasta | Porta em dev | Responsabilidade |
| --- | --- | --- | --- |
| Core | `services/core/` | 8000 | Rede, linhas, paragens, horários, viagens, perturbações, lotação |
| Bilhetes | `services/bilhetes/` | 8001 | Tipos de bilhete, compra, estados, validação |
| Notificações | `services/notificacoes/` | 8002 | Subscrições, preferências, envio de notificações |
| Web App | `services/web/` | 8003 (nginx no contentor; 5173 com `npm run dev`) | React (SPA). Sem lógica de negócio: só chama as APIs |
| Identidade | Keycloak | 8080 | Contas, login, papéis `passageiro`, `staff`, `administrador` e `validador` (só no cliente `validador`, #86). Realm em `deploy/dev/keycloak/` |
| Broker | RabbitMQ | 5672 (só `127.0.0.1` no dev) / 15672 | Eventos entre serviços |
| Métricas | Prometheus | 9090 (só `127.0.0.1`, túnel SSH) | Recolhe os serviços (porta interna 9000) e o RabbitMQ (15692); regra de alerta. Em `deploy/dev/prometheus/` |
| Painéis | Grafana | 3000 (só `127.0.0.1`, túnel SSH) | Fonte de dados e painel em provisioning. Em `deploy/dev/grafana/` |
| Monitorização em produção | Prometheus e Grafana | 9090 / 3000 (só `127.0.0.1` da metro-prod) | Projeto próprio `metro-observabilidade` (#139): `deploy/prod/docker-compose.observabilidade.yml`, `deploy/prod/prometheus/prometheus.yml`, `observabilidade.sh` e workflow `observabilidade-prod.yml` |

Regras da arquitetura:

- Cada serviço tem a sua própria base de dados PostgreSQL. Nenhum serviço lê a base de dados de outro.
- REST quando quem chama precisa da resposta; eventos (RabbitMQ) nos restantes casos.
- Eventos: `PerturbaçãoAlterada`, `HorarioAlterado` (#91), `RedeAlterada` (#91), `ViagemCancelada` (Core); `BilheteEmitido`, `BilheteValidado` (Bilhetes). O Core consome o `BilheteValidado` (lotação, #93); as Notificações consomem os três do Core (#96).
- Todos os eventos seguem a convenção em `docs/convencao-eventos.md` (exchange, routing keys, envelope, correlation_id, idempotência e versões).
- Publicação de eventos pelo padrão outbox; entrega pelo menos uma vez; consumidores idempotentes.
- Pedidos de compra com chave de idempotência (RF-23).
- Os serviços validam o token JWT emitido pelo Keycloak nos endpoints protegidos (ver "Autenticação e autorização").
- Todos os serviços expõem `GET /health` (RNF-12) e `GET /version` com o SHA do commit (RNF-17).

## Produção (`deploy/prod/`, VM `metro-prod`, 10.17.0.204)

- Runner `[self-hosted, prod]`. Imagens do GHCR pela etiqueta do SHA, nunca construídas na VM.
- O nginx é a única porta exposta. HTTPS na 443 (#106, `nginx/conf.d/metro_https.conf`) com um certificado de uma autoridade própria (mkcert, no portátil do Diogo; só os computadores com o `rootCA.pem` instalado confiam; sem HSTS enquanto for o do mkcert). Portas do contentor: 8443 → 443 (rotas), 8081 → 80 (`/health` e 301 para HTTPS) e 8080 → só `127.0.0.1:8080` da VM (rotas em HTTP: `CORE_URL`, healthcheck, verificações do `arrancar.sh` e do `bluegreen.sh`). O nginx corre com `user: ${NGINX_USER}` = UID do dono do `~/metroisjustabus-prod/certs/privkey.pem` (600) e o grupo 0; o `arrancar.sh` escreve-o no `.env` e recusa (com `https://`) certificados em falta, chave não 600, do root ou `certs` dentro do checkout. Com `http://` (testes) não carrega o `metro_https.conf`. Rotas: `/` Web App, `/api/core/`, `/api/bilhetes/`, `/api/notificacoes/` (prefixo tirado) e `/auth/` Keycloak.
- Os destinos dos serviços: o `destinos.conf` da pasta fixa é o `nginx/destinos-bluegreen.conf`, que inclui o `nginx/cores/ativas.conf` (gerado só pelo `bluegreen.sh`). Os upstreams usam `resolve` (RNF-01): o nginx não depende de nenhum serviço, e um serviço em baixo só dá erro nas suas rotas.
- Keycloak em `start` com base própria (`keycloak-db`). O realm vem de `deploy/dev/keycloak/` (o `arrancar.sh` troca os URLs do cliente `web`) e só é importado no primeiro arranque; em todos os arranques o `deploy/prod/urls-cliente-web.sh` (#106) põe os URLs do cliente `web` iguais ao `URL_PUBLICO`, com o `kcadm.sh`, no lugar. Nunca usar `partialImport` com `OVERWRITE`: tira os papéis aos utilizadores (ver o README).
- Segredos: segredos do repositório `PROD_*`, escritos pelo `arrancar.sh` em `~/metroisjustabus-prod/.env` (600) na VM. O arranque é feito pelo workflow `arranque-prod.yml` (só `workflow_dispatch`, só os três membros do grupo). Com SHAs antigos desfaz promoções: correr sempre com os SHAs em produção (`docker compose -f docker-compose.yml -f docker-compose.cores.yml ps` na pasta fixa, nas cores ativas).
- Blue-green (#77, RNF-16): **ativo** a partir do primeiro arranque depois do merge da ativação. `deploy/prod/bluegreen.sh` com `docker-compose.cores.yml` (cores `<serviço>-blue`/`-green`, linhas `<SERVIÇO>_<COR>_IMAGE`; os serviços base são só o modelo e não se arrancam). Verifica a cor nova pela rede interna antes da troca, troca por `nginx -t` + reload, observa pela frente e faz rollback automático. As migrações têm de servir as duas versões (expand/contract). Desenho, trinco, ativação, cópias e reversão: `deploy/prod/BLUEGREEN.md`.
- Arranque (`arrancar.sh`, #76/#77): na ativação (o `destinos.conf` da pasta ainda sem o `cores/ativas.conf`), primeiro as cópias em `~/metroisjustabus-prod/copias/antes-ativacao-<UTC>/` (`.env`, compose, `destinos.conf` e `pg_dump -Fc` das 4 bases; pasta 700, ficheiros 600, fora de todas as montagens). Depois: configuração (com o `docker-compose.cores.yml`), `bluegreen.sh --gerar-inicial`, `.env` com as 8 linhas das cores (a ativa com o SHA dado, a inativa mantém a sua), infraestrutura, `migrar.sh` do Core e do Bilhetes, cores ativas, `destinos.conf` do blue-green (`nginx -t` + reload; na ativação repõe o anterior se a verificação falhar) e, no fim, `compose rm -sf` dos contentores sem cor. Usa o mesmo trinco do `bluegreen.sh`. Opções só para os testes: `--projeto`, `--compose-extra`, `--imagem-local`, `--url-local`, `--registo`.
- Promoção de um serviço: `promover-prod.yml` (só `workflow_dispatch`: `servico`, `sha`, `simular_falha`). Confirma, fora da VM, que o SHA tem um run com sucesso de `ci-cd-<serviço>.yml` na `main`. No core e no bilhetes, o `deploy/prod/preparar-migracoes.sh <sha> <destino>` extrai (`git archive`, para `$RUNNER_TEMP`) o `migrar.sh` e os scripts desse SHA e recusa um SHA anterior à #76; depois corre o `bluegreen.sh` com `--migracoes` e `--migrar` desse destino. O `promover.sh` foi removido (fica na etiqueta `prod-antes-ativacao`, para a reversão). Cada troca e rollback fica numa linha de `~/metroisjustabus-prod/historico-promocoes.jsonl` (com `acao`, `cor_anterior`, `cor_nova`) e no resumo do job (métricas DORA). A promoção não copia configuração: isso é só no arranque.
- Rollback manual: `rollback-prod.yml` (só o input `servico`), que corre `bluegreen.sh --rollback` (`acao: rollback_manual`). Workflow próprio, porque não tem SHA nem o job de verificação.
- Provas fora de produção: `bash deploy/prod/testes-bluegreen/testar.sh` (troca e rollback, só o Core) e `bash deploy/prod/testes-bluegreen/testar-ativacao.sh` (a ativação, casos a a e; projetos e label `metro.testes=<ATIVACAO_ETIQUETA>` próprios; precisa do histórico Git em `ATIVACAO_REPO`).
- A verificação de quem lança está só em `autorizar-prod.yml` (workflow reutilizável, usado pelos três). Os três workflows de produção usam o grupo de concurrency `producao`.
- No nginx de produção, o `access_log` vai dentro de cada `server` (no `http` somava-se ao da imagem e duplicava as linhas).

## Stack

- Python 3.13, FastAPI, pytest, ruff, psycopg 3, PostgreSQL 16 (`postgres:16.16` em dev, prod, nos testes de integração do Core e do Bilhetes, nos testes das migrações (`deploy/dev/testes-migracoes/compose.yml`), workflows e scripts locais; etiqueta exata, mudada em todos ao mesmo tempo).
- RabbitMQ `rabbitmq:4.1.8-management` em dev, prod e nos testes de integração do Core e do Bilhetes (scripts locais, `ci-cd-core.yml` e `ci-cd-bilhetes.yml`): etiqueta exata, mudada em todos ao mesmo tempo. Cliente AMQP: `pika==1.5.0` (versão fixa).
- Web App: React com Vite, ESLint, Playwright.
- Docker com Dockerfile em três etapas (`base`, `teste`, `final`) e Docker Compose.
- GitHub Actions com runners self-hosted; imagens no GHCR (`ghcr.io/fandango29/metroisjustabus-<serviço>`).
- Web App (#55): `react-router` e todas as dependências com versão exata. A Web App só chama caminhos relativos `/api/<serviço>/...`, sem CORS. Encaminham-nos o proxy do Vite em `npm run dev` (`CORE_URL`, por omissão `http://localhost:8000`), o `nginx.conf` do contentor na metro-dev (`core:8000`, resolvido em cada pedido) e o nginx da frente na produção. Pedidos só por `src/api/cliente.js` (erros, tempo limite, `X-Correlation-ID`); IDs nos caminhos só por `segmento()`; texto das APIs nunca como HTML. Estrutura, como correr e como acrescentar páginas: `services/web/README.md`.
- Login da Web App (#29, RF-50): `keycloak-js` (versão fixa), só em `src/autenticacao/sessaoKeycloak.js`. Authorization Code com PKCE S256 no cliente `web`; "Criar conta" é o registo do Keycloak. Tokens só em memória; check-sso silencioso (`public/silent-check-sso.html`, sem scripts inline); renovação 30 s antes de expirar; logout por POST. O `Authorization` só vai para `/api/...` do mesmo site (`definirAutenticacao` no `api/cliente.js`); um 401 renova e repete uma vez. Páginas com sessão ou papel: `RotaProtegida` (`papel="passageiro"`/`"staff"`), sempre com os serviços a validar o token. O Keycloak lê-se do `/config.json` em runtime: produção `/auth` (omissão do `Dockerfile`), metro-dev `WEB_KEYCLOAK_URL=:8080` (host da página, sem IP), `npm run dev` `KEYCLOAK_URL` (omissão `http://localhost:8080`). Só funciona em contexto seguro (HTTPS ou `localhost`): por HTTP num IP o login fica "indisponível" e as páginas públicas funcionam. O nginx do contentor é um template (envsubst só de `WEB_*`) com CSP mínima (`script-src 'self'`, `frame-ancestors 'self'`). Detalhes: `services/web/README.md`, "Login".
- Bilhetes na Web App (#61, RF-20, RF-22 a RF-26): `/bilhetes` (público, tipos), `/bilhetes/comprar?tipo=<id>`, `/meus-bilhetes` e `/meus-bilhetes/<id>` (os três com `RotaProtegida papel="passageiro"`); "Os meus bilhetes" no menu só com o papel. Pedidos em `src/api/bilhetes.js`, por `/api/bilhetes/...`: proxy do Vite (`BILHETES_URL`, omissão `http://localhost:8001`) e `nginx.conf` do contentor (`bilhetes:8000`, resolvido em cada pedido); a produção já encaminhava. O POST é o `enviarJson` do `cliente.js` (devolve `{estado, dados}`; 402 → `pagamento_recusado`, 409 → `conflito`; com sessão, `cache: 'no-store'`). Preços em cêntimos até ao ecrã (`utils/bilhetes.js` monta o decimal em texto para o `Intl`, nunca `float`); validade lida do texto em hora de Lisboa. Chave de idempotência: `crypto.randomUUID` uma por tentativa, só num `ref`; mantém-se depois de `rede`/`tempo`/`servidor` (`chaveContinuaDepoisDe`) e é nova depois de uma resposta certa ou ao mudar de tipo; botão desativado com guarda síncrona. A Web App nunca manda `simular_falha_pagamento`. O código do bilhete só aparece no corpo do detalhe (texto e QR do `qrcode-generator`, versão exata, desenhado pelo React em SVG): nunca na lista, no título, em caminhos/queries, no `state` do router, no storage nem em logs. O teste manual com login é no portátil (Keycloak local; na metro-dev o login não funciona sem HTTPS): `services/web/README.md`, "Testar a compra e os meus bilhetes no portátil".
- Tema e menu da Web App (#70): cores, cantos e sombras só em `src/estilos/tema.css` (variáveis); o `src/estilos/app.css` usa só `var(--…)`, exceto o QR, sempre preto sobre branco (o `estilos.test.js` falha com uma cor literal). Botão da ação principal `.botao` (âmbar). As pastilhas de estado mantêm sempre o texto e o símbolo. Menu lateral em `componentes/MenuLateral.jsx` (`<dialog>` com `showModal()`; o jsdom usa o substituto do `setupTests.js`). Entradas só em `src/navegacao.js` (grupos Viajar, Bilhetes, Gestão, Conta; `papel` opcional; grupos vazios não aparecem): só páginas que existem em `rotas.jsx`, e esconder não substitui a `RotaProtegida`. Detalhes: `services/web/README.md`, "Tema e menu".
- Atividade de validação na Web App (#88, RF-35): `/gestao/validacoes` (`RotaProtegida papel="staff"`, grupo Gestão); filtros no URL, `desde`/`ate` em hora de Lisboa (`utils/horas.js` `instanteDeLisboa`), `ate` exclusivo; paginação com `tem_seguinte`; nunca o código do bilhete. Detalhes: `services/web/README.md`.
- Subscrições, notificações e lotação na Web App (#94, sessão 1, RF-42, RF-52 a RF-54, RF-61): `/subscricoes` (subscrições, formulário e preferências) e `/notificacoes` (`?pagina=N`, "Mais antigas"), ambas com `RotaProtegida papel="passageiro"` e no grupo Conta do menu. Pedidos em `src/api/notificacoes.js` por `/api/notificacoes/...`: proxy do Vite (`NOTIFICACOES_URL`, omissão `http://localhost:8002`) e `nginx.conf` do contentor (`notificacoes:8000`); a produção já encaminhava. `cliente.js` ganhou `substituirJson` (PUT) e `apagar` (DELETE, 204 sem corpo). `BotaoSubscrever` (linha, paragem, viagem) só com o papel passageiro; `Ocupacao` (RF-42) na página da viagem só com o papel staff. - Gestão da rede e dos horários na Web App (#94, sessão 2, RF-15 a RF-17, RF-40): `/gestao/rede` (`RotaProtegida papel="staff"`, entrada "Gestão da rede" no grupo Gestão), quatro cartões em `componentes/gestao/` (Paragens, Linhas, Tipos de dia e calendário, Viagens) e pedidos em `src/api/gestao.js` (POST, PATCH e PUT; `alterarJson` novo no `cliente.js`). Desativar pede confirmação na página (`BotaoDesativar`, "Confirmar desativação"), nunca `window.confirm`. As escritas pedem `fraseNoConflito`: só aí o 409 traz a frase do Core (nos bilhetes continua sem ela). As listas vêm das leituras do staff do Core (só `staff`, incluem o desativado): `GET /gestao/paragens` (`{id, nome, ativa}`), `GET /gestao/tipos-dia` (`{tipos_dia, excecoes}`) e `GET /gestao/viagens?linha_id=` (todas as viagens da linha, de todos os tipos de dia, com `capacidade`, `ativa` e as horas HH:MM; sem `linha_id` 422, linha inexistente 404). A página não guarda nada na sessão: recarrega depois de cada escrita. O tipo de dia escolhe-se numa lista. O `GET /linhas` não diz se a linha está ativa: a página usa o 404 do horário de hoje (A-15).
- Perturbações na Web App (#161, RF-10, RF-11): `/gestao/perturbacoes` (`RotaProtegida papel="staff"`, grupo Gestão); escritas em `api/gestao.js`, formulário em `utils/perturbacaoFormulario.js` (o PATCH leva só o que mudou). As não encerradas com o fim previsto já passado vêm do histórico (RF-14), todas as páginas. Detalhes: `services/web/README.md`, "Gerir perturbações".
- Testes ponta a ponta da Web App (#89, RNF-19): Playwright (`@playwright/test` 1.65.2, versão exata) em `services/web/e2e/`, projetos `telemovel` (360×640) e `computador` (1280×800); verificação comum em `e2e/apoio.js` (h1, sem deslocamento horizontal, menu). Conjunto `publico` no CI (job `testes-e2e` do `servico.yml`, só `main` e web, imagem `mcr.microsoft.com/playwright:v1.65.2-noble`, mudada com o `package.json`); conjunto `sessao` só no portátil (login exige HTTPS ou localhost), credenciais em `E2E_PASSAGEIRO_*` e `E2E_STAFF_*`, sem trace nem vídeo. Detalhes: `services/web/README.md`, "Testes ponta a ponta".
- Web App: imagem final com nginx (`/health` e `/version` servidos pelo nginx); a pipeline usa os inputs `comando_lint` e `comando_testes` do `servico.yml` (`npm run lint`, `npm run test:cobertura`); os serviços Python usam os valores por omissão (`ruff check .`, `pytest -v --cov=app --cov-report=term-missing --cov-fail-under=70`).
- Cobertura de testes (RNF-18): mínimo de 70% por serviço, medido pelo pytest-cov (pasta `app/`) e pelo Vitest (`@vitest/coverage-v8`, todo o `src/`, limites em `vite.config.js`). A pipeline falha abaixo do limite e põe a percentagem no resumo do job. Abaixo do limite acrescentam-se testes; não se baixa o limite nem se excluem ficheiros.
- Testes de integração do Core (#52): `services/core/tests/integracao/`, marcador `integracao`. Só correm com `TESTES_DATABASE_URL` (base `metro_testes`; a fixture recusa apagar o esquema noutra base) e são saltados sem ela; o `DATABASE_URL` só é definido pela fixture, por isso os unitários continuam em memória. Antes de cada teste, o esquema é recriado com os scripts de `deploy/dev/init-db` por ordem (`TESTES_INIT_DB` aponta para a pasta). A fixture `dois_modos` corre a mesma função em memória e na base, para comparar os resultados. Na pipeline, só o `ci-cd-core.yml` passa os inputs `init_db_testes` e `imagem_postgres_testes` ao `servico.yml`: PostgreSQL descartável numa rede própria (label `metro.testes=core`, sem porta publicada, password gerada no job), sempre removido no fim. A cobertura do Core inclui a integração.
- Testes de integração do Bilhetes (#25): iguais aos do Core, em `services/bilhetes/tests/integracao/`, com os scripts de `deploy/dev/init-db-bilhetes`. O `ci-cd-bilhetes.yml` também passa `init_db_testes`, `imagem_postgres_testes` e, desde a #59, `imagem_rabbitmq_testes` (label `metro.testes=bilhetes`). Script local, também com o RabbitMQ: `bash services/bilhetes/scripts/testes-integracao.sh` (label `metro.testes=bilhetes-local`). A imagem `postgres:16.16` está também neste workflow.
- Testes do relay com o RabbitMQ real (#16 no Core, #59 no Bilhetes): `tests/integracao/test_integracao_rabbitmq.py` de cada serviço, com os auxiliares partilhados de `tests/integracao/apoio_rabbitmq.py` e `TESTES_RABBITMQ_URL`. São saltados sem `TESTES_DATABASE_URL`, como os outros; com a base mas sem o broker, falham (nunca são saltados). O `ci-cd-core.yml` e o `ci-cd-bilhetes.yml` passam `imagem_rabbitmq_testes` ao `servico.yml`: um RabbitMQ descartável na rede do PostgreSQL de testes, com a mesma label, sem porta publicada e com password gerada e mascarada, sempre removido no fim. O tmpfs é `uid=999` e o diagnóstico corre com `docker exec -u rabbitmq`: como root, cria o cookie do Erlang antes do broker e ele não arranca. Para "parar o broker", o teste liga o relay por um proxy TCP seu e fecha-o; o contentor nunca é tocado (o contentor de testes não tem acesso ao Docker).
- A pipeline (`servico.yml`) corre na VM Linux `metro-dev` (runner `[self-hosted, dev]`, `shell: bash`); o deploy de dev usa `deploy/dev/deploy.sh`. O `deploy/dev/deploy.ps1` mantém-se para uso em Windows (não garante o RabbitMQ).
- Testes de sistema (#75): `tests-sistema/` (pytest + httpx, imagem própria `python:3.13.18-slim`), job "Testes de sistema em dev" do `servico.yml` depois do `deploy-dev`, só na `main`, com `--network host --read-only --cap-drop ALL` e sem segredos. Só leituras e sem login: `/health`, `/version` com o SHA do run, consultas públicas, SPA e `/config.json`, e 401 nas rotas protegidas sem token válido. Cada `ci-cd-<serviço>.yml` tem `concurrency` por serviço (sem cancelar o run em curso). Ver `tests-sistema/README.md`.
- Antes de cada serviço, o `deploy.sh` garante o RabbitMQ (`up -d --no-build --wait rabbitmq`, sem o recriar se a configuração não mudou) e confirma que o utilizador `metro` entra com o segredo `RABBITMQ_PASSWORD` (obrigatório em todos os deploys, só letras e números). O compose de dev monta o `RABBITMQ_URL` (`amqp://metro:…@rabbitmq:5672/`) no Core, no Bilhetes e nas Notificações. Só o Core (#16) e o Bilhetes (#59) o usam para publicar (relay do outbox) e as Notificações (#96) para consumir; nunca o escrevem nos logs. O compose de produção monta-o no Core, no Bilhetes e nas Notificações (antes de promover o primeiro Bilhetes da #59, um arranque com os SHAs em produção; ver `deploy/prod/README.md`). Ver `deploy/dev/README.md`.

## Comandos

Testes e lint de um serviço Python (exemplo para o Core), tal como a pipeline os corre:

```bash
docker build --target teste -t core-testes services/core
docker run --rm core-testes ruff check .
docker run --rm core-testes pytest -v --cov=app --cov-report=term-missing --cov-fail-under=70
```

Testes do Core com os de integração, contra um PostgreSQL e um RabbitMQ descartáveis (Linux ou Git Bash). Cria os contentores e uma rede com nome próprio e label `metro.testes=core-local`, gera as passwords, não publica portas, não lê nenhum `.env` e remove tudo no fim, também quando os testes falham. Os argumentos extra vão para o pytest:

```bash
bash services/core/scripts/testes-integracao.sh
bash services/core/scripts/testes-integracao.sh tests/integracao -k rf11
```

Ambiente de dev completo:

```bash
cd deploy/dev
docker compose up -d --build
```

## Migrações do esquema (#76)

- O esquema do Core (`deploy/dev/init-db/`), do Bilhetes (`deploy/dev/init-db-bilhetes/`) e das Notificações (`deploy/dev/init-db-notificacoes/`, #92) é aplicado pelo `deploy/dev/migrar.sh --servico core|bilhetes|notificacoes`, que o `deploy.sh` corre antes de recriar o serviço (se falhar, o deploy para e a versão anterior continua). O compose de dev já não monta estas pastas no `initdb.d`. No portátil, depois do `up`, corre-se o `migrar.sh` à mão.
- Tabela de controlo `esquema_migracoes` (nome, checksum SHA-256 do texto sem `\r`, data, modo `aplicada`/`linha de base`). Cada script corre numa transação com o seu registo. A validação (nomes, `BEGIN`/`COMMIT` de topo, checksums) é feita antes de aplicar o que quer que seja.
- **Nunca editar um script aplicado** (nem os comentários): cria-se o seguinte (Core `07`+, Bilhetes `06`+, Notificações `04`+), sem `BEGIN`/`COMMIT` de topo, sem `CREATE INDEX CONCURRENTLY`, e compatível com a versão anterior do serviço (corre antes dela sair, e o rollback não a desfaz).
- Dados de demonstração (#153): `init-db/06-dados-demo.sql` acrescenta as linhas L3 a L6 (um sentido), as paragens P21 a P46 e viagens de hora a hora (06:00–23:00, três tipos de dia). Só INSERT num comando: sequências, viagens e horas só nas linhas inseridas agora (nunca toca na L1/L2 nem numa L3–L6 já existente; correr outra vez não faz nada). A fixture de integração (`base_testes.preparar_esquema`) **não o aplica** (a base comum compara-se com `app/dados.py`); testado em `tests/integracao/test_integracao_dados_demo.py`, que o aplica por cima.
- Linha de base: sem tabela de controlo, os scripts anteriores ao mecanismo são detetados pelo efeito no esquema (lista fixa no `migrar.sh`) e registados sem correr. Nas Notificações a lista é vazia: o `01-notificacoes.sql` só tem comentários (nada a detetar), por isso corre sem efeito e fica registado. Estado parcial ou fora de ordem dá erro sem escrever nada.
- Testes: `bash deploy/dev/testes-migracoes/testar.sh` (projeto compose próprio, `--env-file` falso, tmpfs, label `metro.testes=<MIGRACOES_ETIQUETA>`), também no job de testes do `servico.yml` do Core e do Bilhetes. Produção: o mesmo `migrar.sh`, no `arrancar.sh` e em cada promoção (`bluegreen.sh`, com os scripts do SHA promovido); o compose de produção também já não monta o `init-db`, o `init-db-bilhetes` nem o `init-db-notificacoes` (o `arrancar.sh` migra os três; o `promover-prod.yml` usa o `preparar-migracoes.sh --servico <s>` também nas notificações). Ver `deploy/prod/README.md`, "Migrações automáticas". Detalhes: `deploy/dev/README.md`, "Migrações do esquema".

## Autenticação e autorização (RNF-09)

O Core, o Bilhetes e as Notificações validam os tokens com o mesmo `app/autenticacao.py` (Core desde a #14; Bilhetes e Notificações desde a #24). Um endpoint protegido declara o papel numa dependência:

```python
from typing import Annotated
from fastapi import Depends
from app.autenticacao import Utilizador, exigir_papel

Staff = Annotated[Utilizador, Depends(exigir_papel("staff"))]

@app.post("/perturbacoes", status_code=201)
async def registar_perturbacao(pedido: Request, utilizador: Staff): ...
```

- Token no cabeçalho `Authorization: Bearer`. Só RS256, com a chave do JWKS do realm escolhida pelo `kid`. `alg` none e HS* são recusados antes de ir buscar chaves.
- Chaves em cache durante 10 min. Um `kid` desconhecido renova o JWKS, no máximo uma vez a cada 30 s.
- Valida-se `exp`, `iat` e `nbf` (30 s de tolerância), `iss`, `typ: "Bearer"` (recusa ID tokens) e `azp` (o cliente que pediu o token). O `aud` não se valida, porque o realm não tem mapper de audiência. Os papéis vêm de `realm_access.roles` (`passageiro`, `staff`, `administrador`, `validador`).
- Dois clientes no `azp` (#86): `web` (Web App) e `validador` (client credentials, conta de serviço; validadores e simulador). **Cada cliente só traz os seus papéis**: num token do `validador` só conta o `validador`; num token do `web` conta tudo menos o `validador` (`_papeis_do_cliente`). Um token da Web App nunca valida; um token do validador nunca serve nas rotas do passageiro nem do staff. O segredo do cliente `validador` é gerado pelo Keycloak e nunca vai para o repositório nem para o ecrã (`deploy/dev/keycloak/criar-validador.sh`).
- Variáveis (só URLs e nomes): `KEYCLOAK_ISSUER` é o URL público do realm, igual ao `iss` dos tokens. `KEYCLOAK_JWKS_URL` é o URL interno de onde se leem as chaves. `KEYCLOAK_CLIENTE` tem `web` por omissão e `KEYCLOAK_CLIENTE_VALIDADOR` tem `validador` (iguais dão 503). Em produção, o issuer vem do `URL_PUBLICO`.
- Respostas: sem token ou com token inválido, 401, sempre com a mesma mensagem, sem dizer o motivo. Sem o papel, 403. Sem configuração ou sem chaves, 503 (falha fechada). As rotas públicas não dependem do Keycloak.
- Nunca se regista o token nem os cabeçalhos. Uma recusa regista só a classe do erro. Cada escrita do staff deixa um log de auditoria com `sub`, `acao` e o ID (o `correlation_id` entra pelo formatador).
- Testes sem Keycloak: `tests/conftest.py` (fixtures `jwks`, `emissor`, `staff`) e `tests/tokens.py` (par RSA gerado nos testes, `Emissor.token(**campos)`, `SEM` para tirar um campo). Importar sempre como `tests.tokens`.
- **Cópias iguais nos três serviços** (o build de cada um só vê a sua pasta): `app/autenticacao.py`, `tests/tokens.py` e `tests/test_autenticacao.py`. Quem alterar um destes ficheiros altera os três ao mesmo tempo. O `scripts/verificar-copias.sh` compara-os com os do Core (também o `observabilidade.py`, o `metricas.py` e os seus testes) e corre no início do job de testes do `servico.yml`: uma cópia diferente faz falhar a pipeline. Corre-se à mão com `bash scripts/verificar-copias.sh`. O `tests/conftest.py` e os testes dos papéis (`tests/test_rf51_papeis.py` no Bilhetes e nas Notificações) são de cada serviço. As cópias do outbox, só no Core e no Bilhetes, estão em "Eventos e outbox".
- As variáveis `KEYCLOAK_*` são as mesmas nos três serviços: âncora `x-keycloak` nos compose de dev e de produção.
- Papéis por serviço (números da especificação). As rotas novas usam `exigir_papel` como acima (já existem as do Core e as dos tipos de bilhete, RF-21):
  - Core: `staff` nas escritas da rede, dos horários e das perturbações.
  - Bilhetes: `staff` para gerir os tipos de bilhete (RF-21, #25) e para consultar as validações (RF-35, #86). `validador` para validar (RF-30, #86), com o `validador_id` = `sub` do token. `passageiro` para comprar (RF-22, RF-23, #26), para consultar os seus bilhetes (RF-24, #28) e para o estado e o código (RF-25, RF-26, #27). O `passageiro_id` é sempre o `sub` do token (`utilizador.sub`), nunca um valor vindo do pedido.
  - Notificações: `passageiro` para as subscrições e as preferências (RF-52 a RF-54), também identificado pelo `sub`.
  - O `administrador` não inclui o `staff` (A-18): só gere as contas de staff no Keycloak.

Escrita das perturbações (RF-10, RF-11): cada escrita corre numa transação. `repositorio._depois_de_escrever(ligacao, acao, perturbacao)` é o ponto único, dentro dessa transação, onde se escreve o `PerturbacaoAlterada` no outbox (ver "Eventos e outbox"). As perturbações nunca se apagam.

Escrita dos tipos de bilhete (RF-21, #25): `POST /tipos-bilhete`, `PATCH /tipos-bilhete/{id}` e `POST /tipos-bilhete/{id}/desativar`, só para o `staff`. O formato de cada campo valida-se em `app/tipos_bilhete.py`, e as regras entre campos em `repositorio._validar_coerencia`, sobre o tipo completo (no PATCH, já junto com o guardado). Viagens ilimitadas só nos passes: `mes_civil` ou `validade_minutos ≥ 1440`, também como CHECK no `init-db-bilhetes/02-…sql`. Os tipos nunca se apagam, desativam-se, e o PATCH não reativa. A escrita de um tipo nunca toca na tabela `bilhetes`: o preço pago fica no bilhete. O `GET /tipos-bilhete` continua público e só com os ativos. A compra (#26) recusa os tipos inativos (409).

Compra de bilhetes (RF-22, RF-23, RNF-03, #26): `POST /bilhetes`, só para o `passageiro`, com o corpo `{"tipo_id": "..."}` e o cabeçalho `Idempotency-Key` (1 a 100 letras, algarismos, `-` ou `_`; sem ele ou inválido, 400). O formato do pedido valida-se em `app/compra.py`. 201 com o bilhete novo; a mesma chave do mesmo passageiro com o mesmo tipo devolve 200 com o mesmo bilhete (também depois de o tipo ser desativado ou o preço mudar); com outro tipo, 409. Tipo inexistente 404, desativado 409. `repositorio.comprar_bilhete` corre numa transação: lê o tipo com `FOR SHARE` (o preço pago é o lido aí; um PATCH ou um desativar esperam) e insere com `ON CONFLICT (passageiro_id, chave_idempotencia) DO NOTHING`: a idempotência vem da restrição UNIQUE, e o pedido igual que perde recebe o bilhete do outro, sem 500. Um código repetido desfaz só o savepoint e gera outro.

- Pagamento simulado (A-10) em `app/pagamento.py`, sempre aprovado. `"simular_falha_pagamento": true` força a falha (402, nenhum bilhete, a chave fica livre), mas só com `PAGAMENTO_PERMITIR_FALHA_SIMULADA=1` (definida no compose de dev; a produção não a define e o campo dá 422).
- `repositorio._depois_de_emitir(ligacao, bilhete)` é o ponto único, dentro da transação, onde se escreve o `BilheteEmitido` no outbox (#59, ver "Eventos e outbox"). Chamado só nas compras novas (nunca na repetição nem no pagamento recusado).
- `app/bilhetes.py` é o ponto único do estado, da validade, do código (`gerar_codigo`, com `secrets`) e da representação do bilhete. Não importa nada da app (o repositório usa-o).

Estado e validade do bilhete (RF-25, RF-26, A-01, #27):

- O estado é sempre **calculado** por `bilhetes.calcular_estado(bilhete, instante)`, por esta ordem: `esgotado` (`viagens_restantes == 0`, mesmo depois do fim), `expirado` (`instante >= fim_validade`; o fim é exclusivo), `emitido` (`primeira_validacao_em` vazio), `ativo`. A coluna `estado` só recebe `emitido` na compra e **não é lida**: não a usar como fonte do estado.
- O único "agora" é `bilhetes.agora()` (Europe/Lisbon, A-17); os testes usam a fixture `relogio` de `tests/conftest.py`. As somas de minutos e as comparações de instantes fazem-se em UTC (com o mesmo `ZoneInfo`, o Python soma e compara horas de relógio e erra na mudança de hora).
- Validade (pressupostos novos da #27, a registar na parte 1 do relatório): nos bilhetes com viagens (simples 60 min, 10 viagens 30 dias) começa na compra, e a compra escreve `comprado_em`, `inicio_validade` e `fim_validade` (`bilhetes.validade_na_compra`), congelados como o preço pago. Nos passes (viagens ilimitadas) começa na primeira validação: diário 24 h reais, mensal até às 00:00 do dia 1 do mês seguinte em Lisboa (`bilhetes.fim_da_validade`). Um passe nunca validado não expira.
- A validação (RF-34, #86, ver "Validação dos bilhetes") não muda o estado, só os dados: na primeira, `primeira_validacao_em` e, nos passes, `inicio_validade`/`fim_validade` com `fim_da_validade` (a partir do tipo nessa altura: um PATCH ao tipo antes da primeira validação muda a duração do passe); nos bilhetes com viagens, `viagens_restantes − 1`.
- A coluna `primeira_validacao_em` vem do `deploy/dev/init-db-bilhetes/03-primeira-validacao.sql`, que se aplica antes do deploy (sem ela, a compra dá 500).
- O código (RF-26, A-11) tem 22 caracteres `[A-Za-z0-9_-]` (16 bytes do `secrets`), é UNIQUE na base e nunca vai para os logs.
- Auditoria `bilhete emitido`/`compra repetida` com `sub`, `acao`, `bilhete_id` e `tipo_bilhete_id`; nunca o token, a chave ou o código.

Consulta dos bilhetes (RF-24, #28): `GET /bilhetes/meus` (do mais recente para o mais antigo, por `comprado_em` e depois `id`) e `GET /bilhetes/{id}`, só para o `passageiro` e sempre filtrados pelo `sub` do token. O bilhete de outro passageiro dá 404, igual ao inexistente e a um ID inválido (só algarismos, até 2147483647), para não revelar que existe. Sem filtros nem paginação (a issue não os pede).

- Cada bilhete é `bilhetes.representacao` (também a resposta da compra: `inicio_validade` e `fim_validade` em ISO 8601 com o offset de Lisboa, `null` num passe por validar) mais o `tipo_nome`. Nunca o `passageiro_id`, a chave de idempotência nem a coluna `estado`.
- `repositorio.listar_bilhetes_do_passageiro`/`obter_bilhete_do_passageiro`: só leitura, numa consulta com parâmetros e o nome do tipo por JOIN (sem N+1). O estado é calculado na resposta e nunca escrito (um bilhete que expirou não é reescrito). Não há índice próprio: o do UNIQUE `(passageiro_id, chave_idempotencia)` começa pelo `passageiro_id`.
- Log `bilhetes consultados` só com o `sub` e a `contagem`; o código nunca vai para os logs.

Validação dos bilhetes (RF-30 a RF-35, A-03, #86):

- `POST /validacoes`, só para o papel `validador` (cliente `validador`). Cabeçalho `Idempotency-Key` (o `compra.ler_chave`) e corpo `{codigo, linha_id, viagem_id, data_servico, paragem_id, instante}`, todos obrigatórios; o formato valida-se em `app/validacao.py`. A `linha_id` (para o RF-35) e a `data_servico` (a viagem das 24:40 é do dia anterior, A-17) acrescentam-se ao RF-30. `instante` em ISO 8601 com segundos e fuso, dentro de [receção − 24 h, receção + 5 min] (`MAX_ATRASO_INSTANTE`, `MAX_AVANCO_INSTANTE`; limites aceites; fora dá 422 com a mesma `MENSAGEM_JANELA`). Um código fora do formato é `inexistente` sem ir à base.
- **Sem chamar o Core** (RNF-01): os IDs da rede guardam-se como chegam, só com o formato validado. Um ID inexistente fica registado, e a lotação ignora-o.
- **A regra é só `bilhetes.decidir_validacao(bilhete, tipo, instante, ja_validado_na_viagem)`**, pura, no `instante` do pedido (não no `agora()`), por esta ordem: (a) `inexistente`; (b) já há validação aceite deste bilhete nesta viagem e data → aceite com `revalidacao: true` (A-03), sem escrever nada nem evento; **vem antes do esgotado e do expirado** (um simples acabado de validar está esgotado e revalidá-lo na mesma viagem continua aceite); (c) `antes_da_compra`; (d) `calcular_estado` `esgotado`/`expirado`; (e) aceite: na primeira validação `primeira_validacao_em` e, nos passes, `inicio_validade`/`fim_validade` com a validade do tipo atual; nos bilhetes com viagens, uma a menos. A coluna `estado` não se toca.
- Respostas (RF-32, `validacao.resposta`): 201 aceite nova; 200 repetição (a mesma validação), revalidação e recusadas; 409 a mesma chave noutro pedido. Só nas aceites vai o `bilhete` (tipo, estado depois, viagens restantes, fim da validade). Nunca o código, o `passageiro_id` nem o `validador_id`.
- `repositorio.validar_bilhete`: uma transação; primeiro o bilhete pelo código com `FOR UPDATE` (pedidos ao mesmo bilhete em série), depois a chave, depois a decisão. Idempotência pelo `UNIQUE (validador_id, chave_idempotencia)` com `ON CONFLICT DO NOTHING`; segunda barreira `UNIQUE (bilhete_id, viagem_id, data_servico)`. A validação insere-se antes de atualizar o bilhete. As recusadas e a revalidação não escrevem (RF-33). Tabela `validacoes` do `init-db-bilhetes/05-validacoes.sql`. Em memória, `dados.VALIDACOES` com o mesmo trinco da compra.
- `repositorio._depois_de_validar(ligacao, validacao)` é o ponto único, na transação, do `BilheteValidado` no outbox (só nas aceites novas).
- `GET /validacoes` (RF-35), só `staff`: filtros `bilhete_id`, `linha_id`, `viagem_id`, `desde`/`ate` (`ate` exclusivo), `limite` (1–100, 50) e `pagina`; lê `limite + 1` para o `tem_seguinte`, sem COUNT; ordem `validado_em DESC, id`. Filtros desconhecidos, repetidos ou inválidos dão 422. Cada item: os campos do evento mais o `bilhete_id`.
- Auditoria `bilhete validado`/`validação recusada` só com `sub`, `acao`, `resultado`, `motivo` e `bilhete_id`; nunca o código nem a chave.
- Realm: papel `validador` e cliente confidencial `validador` (só client credentials; a conta de serviço `service-account-validador` com o papel). Nas instalações que já existem, `deploy/dev/keycloak/criar-validador.sh` (metro-dev e portátil) e os passos do `deploy/prod/README.md` (produção). Nunca `partialImport` com `OVERWRITE`.

Vigência das perturbações (RF-08, RF-12): a regra é uma só (início ≤ instante < fim efetivo, e o fim efetivo é o menor entre o fim previsto e o encerramento). Está em `repositorio._termina_depois` e, em SQL, no `_SQL_TERMINA_DEPOIS`. A consulta pública `GET /perturbacoes` (RF-12) usa `repositorio.situacao` (`ativa`/`planeada`, e as encerradas nunca aparecem) e devolve `perturbacoes.representacao_publica`, sem os campos internos. Não se copia a regra noutro sítio.

Pesquisa por nome (RF-07, #113): `GET /linhas?q=` e `GET /paragens?q=` (novo; público, só as paragens ativas, `{id, nome}` pelo ID). A regra é só `app/pesquisa.py`: as letras acentuadas do português passam à letra sem acento (`ACENTOS`/`SEM_ACENTOS`) e depois a minúsculas, com `str.translate` em memória e `lower(translate(...)) LIKE ... ESCAPE '\'` no SQL (o translate antes do lower, para não depender do locale; sem `unaccent` nem migração). `%`, `_` e `\` escapam-se; `q` de 1 a 60 caracteres depois do strip, senão 422. Sem resultados, `[]`. Na Web App, `CaixaPesquisa` + `usePesquisa` (`?q=` no URL) em `/linhas` e `/paragens`.

Histórico de perturbações (RF-14, #113): `GET /gestao/perturbacoes/historico`, só `staff`; `linha_id` (filtro do RF-12: a linha, as suas paragens e viagens e o `periodo`), `limite` (1–100, 50) e `pagina`; `{itens, pagina, limite, tem_seguinte}` (lê `limite + 1`). Cada item é a representação pública sem `estado` e com `encerrada_em` (`perturbacoes.representacao_historico`). Ordem: fim efetivo DESC, id DESC. Página na Web App `/gestao/perturbacoes/historico` (grupo Gestão). Pressupostos novos da #113, a registar na parte 1 do relatório: **"passadas" = o complemento do RF-12** (`situacao(p, agora) is None`: as encerradas e também as que passaram o fim previsto sem serem encerradas); a pesquisa pública de paragens só mostra as ativas (A-15), e a de linhas, como o RF-01, mostra todas.

Próximas passagens (RF-05): cada passagem traz `data_servico` (AAAA-MM-DD), a data com que se consulta a viagem no RF-06. Depois da meia-noite não é a data da `hora_prevista`: a passagem das 00:40 de sábado é da viagem das 24:40 de sexta (A-17).

## Subscrições e preferências (RF-52 a RF-54, #92)

Só no serviço Notificações, só com o papel `passageiro`; a identidade é sempre o `sub` do token. Módulos `app/subscricoes.py` (formato dos pedidos), `app/repositorio.py` (PostgreSQL com `DATABASE_URL`, senão `app/dados.py`). Tabelas em `init-db-notificacoes/02-subscricoes.sql`.

- `POST /subscricoes` `{tipo: linha|paragem|viagem, alvo_id}`: 201 se nova; a mesma `(sub, tipo, alvo_id)` devolve a existente com 200 (UNIQUE + `ON CONFLICT DO NOTHING`, sem duplicar nem com pedidos ao mesmo tempo). Máximo de 100 por passageiro (422), contado sob um `pg_advisory_xact_lock` do passageiro. `GET /subscricoes` só as do próprio. `DELETE /subscricoes/{id}`: 204; a de outro, a inexistente e um ID inválido dão o mesmo 404.
- O `alvo_id` **não é confirmado no Core** (RNF-01): só o formato do Core (linhas e paragens `[A-Za-z0-9_-]{1,10}`, viagens `{1,20}`). A coluna `ativa` (por omissão TRUE) é para a #96 marcar as subscrições de uma linha ou paragem desativada (A-15); aqui não se usa.
- `GET`/`PUT /preferencias` `{canais, tipos_evento}`: canais `app`, `email`; tipos `perturbacao`, `horario`, `rede`. Sem registo (nada se grava no GET): `["app"]` e todos os tipos. Listas vazias ou valores desconhecidos: 422. O PUT substitui tudo e normaliza (sem repetições, ordem fixa).
- As respostas nunca incluem o `passageiro_id`. Auditoria só com `sub`, `acao` e IDs.

## Envio de notificações (RF-60 a RF-62, #96)

Só no serviço Notificações. Consumidor em `app/consumidor.py` (thread no `lifespan`, como a lotação do Core; sem `DATABASE_URL` ou `RABBITMQ_URL` não arranca, RNF-01): fila durável `notificacoes.eventos` ligada a `core.perturbacao.alterada`, `core.horario.alterado` e `core.rede.alterada`, prefetch 10, ack manual **só depois do commit**, reconexão com espera crescente. Mensagem malformada ou de versão desconhecida: aviso sem o corpo e ack. Detalhes e regras em `docs/convencao-eventos.md`, "Consumidor das notificações".

- **Afetados (RF-60):** `app/eventos.py` lê o evento e dá os alvos diretos; `consumidor.resolver_alvos` acrescenta os indiretos pedindo ao Core (`app/clientecore.py`, só GET públicos, `CORE_URL`, 5 s): linhas de uma paragem (`GET /paragens/{id}`) e viagens de uma linha (`GET /linhas/{id}/horario`, as de hoje). Core sem resposta: a mensagem não é confirmada e volta. Só subscrições `ativa`. As ações `paragem_desativada` e `linha_desativada` desativam as subscrições do alvo (A-15) na mesma transação, depois de notificar.
- **Preferências e canais (RF-61):** `repositorio.notificar` junta as subscrições às preferências (sem registo, os valores por omissão da #92). Canais em `app/envio.py` (classe `Canal`; `app` grava na caixa de entrada, `email` é simulado, estado `simulado`, sem endereços). Um envio real acrescenta-se com uma classe nova em `CANAIS`. `GET /notificacoes` (só `passageiro`, só as próprias do canal `app`, `limite` 1–100 e `pagina`, mais recentes primeiro).
- **Uma por passageiro, evento e canal (RF-62):** tabela `notificacoes` (`init-db-notificacoes/03-…sql`) com `UNIQUE (passageiro_id, id_evento, canal)` e `ON CONFLICT DO NOTHING`; o canal só é chamado nas novas. Em memória, `dados.NOTIFICACOES`.
- **Ambiente:** `CORE_URL` é `http://core:8000` em dev e `http://nginx:8080/api/core` em produção (a 8080 do contentor; a frente segue a cor ativa do blue-green). O `RABBITMQ_URL` passou a estar também no compose de produção das Notificações (antes de promover as Notificações da #96, um arranque com os SHAs em produção; ver `deploy/prod/README.md`). `pika==1.5.0` no `requirements.txt`.
- Pressupostos novos da #96, a registar na parte 1 do relatório: perturbação de âmbito `periodo` é a rede inteira (A-23): notifica todos os passageiros com pelo menos uma subscrição ativa, uma vez cada um, segundo as preferências (RF-61) e o RF-62; uma perturbação numa linha só chega às subscrições de viagens que circulam hoje; os eventos de antes de a fila existir não chegam (o relay não declara filas).

## Gestão da rede e dos horários (RF-15 a RF-18, #91)

Plano em `.planos/91.md`. Parte A (paragens e linhas, RF-15 e RF-16) e parte B (tipos de dia, exceções do calendário, viagens e o `HorarioAlterado`, RF-17 e RF-18) feitas.

- Rotas, só com o `staff` (`Staff` do `main.py`): `POST /paragens` `{id, nome}`, `PATCH /paragens/{id}` `{nome}`, `POST /paragens/{id}/desativar`; `POST /linhas` `{id, nome, paragens}`, `PATCH /linhas/{id}` `{nome}`, `POST /linhas/{id}/desativar` e `PUT /linhas/{id}/paragens` `{paragens}`. Os corpos não aceitam outros campos. O formato valida-se em `app/rede.py` (reutiliza `perturbacoes.ler_corpo`); as regras que precisam da rede, no repositório, dentro da transação.
- IDs dados pelo staff, `[A-Za-z0-9_-]{1,10}` (o tamanho das colunas). Um ID que já existe dá 409 (`INSERT … ON CONFLICT (id) DO NOTHING`: dois pedidos iguais ao mesmo tempo dão um 201 e um 409, sem 500). Um ID fora do formato no caminho dá 404, como nas perturbações.
- Respostas: 404 `RecursoNaoEncontrado`, 409 `Conflito`, 422 `DadosInvalidos` (as mensagens nunca repetem o valor recebido). Paragem `{id, nome, ativa}`; linha `{id, nome, ativa, paragens: [{id, nome, ordem}]}`. As consultas públicas não mudaram.
- **Nada se apaga** (A-15): paragens e linhas desativam-se (`paragens.ativa`, do `init-db/04-paragens-ativas.sql`; `linhas.ativa`). Não há reativação. O PATCH do nome também funciona num recurso inativo e não o reativa. Desativar de novo, o mesmo nome e a mesma sequência devolvem 200 sem escrever nada e sem evento.
- A sequência é a lista ordenada dos IDs; a `ordem` é a posição (1..n). Pelo menos 2 paragens (máximo 100), sem repetições, todas existentes e **ativas**. Na criação da linha vai no mesmo corpo.
- Uma paragem inativa conta como inexistente nas perturbações (`_validar_referencias`: o elemento do âmbito e as não servidas do `periodo`), com a mesma mensagem: uma perturbação nova (ou um PATCH a uma já registada) numa paragem inativa dá 422. As já registadas mantêm o `elemento_id` e encerram-se normalmente.
- Trincos (sem versão nem 409 de versão; os nomes seguem "o último a escrever ganha"): desativar uma paragem faz `FOR UPDATE` na paragem e só depois verifica as linhas ativas; criar uma linha e substituir a sequência leem as paragens com `FOR SHARE`; substituir a sequência faz `FOR UPDATE` na linha (a criação de viagens e a mudança das horas leem-na com `FOR SHARE`). Em memória, o `repositorio._TRINCO_REDE` (um `threading.Lock`).
- `repositorio._depois_de_alterar_rede(ligacao, acao, paragem_id=…, linha_id=…, campos=…)` é o ponto único, dentro da transação, do `RedeAlterada` no outbox (`core.rede.alterada`, `eventos.rede_alterada`, lista fixa `acao`, `paragem_id`, `linha_id`, `campos`; ver `docs/convencao-eventos.md`). "Publicada" = transação confirmada, sem rascunho.
- Auditoria (`main._auditoria_rede`): `sub`, `acao`, o ID e `sem_alteracao`; nunca os nomes nem o token.
- Testes: `test_rf15_paragens.py`, `test_rf16_linhas.py`, `test_rf15_rf16_rede_alterada.py` e `tests/integracao/test_integracao_rf15_rf16.py` (dois modos, atomicidade e trincos). A fixture autouse `rede_isolada` de `tests/conftest.py` dá a cada teste uma cópia (`deepcopy`) de `LINHAS`, `PARAGENS`, `PARAGENS_POR_LINHA`, `VIAGENS`, `TIPOS_DIA` e `CALENDARIO_EXCECOES`. Em memória, cada sequência de `PARAGENS_POR_LINHA` guarda o nome da paragem: mudar o nome muda-o lá também.

**Horários (RF-17, RF-18), só com o `staff`:** `POST /tipos-dia` `{id, nome}`, `PATCH /tipos-dia/{id}` `{nome}`, `PUT /calendario-excecoes/{data}` `{tipo_dia_id, descricao}` (cria ou substitui, A-07), `POST /viagens` `{id, linha_id, tipo_dia_id, horas}`, `PATCH /viagens/{id}` `{tipo_dia_id?, horas?}` e `POST /viagens/{id}/desativar`. IDs de viagens e tipos de dia `[A-Za-z0-9_-]{1,20}`. As horas são `"HH:MM"` de `00:00` a `47:59` (A-17), uma por paragem da sequência, sem diminuir; a `partida_min` é a primeira; num PATCH substituem-se todas numa transação e a linha da viagem não muda. Linha ou tipo de dia inexistente: 422; ID repetido, linha desativada (criar ou mudar horas), ou PATCH a uma viagem desativada: 409. Nada se apaga: uma exceção errada corrige-se com outro PUT, e as viagens desativam-se (o `viagem_id` está nas validações, na lotação e nas subscrições). Criar uma viagem ou mudar as horas lê a linha com `FOR SHARE`; PATCH e desativar fazem `FOR UPDATE` na viagem. A capacidade (RF-40, #93) é a dada no corpo (`capacidade`, opcional) ou 80. `repositorio._depois_de_alterar_horario` é o ponto único do `HorarioAlterado` no outbox (ver `docs/convencao-eventos.md`); as escritas que não mudam nada não geram evento. Cada escrita é publicada logo, sem rascunho (RF-18). Auditoria (`main._auditoria_horario`): `sub`, `acao`, IDs e `sem_alteracao`. Testes: `test_rf17_tipos_dia.py`, `test_rf17_viagens.py`, `test_rf18_eventos_do_horario.py`, `test_rf17_rf18_horario_alterado.py` e `tests/integracao/test_integracao_rf17_rf18.py` (mais o relay com o RabbitMQ em `test_integracao_rabbitmq.py`). Em memória, `dados.DESCRICOES_EXCECOES` guarda as descrições das exceções.

Pressupostos novos da #91, a registar na parte 1 do relatório:

- **P-a.** A sequência das paragens de uma linha só se substitui enquanto a linha não tiver viagens (ativas ou inativas); com viagens, `PUT /linhas/{id}/paragens` dá 409. Um percurso novo é uma linha nova, e a antiga desativa-se. Motivo: as horas das viagens estão guardadas por ordem (`viagem_horas (viagem_id, ordem)`, FK para `linha_paragens (linha_id, ordem)`); mudar a paragem numa ordem mudava o significado das horas, também nas viagens antigas.
- **P-b.** Desativar uma paragem que está na sequência de uma linha ativa dá 409. Desativar é tirá-la da rede de vez; um fecho temporário regista-se como perturbação (desvio com paragens não servidas, A-08). Assim, nenhuma linha ativa tem uma paragem inativa.

## Eventos e outbox (RF-13, RF-22, RNF-04, RNF-01)

Dois serviços publicam eventos, com o mesmo mecanismo: o Core (`PerturbacaoAlterada`, #16; `RedeAlterada` e `HorarioAlterado`, #91) e o Bilhetes (`BilheteEmitido`, #59; `BilheteValidado`, #86).

- **Cópias partilhadas (Core e Bilhetes):** `app/envelope.py` (exchange, envelope, `instante_utc` e `escrever_no_outbox`), `app/relay.py`, `tests/test_relay.py` e `tests/integracao/apoio_rabbitmq.py` (fila de teste, proxy TCP, leitura do outbox). Quem alterar um destes altera os dois; o `scripts/verificar-copias.sh` compara-os (lista `iguais_com_eventos`). O que é de cada serviço fica no seu `app/eventos.py` (`ORIGEM`, os tipos, `ROUTING_KEYS` e o construtor dos `dados`) e no `dados.OUTBOX` (memória). Cada serviço testa o seu `ROUTING_KEYS` literal à parte (`test_rf15_rf16_rede_alterada.py` no Core, `test_rf22_bilhete_emitido.py`); o primeiro tipo do Core continua a ser o `PerturbacaoAlterada` (o `test_relay.py` usa-o).
- **Tabela:** `outbox` (`evento_id`, `tipo`, `conteudo` JSONB, `criado_em`, `publicado_em`), igual nas duas bases: `init-db/02-horarios-perturbacoes.sql` no Core, `init-db-bilhetes/04-outbox.sql` no Bilhetes (aplica-se antes do deploy do Bilhetes da #59: sem ela, a compra dá 500).
- **Escrita no Core:** `_depois_de_escrever` chama `envelope.escrever_no_outbox` na mesma transação da perturbação: se a transação falhar, não fica nem a perturbação nem o evento. Uma linha por escrita (`registada`, `alterada`, `encerrada`); o encerrar idempotente não escreve. Em memória, a linha vai para `dados.OUTBOX` (os testes isolam-no com a fixture autouse de `tests/conftest.py`, nos dois serviços).
- **Escrita no Bilhetes:** `_depois_de_emitir` faz o mesmo na transação da compra, só nas compras novas. `BilheteEmitido`, routing key `bilhetes.bilhete.emitido`, `ocorrido_em` = `comprado_em`, `dados` = `bilhete_id`, `tipo_bilhete_id`, `preco_pago_centimos` (lista fixa). Nunca o código (é a credencial do QR), a chave de idempotência nem o `passageiro_id` (RNF-11, A-19; decidido na #59).
- **BilheteValidado** (#86): `_depois_de_validar`, routing key `bilhetes.bilhete.validado`, `ocorrido_em` = instante da validação, `dados` = `validacao_id`, `tipo_bilhete_id`, `linha_id`, `viagem_id`, `data_servico`, `paragem_id`, `validado_em` (lista fixa). Também sem o `validador_id` e sem o `bilhete_id` (juntá-lo às viagens seguia as deslocações de uma pessoa, A-19). Ver `docs/convencao-eventos.md`.
- **Envelope:** `envelope.novo`, segundo `docs/convencao-eventos.md`. `id_evento` uuid4 (é também o `evento_id` da linha), instantes em UTC com `Z`, e `correlation_id` = `obter_correlation_id()` do pedido (fora de um pedido, um uuid4 novo). A routing key sai do `tipo` (`eventos.ROUTING_KEYS`). No Core, `ocorrido_em` = `alterada_em` da perturbação; todas as ações vão em `core.perturbacao.alterada`, e a ação vai em `dados.acao`.
- **Relay:** `app/relay.py`, numa thread de fundo do próprio serviço, que arranca no `lifespan` do `main.py`. Não há processo à parte, por isso a promoção e o rollback de cada serviço levam o seu relay junto. Em cada passo, reserva até 100 linhas com `FOR UPDATE SKIP LOCKED` (duas instâncias no blue-green nunca pegam na mesma), publica na exchange `metro.eventos` (topic, durável, declarada em cada ligação) com publisher confirms e marca só as confirmadas. As mensagens são persistentes, com `content_type` JSON e `message_id`, `correlation_id` e `type` nas propriedades. A entrega é pelo menos uma vez.
- **O relay não declara filas** (cada consumidor declara a sua) e publica sem `mandatory`. Sem nenhuma fila ligada, o broker confirma e descarta a mensagem, e a linha fica marcada: os eventos de antes de as Notificações declararem a sua fila não lhes chegam.
- **RNF-01:** sem `DATABASE_URL` o relay não arranca (memória); sem `RABBITMQ_URL` avisa e não arranca. Com o broker ou a base do outbox em baixo, o Core aceita escritas e o Bilhetes vende bilhetes, e os eventos ficam no outbox. O relay tenta de novo com uma espera crescente (1, 2, 4… até 60 s, com até +20% ao acaso) e volta a 1 s depois de um sucesso. O `/health` não depende do broker.
- **Prova de falha (#109):** `bash deploy/dev/testes-falha/testar.sh`, só na metro-dev (imagens do GHCR, compose próprio sem portas, label `metro.testes=<FALHA_ETIQUETA>`): RabbitMQ parado, Core e Notificações mortos a meio (SIGKILL) e entrega duplicada, sem eventos perdidos nem contados duas vezes. Os eventos escrevem-se diretamente no outbox. Ver `deploy/dev/testes-falha/README.md`.
- **Logs:** só a classe do erro, a tentativa e a espera; nunca o URL nem o texto do erro. O logger `pika` fica em CRITICAL (regista parâmetros de ligação).
- **pika:** usa-se o `BlockingConnection`, com uma ligação por thread. No 1.5.0 está marcado como obsoleto, mas só sai no pika 2.0. O `Connection` novo só confirma por callback, o que obriga a associar cada ack a uma mensagem: mudar quando se atualizar para o 2.0.

## Lotação das viagens (RF-40 a RF-42, RF-44, #93)

- **Capacidade (RF-40):** coluna `viagens.capacidade` (80 por omissão). O staff define-a em `POST /viagens` (`capacidade` opcional) e `PATCH /viagens/{id}`: inteiro de 1 a 2000 (booleano, decimal ou texto: 422). Um PATCH só com a capacidade gera o `HorarioAlterado` com `campos: ["capacidade"]` (a mesma capacidade não muda nada nem gera evento). As respostas das escritas das viagens trazem `capacidade`.
- **Ocupação (RF-41, RF-44):** `app/lotacao.py`, thread arrancada no `lifespan` (como o relay; sem `DATABASE_URL` ou `RABBITMQ_URL` não arranca, RNF-01). Fila durável `core.lotacao` ligada a `bilhetes.bilhete.validado`, prefetch 10, ack manual **só depois do commit**, reconexão com espera crescente. `repositorio.contar_validacao` é o ponto único: numa transação regista o `id_evento` em `eventos_processados` (`ON CONFLICT DO NOTHING`) e, só se for novo, soma 1 em `ocupacao_viagens (viagem_id, data_servico)`. Evento repetido: nada muda. Viagem desconhecida: aviso, a ocupação não muda e o evento fica processado. Malformado ou de versão desconhecida: aviso (sem o corpo) e ack. Esquema: `init-db/05-lotacao.sql`. Em memória: `dados.OCUPACAO` e `dados.EVENTOS_PROCESSADOS`. Ver `docs/convencao-eventos.md`.
- **Consulta (RF-42):** `GET /viagens/{id}/ocupacao?data=AAAA-MM-DD`, só `staff`: `capacidade`, `ocupacao`, `disponivel` (nunca negativo), `percentagem` (pode passar de 100: é uma estimativa a partir das validações). Sem `data`, o dia de hoje em Lisboa, como o RF-06. 404 numa viagem inexistente (uma desativada consulta-se).
- **Nível para o passageiro (RF-43, #155):** `GET /viagens/{id}/lotacao?data=`, público, devolve só `{viagem, data, nivel}` com `nivel` `baixa`, `media` ou `alta`; nunca a ocupação, a capacidade nem a percentagem. Usa o `repositorio.obter_ocupacao` do RF-42 e `lotacao.nivel_de_lotacao` (inteiros: < 50 % baixa, 50–84 % média, ≥ 85 % alta, também acima de 100 %; não usar a percentagem arredondada). 404 viagem inexistente, 422 data inválida, 503 se a base falhar (só neste endpoint; o RF-42 não trata essa falha). Web App: `componentes/NivelLotacao.jsx` na página da viagem, sem login; se o pedido falha, não mostra nada. Pressuposto novo (A-35, a registar na parte 1 do relatório): os limiares de 50 % e 85 %.
- Testes: `test_rf40_capacidade.py`, `test_rf41_rf42_rf44_lotacao.py` e `tests/integracao/test_integracao_lotacao.py` (RabbitMQ e PostgreSQL reais; a fila `core.lotacao` é esvaziada e apagada pelo teste).

## Simulador de validador (RF-36, #87)

`services/bilhetes/simulador/` (`python -m simulador`, só biblioteca padrão), só dev: usa o cliente `validador` (client credentials) e o `POST /validacoes`, nunca a base. O segredo vem só de `VALIDADOR_CLIENT_SECRET`; o segredo e os códigos dos bilhetes (ficheiro `*.codigos`, ignorado pelo Git) nunca vão para a saída. Recusa URLs que não sejam localhost ou IP privado sem `--permitir-producao`; ritmo máximo 20/s. Está só na etapa `teste` do Dockerfile. Uso: `services/bilhetes/README.md`.

## Logs e ID de correlação (RNF-12)

Cada serviço Python chama `configurar_logs("<serviço>")` e `app.add_middleware(MiddlewareCorrelacao)` no `main.py` (módulo `app/observabilidade.py`). Todas as linhas de log saem no stdout em JSON numa só linha, com `timestamp` (UTC), `nivel`, `servico`, `logger`, `mensagem` e `correlation_id`. Cada pedido HTTP lê o cabeçalho `X-Correlation-ID` (ou gera um UUID), devolve-o na resposta e gera uma linha de acesso (`metodo`, `caminho`, `estado`, `duracao_ms`). Os logs de acesso em texto do uvicorn estão desligados.

Escrever um log:

```python
import logging

logger = logging.getLogger(__name__)
logger.info("bilhete emitido", extra={"dados": {"bilhete_id": bilhete_id, "tipo": "OCASIONAL"}})
```

Só os campos em `extra={"dados": {...}}` entram na linha, além dos obrigatórios (não os podem substituir).

Passar o ID de correlação a outro serviço:

```python
from app.observabilidade import CABECALHO, obter_correlation_id

httpx.get(url, headers={CABECALHO: obter_correlation_id()})          # chamada REST
mensagem = {"correlation_id": obter_correlation_id(), ...}           # evento no RabbitMQ
```

Nunca registar dados pessoais nem segredos (RNF-10, RNF-11): tokens, passwords, emails, cabeçalhos (`Authorization` incluído), corpos de pedidos ou respostas, query strings. O caminho na linha de acesso vai sem query string, e o `httpx` está em WARNING porque em INFO regista o URL completo.

As APIs nunca põem dados sensíveis na query string (tokens, passwords, emails, dados pessoais): vão no corpo ou nos cabeçalhos. O log de erros do nginx de produção é a exceção conhecida ao "sem query string" da RNF-12: em erros como `no live upstreams`, regista o pedido completo no stderr. O formato do `error_log` não se muda e o nível não se baixa (ver `deploy/prod/README.md`, "Logs e diagnóstico").

O `app/observabilidade.py` é uma cópia idêntica nos três serviços (o build de cada serviço só vê a sua pasta). Quem o alterar altera as três cópias, e os testes `tests/test_observabilidade.py`, iguais salvo `SERVICO`. O `scripts/verificar-copias.sh` confirma-o (e corre na pipeline, ver "Autenticação e autorização").

## Métricas (RNF-12, #74)

Cada serviço Python tem `app.add_middleware(MiddlewareMetricas, servico="<serviço>")` **depois** do `MiddlewareCorrelacao` (fica por fora e conta os 500 que ele devolve) e arranca o servidor de métricas no `lifespan` com `metricas.arrancar_servidor(os.getenv("METRICAS_PORTA"))` (e `parar_servidor` no fim). Módulo `app/metricas.py`, `prometheus-client==0.26.0`.

- **Porta própria:** o `/metrics` é servido na porta interna `9000` (`ENV METRICAS_PORTA=9000` na etapa `final` dos Dockerfiles), nunca na porta da API: lá dá 404. A 9000 nunca se publica nem se encaminha no nginx; só o Prometheus a lê, pela rede do compose. Sem `METRICAS_PORTA` (testes) não arranca; uma porta inválida ou ocupada só dá um aviso (RNF-01).
- **Pressuposto: um só processo uvicorn por contentor** (os Dockerfiles correm `uvicorn` sem `--workers`, e nenhum compose muda o `command` dos serviços nem define `WEB_CONCURRENCY`). O `start_http_server` só serve os contadores do seu processo: com mais workers era preciso o modo multiprocesso do `prometheus_client`. Não acrescentar `--workers` sem mudar isto.
- **Métricas:** `metro_http_pedidos_total`, `metro_http_erros_total` (`classe` `4xx`/`5xx`) e o histograma `metro_http_duracao_segundos`, por `servico`, `metodo`, `rota` e `codigo`. A `rota` é o modelo que o router escolheu (`scope["route"].path`, p. ex. `/bilhetes/{bilhete_id}`), nunca o caminho real; sem rota, `sem_rota`; métodos fora da lista, `OUTRO`. Nunca entram nas etiquetas o caminho real, a query string ou cabeçalhos (sem IDs, códigos de bilhete nem tokens; RNF-10, RNF-11). Não acrescentar etiquetas com valores vindos do pedido.
- **Cópias:** `app/metricas.py` é igual nos três serviços e `tests/test_metricas.py` igual salvo `SERVICO`; o `scripts/verificar-copias.sh` compara-os.
- **Prometheus e Grafana (dev):** `prom/prometheus:v3.16.0` e `grafana/grafana:13.3.2` (etiquetas exatas), no perfil `observabilidade` do compose de dev, com as portas só em `127.0.0.1` (túnel SSH). Configuração em `deploy/dev/prometheus/` (regra `TaxaDeErros5xxAlta`: >5% de 5xx durante 5 min, com pelo menos 1 pedido/min; testada com `promtool test rules` no `servico.yml`) e `deploy/dev/grafana/` (provisioning). O Grafana não tem acesso anónimo e recusa arrancar sem `GRAFANA_ADMIN_PASSWORD`. O `deploy.sh` garante-os só com o segredo `GRAFANA_ADMIN_PASSWORD` e nunca falha o deploy do serviço por causa deles. Ver `deploy/dev/README.md`, "Prometheus e Grafana".
- **Produção (#139):** projeto compose próprio `metro-observabilidade` (`deploy/prod/docker-compose.observabilidade.yml`), que não toca nos serviços nem no `docker-compose.yml`, `docker-compose.cores.yml`, `arrancar.sh` ou `bluegreen.sh`. O `deploy/prod/observabilidade.sh ligar|desligar|verificar` copia o compose, o `deploy/prod/prometheus/prometheus.yml`, as regras e o Grafana do dev (sem cópia no repositório) para `~/metroisjustabus-observabilidade/` e escreve lá o `.env` (600) só com a password (segredo `PROD_GRAFANA_ADMIN_PASSWORD`). O Prometheus entra na rede `metroisjustabus-prod_metro-interna` (external) e descobre as cores por `dns_sd_configs` (os 6 nomes `<serviço>-blue|green`, porta 9000): só as cores a correr resolvem, sem alvos DOWN falsos nem reconfiguração na troca; etiquetas `instance` (nome da cor) e `cor`. O `verificar` lê o `ativas.conf` (só leitura) e exige a cor ativa a 1. RabbitMQ só informativo. Workflow `observabilidade-prod.yml` (só `workflow_dispatch`, `autorizar-prod.yml`, concurrency `producao`); `promtool check config` do de produção no `servico.yml`; prova em `deploy/prod/testes-observabilidade/testar.sh`. Ver `deploy/prod/README.md`, "Monitorização".

## Convenções

- Cada teste tem o ID do requisito no nome: `test_rf22_compra_bilhete_com_chave_repetida_nao_duplica`.
- Cada endpoint tem um docstring que começa pelo ID do requisito: `"""RF-22: ..."""`.
- Código, nomes, comentários e mensagens de commit em português de Portugal.
- Commits pequenos, um por alteração lógica, com mensagens que dizem o que muda e porquê.
- Uma tarefa = um branch (`feat/<n.º da issue>-<descrição-curta>`) = um pull request.
- Valores de dinheiro em cêntimos inteiros; nunca `float`.
- Consultas SQL sempre com parâmetros (`%s`), nunca com texto colado.
- Novas dependências: acrescentar a `requirements.txt` (para correr) ou a `requirements-dev.txt` (só para testes).

## Regras que o agente nunca pode quebrar

1. Nunca escrever passwords, tokens ou chaves em ficheiros do repositório. Segredos só em `.env` (ignorado pelo Git) ou nos GitHub Secrets.
2. Nunca editar ou ler o conteúdo de ficheiros `.env`.
3. Nunca reescrever o histórico (`git push --force`, `git rebase` de commits publicados).
4. Nunca fazer push diretamente para a `main`: trabalhar sempre num branch.
5. Nunca apagar ou desativar testes para fazer a pipeline passar.
6. Não acrescentar funcionalidades que a tarefa não pede.

## Quando uma tarefa está feita

- Os critérios de aceitação da issue estão cumpridos.
- Há testes novos para o comportamento novo, incluindo os casos de erro.
- `ruff check .` e `pytest` passam no contentor de testes.
- O pull request diz que requisitos cobre e o que foi testado.
- Se uma decisão de arquitetura mudou, este ficheiro foi atualizado.
