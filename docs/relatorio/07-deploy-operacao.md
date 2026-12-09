# 7. Deploy e operação

> Responsável: Diogo. O enunciado pede: contentores, configuração da infraestrutura, estratégia de deploy, gestão de configuração e segredos, dados persistentes, monitorização, logs e mecanismos de diagnóstico de falhas.

Dois ambientes, cada um numa VM do DEI com o seu runner, tudo em contentores com a configuração no repositório; os segredos estão só nos GitHub Secrets e num `.env` `600`. Desde 02/12 a produção usa o blue-green, com migrações automáticas, e desde 05/12 tem HTTPS com uma autoridade própria (7.6.1). As limitações estão em 7.6.

## 7.1 Contentores e infraestrutura

**Imagens.** Python em 3 etapas (`base`, `teste` e `final`, esta com o utilizador `appuser`, `APP_COMMIT_SHA` e `METRICAS_PORTA=9000`); a Web App em 4, com `nginxinc/nginx-unprivileged`. Imagens de terceiros com etiquetas exatas (`postgres:16.16`, `rabbitmq:4.1.8-management`, `prom/prometheus:v3.16.0`, `grafana/grafana:13.3.2`), mudadas em todos os sítios ao mesmo tempo (`services/*/Dockerfile`, `CLAUDE.md`).

| | Desenvolvimento (`deploy/dev/`) | Produção (`deploy/prod/`) |
| --- | --- | --- |
| Onde | VM `metro-dev`, runner `[self-hosted, dev]`; ou o portátil | VM `metro-prod`, runner `[self-hosted, prod]` |
| Contentores | 9 (4 serviços, 3 bases, RabbitMQ, Keycloak) e mais 2 no perfil `observabilidade` (Prometheus, Grafana) | 11 a correr (nginx da frente, 4 serviços, 4 bases incluindo a do Keycloak, RabbitMQ, Keycloak). Cada serviço tem duas cores, e só a ativa está a correr (7.2) |
| Entrada | Cada serviço na sua porta (8000 a 8003); o nginx do contentor da Web App encaminha `/api/core/` e `/api/bilhetes/` | Só o nginx da frente: HTTPS na 443 e a 80 a redirecionar para HTTPS (desde 05/12, 7.6.1); o resto só na rede interna `metro-interna` |
| Portas só no `127.0.0.1` | AMQP 5672, Prometheus 9090, Grafana 3000 | — |
| Keycloak | `start-dev`, arrancado à mão | `start`, com base própria (`keycloak-db`) |
| Reinício | `restart: unless-stopped` | `restart: unless-stopped`: depois de um reboot da VM, tudo volta sem intervenção |

**Rotas da produção** (`deploy/prod/README.md`). O nginx tira o prefixo das APIs: `/api/core/linhas` chega ao Core como `/linhas`.

| Caminho público | Destino |
| --- | --- |
| `/` | Web App |
| `/api/core/…`, `/api/bilhetes/…`, `/api/notificacoes/…` | O serviço, sem o prefixo |
| `/auth/…` | Keycloak (`KC_HTTP_RELATIVE_PATH=/auth`) |
| `/health` | O próprio nginx |

O nginx passa os `X-Forwarded-*` e o `X-Correlation-ID`, que volta na resposta.

**Um serviço em baixo (RNF-01).** Os upstreams usam `resolve` (`valid=5s`): o nginx arranca com serviços parados, um serviço parado só dá erro nas suas rotas (`504` nos primeiros ~5 s, depois `502`) e, quando volta, é encontrado em ~5 s.

**Runners.** Em 6.1; as imagens vêm sempre do GHCR (6.3).

## 7.2 Estratégia de deploy (blue-green)

**Em dev: recriação do contentor**, com o serviço uns segundos em baixo e smoke test com rollback (6.5). Até 02/12, a produção fazia o mesmo (`promover.sh`).

**Em produção: blue-green (RNF-16, #77), ativo desde 02/12** (PR #81 e #84; `deploy/prod/BLUEGREEN.md`).

- **Duas cores por serviço** (`docker-compose.cores.yml`); a cor ativa está só em `nginx/cores/ativas.conf`, gerado pelo script.
- **Troca** (`bluegreen.sh`) e rollback: os passos da 6.4. Se a cor nova falhar antes da troca, o tráfego nunca lá chega (`falhou_antes_da_troca`).
- **Trinco** (`mkdir`, atómico) contra duas operações ao mesmo tempo, além do grupo `producao`.
- **Relay com as duas cores:** seguro com `FOR UPDATE SKIP LOCKED`; pode haver duplicados, e os consumidores são idempotentes pelo `id_evento`.
- **Migrações expand/contract:** a versão anterior corre sobre o esquema novo, também depois de um rollback.

**Prova fora de produção** (`testes-bluegreen/testar.sh`, PR #81), com tráfego contínuo pelo nginx e um mínimo de 100 pedidos por caso:

| Caso | Portátil (pedidos, erros) | metro-dev (pedidos, erros) |
| --- | --- | --- |
| a: troca A → B | 297, 0 | 1653, 0 |
| b1: versão que não arranca (falha antes da troca) | 849, 0 | 6401, 0 |
| b2: falha depois da troca (rollback automático) | 312, 0 | 1422, 0 |
| c: rollback manual | 257, 0 | 1724, 0 |
| Outbox no caso a | 160/160 publicadas, 0 duplicados | 170/170, 0 duplicados |

A prova com tráfego contínuo cobre só o Core; o mecanismo é o mesmo nos outros serviços. A ativação também foi provada fora de produção (`testar-ativacao.sh`: à data do PR #84, 5 casos, a a e, 5/5 no portátil e na metro-dev; o caso f, do HTTPS, veio na #106, e o valor final são 6 casos).

**Ativação em produção (02/12).** Run 46987008457, "Arranque da produção", 22:38 UTC, com sucesso, com os SHAs em produção (core, bilhetes e notificações `213bc02`, web `00b1b04`), depois de cópias manuais das 4 bases e da etiqueta `prod-antes-ativacao` (PR #84). Verificado na metro-prod: os 4 serviços saudáveis na cor blue, nenhum contentor sem cor, cópias automáticas em `copias/antes-ativacao-20261202T223902Z/` (pasta `700`), migrações aplicadas pela primeira vez (7.4) e o `keycloak-db` não recriado.

**Primeira troca e prova do RNF-16 em produção.** A Web App foi a primeira, às 22:43:49 UTC (blue → green, 51 s; run 46987815214); no Core repetiu-se a prova: rollback automático em 83 s (46988695833), promoção real em 45 s (46989043776), rollback manual em 42 s (46989290501) e promoção final em 45 s (46989531076). No fim, os 4 serviços em `d477bf2`, cor green (6.4).

## 7.3 Configuração e segredos (RNF-10)

**Configuração em código.** Compose, nginx de produção, realm do Keycloak (o mesmo nos dois ambientes; o `arrancar.sh` troca os URLs do cliente `web`), Prometheus, regras e testes, e provisioning do Grafana chegam às VMs pelo checkout do runner (`deploy/*/README.md`).

**Segredos.** Só os nomes; os valores existem só nos GitHub Secrets e no `.env` de cada VM.

| Ambiente | Segredos | Fonte |
| --- | --- | --- |
| Dev | `POSTGRES_PASSWORD`, `BILHETES_DB_PASSWORD`, `NOTIFICACOES_DB_PASSWORD`, `RABBITMQ_PASSWORD`, `GRAFANA_ADMIN_PASSWORD` (opcional) | `deploy/dev/README.md`, "Segredos do repositório usados pelo deploy" |
| Produção | `PROD_CORE_DB_PASSWORD`, `PROD_BILHETES_DB_PASSWORD`, `PROD_NOTIFICACOES_DB_PASSWORD`, `PROD_KEYCLOAK_DB_PASSWORD`, `PROD_RABBITMQ_PASSWORD`, `PROD_KEYCLOAK_ADMIN_PASSWORD` | `deploy/prod/README.md`, "Onde estão os segredos" |

- **O `.env` é escrito pelos scripts, nunca à mão** (`600`; em dev o `actions/checkout` apaga-o na execução seguinte). A promoção não recebe segredos `PROD_*`: só troca a linha da imagem.
- **Passwords geradas e enviadas por pipe** (`openssl rand -hex 24 | gh secret set <nome>`), só com letras e algarismos, porque vão em URLs.
- **Nos logs, só nomes**; nos testes de integração as passwords são geradas no job e mascaradas.
- **Rotação manual:** o Postgres e o RabbitMQ só usam o segredo ao criar o volume, por isso muda-se primeiro dentro da base (ou com o `rabbitmqctl`) e só depois no GitHub.

**Riscos aceites** (`deploy/prod/README.md`):

- O plano Free não tem environments em repositórios privados: um workflow de qualquer branch pode ler os `PROD_*`, e a verificação de quem lança só protege os dois workflows de produção. Mitigações: só os três membros têm escrita, os PRs em `.github/workflows/` são revistos e os valores só servem para a VM, cujas bases não estão expostas.
- As passwords aparecem em `docker inspect` para quem está no grupo `docker` da VM.
- A consola de administração do Keycloak está acessível pelo nginx a partir da rede do DEI. Deve ser restringida antes de haver IP público.

## 7.4 Dados persistentes

**Uma base por serviço, cada uma com o seu volume** (`metroisjustabus-prod_*-dados`): `core-db`, `bilhetes-db`, `notificacoes-db`, `keycloak-db` e o RabbitMQ; em dev, sem o Keycloak e com o Prometheus.

**Migrações do esquema (#76).** O `migrar.sh` (`deploy/dev/README.md`, PR #80) corre antes de recriar o serviço:

- tabela `esquema_migracoes` por base (nome, checksum SHA-256, data, modo `aplicada` ou `linha de base`); um script registado nunca volta a correr, e um editado depois de aplicado é recusado;
- valida a pasta inteira antes de aplicar; cada script corre numa transação com o seu registo;
- **linha de base:** nas bases que já existiam, cada script antigo é detetado pelos objetos que cria e registado sem correr (o `setval` do Core 02 e o `UPDATE` do Bilhetes 03 só eram seguros por causa do código); um estado parcial ou fora de ordem dá erro sem escrever;
- **scripts novos:** nunca editar um aplicado, sem `BEGIN`/`COMMIT` de topo nem `CREATE INDEX CONCURRENTLY`, compatíveis com a versão anterior.

Os testes (`testes-migracoes/testar.sh`, também na pipeline) passam 12/12 (eram 10 na #76; a #99 juntou 2) e, com versões estragadas do `migrar.sh`, falham os casos certos (2 a 5, 9 e 7).

**Em produção, são automáticas desde a ativação (02/12)**: no arranque e em cada promoção, com o `migrar.sh` e os scripts **do SHA promovido**. Se uma falhar, a promoção para e a versão anterior continua. As montagens do `initdb.d` saíram do compose; até à ativação, os scripts eram aplicados à mão.

**Primeira execução em produção** (o arranque de ativação, run 46987008457), pela `esquema_migracoes` de cada base:

| Base | `linha de base` (já existia, registado sem correr) | `aplicada` (corrida nesse arranque) |
| --- | --- | --- |
| Core | `01`, `02` | `03` |
| Bilhetes | `01` | `02`, `03`, `04` |

O `03-linhas-ativas` do Core (#9, commit `ef05a7a`, 29/11, posterior ao `213bc02` em produção) nunca tinha chegado pelo `initdb.d`: a linha de base deu pela falta e o `migrar.sh` aplicou-o. No Bilhetes só havia o `01`; o `02` a `04` foram aplicados de verdade (`esquema_migracoes` das duas bases, 02/12).

**Cópias de segurança.** Não há mecanismo periódico. Há três conjuntos de cópias, todos manuais ou de um só momento:

- **Na ativação, automáticas:** `.env`, compose, `destinos.conf` e `pg_dump -Fc` das 4 bases em `copias/antes-ativacao-20261202T223902Z/` (pasta `700`, ficheiros `600`, fora das montagens), enquanto a ativação puder ser revertida.
- **Antes da ativação, manual:** um `pg_dump` das 4 bases de produção (PR #84).
- **Em dev:** um `pg_dump` manual antes do PR #80.

O DEI não respondeu sobre cópias das VMs, por isso não há snapshots. Há as cópias das bases antes de cada alteração de esquema em produção (em `~/backups`, pasta `700` e ficheiros `600`) e as `copias/antes-ativacao-*`.

**Perda de dados.** Os READMEs proíbem o `docker compose down -v`, que apaga as bases e, em produção, as contas dos passageiros.

## 7.5 Monitorização, logs e diagnóstico de falhas

**Logs (RNF-12).** Uma linha JSON por evento (`timestamp`, `nivel`, `servico`, `logger`, `mensagem`, `correlation_id`) e uma de acesso por pedido; o ID vem do `X-Correlation-ID` e passa para os eventos. O nginx de produção também escreve uma linha JSON por pedido. Nunca se registam tokens, cabeçalhos, corpos nem query strings (RNF-10, RNF-11). Para seguir um pedido:

```bash
docker compose logs --no-log-prefix nginx core bilhetes notificacoes | grep '"<correlation_id>"'
```

**Exceção conhecida:** o log de erros do nginx (por exemplo, `no live upstreams`) regista o pedido completo, com a query string; o formato não é configurável, e o nível não se baixa porque são as linhas do diagnóstico. Por isso, as APIs nunca põem dados sensíveis na query string (`deploy/prod/README.md`).

**Métricas (#74).** `/metrics` na porta interna 9000, nunca publicada nem encaminhada (na da API dá 404). Há 3 famílias (`metro_http_pedidos_total`, `metro_http_erros_total` `4xx`/`5xx` e o histograma `metro_http_duracao_segundos`), por serviço, método, rota e código; a rota é o modelo, nunca o caminho real, e as etiquetas não levam IDs, códigos nem tokens. O RabbitMQ exporta as mensagens por fila.

**Prometheus e Grafana em dev** (`deploy/dev/README.md`, PR #78). Perfil `observabilidade`, portas só em `127.0.0.1` (túnel SSH), Grafana sem acesso anónimo, configuração e painel (pedidos/s, erros/s, p95, mensagens por fila) em código.

**Alerta `TaxaDeErros5xxAlta`.** Mais de 5% de 5xx durante 5 minutos, com pelo menos 1 pedido por minuto. O `promtool` prova 4 casos (dispara com 10%; não com 1%, com um pico de 3 minutos nem com tráfego quase nulo; 6.2, gate 2). Não há Alertmanager.

**Em produção (#139).** Os mesmos Prometheus e Grafana, num projeto compose próprio (`metro-observabilidade`) que não toca nos serviços. O Prometheus entra na rede interna e descobre pelo DNS do Docker só as cores a correr, por isso uma troca não pede reconfiguração. Portas só em `127.0.0.1`; liga-se pelo `observabilidade-prod.yml`, que verifica a cor ativa de cada serviço. Prova fora de produção: `testes-observabilidade/testar.sh`.

Evidência: ligada a 07/12/2026 pelo workflow `observabilidade-prod.yml`, nos runs 47815544241 (11:59 UTC) e 47816786172 (12:07 UTC, novo `ligar` com a password definida pela equipa), ambos com sucesso. O acesso foi só por túnel SSH.

![Figura 7.1 — Alvos do Prometheus em produção](figuras/producao-prometheus-alvos.png)

*Figura 7.1 — Alvos do Prometheus em produção, todos UP: `core-green`, `bilhetes-blue`, `notificacoes-blue`, `rabbitmq` e `rabbitmq-filas`.*

![Figura 7.2 — Painel do Grafana em produção](figuras/producao-grafana-painel.png)

*Figura 7.2 — Painel do Grafana em produção: pedidos/s por serviço, 0 erros, p95 do Core ~22 ms e das Notificações ~10 ms, filas vazias.*

**Diagnóstico de falhas.**

| Sintoma | Onde ver | Fonte |
| --- | --- | --- |
| Deploy ou promoção falhados | O resumo e o log do job (`::error::`); em produção, a linha do `historico-promocoes.jsonl` | 6.5 |
| Um serviço não responde | `docker compose ps` (healthy) e `docker compose logs --tail 100 <serviço>` | `deploy/prod/README.md`, "Se a VM reiniciar" |
| Eventos que não saem | Nos logs, `relay do outbox sem conseguir publicar`, com a classe do erro e a espera; na base, a contagem de linhas do `outbox` com `publicado_em IS NULL` | `deploy/dev/README.md`, "RabbitMQ" |
| Estado do broker | `rabbitmqctl list_queues`, `list_users`, `status` (em produção, a interface de gestão não está exposta) | `deploy/prod/README.md`, "Logs e diagnóstico" |
| Um pedido concreto | `grep` pelo `correlation_id` nos logs do nginx e dos serviços | acima |

## 7.6 Limitações atuais

| Limitação | Fonte |
| --- | --- |
| HTTPS com autoridade própria (mkcert, plano B da #106, o DEI não respondeu), só nos computadores do grupo com o `rootCA.pem` instalado; sem IP público nem DNS: o acesso à produção é só pela rede privada do DEI. O certificado do DEI substitui-o se chegar. Ver 7.6.1 | `deploy/prod/README.md`, topo, "Ativar o HTTPS" e "Riscos aceites" |
| A prova do blue-green com tráfego contínuo cobre só o Core. Em produção, os 4 serviços já fizeram a troca, mas sem essa medição | `deploy/prod/BLUEGREEN.md`, "Limitação"; 7.2 |
| Cópias de segurança: sem mecanismo periódico; só as cópias automáticas da ativação e os pg_dump manuais | 7.4 |
| Issue #58 (aberta): no nginx de produção, um `%2F` num ID passa a separar segmentos | `gh issue view 58` |
| Observabilidade em produção (#139) só por túnel SSH e ligada à mão (`observabilidade-prod.yml`); o RabbitMQ de produção é só informativo | `deploy/prod/README.md`, "Monitorização" |
| Sem Alertmanager: o alerta não notifica ninguém | `deploy/dev/README.md`, "Alerta `TaxaDeErros5xxAlta`" |
| Testes de sistema sem login e só de leitura: os fluxos com sessão continuam em testes manuais | `tests-sistema/README.md`, "Limitações" |
| O rollback de dev não repete o smoke test com a versão anterior | `deploy/dev/deploy.sh` l.269–279 |
| O `deploy.ps1` (Windows) não garante o RabbitMQ, o Prometheus nem o Grafana, e não corre as migrações | `deploy/dev/README.md`, "O que o `deploy.sh` faz" |
| Segredos de produção sem environment protegido (plano Free) | `deploy/prod/README.md`, "Riscos aceites" |
| Rotação de passwords manual | `deploy/prod/README.md`, "Passwords: o que acontece quando mudam" |

### 7.6.1 HTTPS: o plano B (#106)

**Porquê o plano B.** O DEI não respondeu aos pedidos de certificado e de DNS (o helpdesk só reencaminhou), por isso a produção não tem IP público nem DNS e seguiu-se o plano B (#106).

**Certificado.** A autoridade foi criada com o mkcert no portátil do Diogo, e a chave da autoridade nunca sai de lá. O certificado cobre `10.17.0.204` e `metroisjustabus.dei.uc.pt` e foi emitido a 04/12/2026 às 15:43:49 UTC e é válido até 04/03/2029 às 15:43:49 UTC. No servidor ficam `fullchain.pem` (644), `privkey.pem` (600) e `rootCA.pem` (644).

**nginx.** A porta 443 serve as rotas; a 80 redireciona com 301 para HTTPS; a 8080 só está em `127.0.0.1` da VM, para as verificações internas. O nginx corre com o UID do dono da chave privada. Não há HSTS enquanto o certificado for de uma autoridade privada.

**Keycloak e serviços.** `url_publico` é `https://10.17.0.204`; o `urls-cliente-web.sh` atualiza em cada arranque os redirect URIs do cliente `web`. O `CORE_URL` das Notificações passou a `http://nginx:8080/api/core`.

**Ativação.** A primeira ativação do HTTPS recria o nginx uma vez: cerca de 2,5 s sem serviço, medido.

**Limitações.** Os browsers só confiam no site depois de instalada a autoridade: o Chrome e o Edge sim; o Firefox não, porque tem o seu próprio repositório de certificados. O `curl` do Windows precisa de `--ssl-no-revoke`. Sem IP público nem DNS, o acesso continua só pela rede privada do DEI. Fonte: `deploy/prod/README.md`, "Ativar o HTTPS".

**Operação a 05/12.**

| Operação | Run | Resultado |
| --- | --- | --- |
| Arranque da produção com HTTPS | 47510617778 | 10:40:59 → 10:42:20 UTC, 1 min 21 s, sucesso |
| Promoção do Core para `47237e2` | 47539738781 | 16:03:16 → 16:04:25 UTC, 1 min 9 s, sucesso |
| Promoção da Web App para `47237e2` | 47539874201 | 16:04:42 → 16:05:54 UTC, 1 min 12 s, sucesso |

As promoções foram verificadas com o `/version`, 200 na pesquisa e 401 no histórico de perturbações sem login. Antes destas duas houve mais 4 promoções com sucesso depois do arranque (10:51 a 10:56 UTC; runs 47511525765, 47511644382, 47511764508 e 47511877658), por isso o `historico-promocoes.jsonl` tem 16 registos: 3 de 29/11, 7 de 02/12 e 6 de 05/12.
