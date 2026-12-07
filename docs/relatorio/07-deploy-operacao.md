# 7. Deploy e operação

> Responsável: Diogo. O enunciado pede: contentores, configuração da infraestrutura, estratégia de deploy, gestão de configuração e segredos, dados persistentes, monitorização, logs e mecanismos de diagnóstico de falhas.

O sistema corre em dois ambientes separados, cada um numa VM do DEI com o seu runner, e tudo corre em contentores com a configuração no repositório. Os segredos estão só nos GitHub Secrets e num `.env` com permissões `600` escrito pelos scripts de deploy. Em dev, o esquema das bases é migrado com registo e checksums, e há métricas, um alerta e logs em JSON com o ID de correlação. Desde 02/12, a produção usa o blue-green: a versão nova sobe ao lado da que está a servir, só recebe tráfego depois de verificada, e há rollback automático e manual. As migrações do esquema também são automáticas. Os quatro serviços já foram promovidos assim para a versão final. O HTTPS está ligado na produção desde 05/12, com um certificado de uma autoridade própria (7.6.1), porque o DEI não respondeu aos pedidos. A observabilidade em produção fica como melhoria futura (só há `/metrics` e logs em JSON). As limitações estão em 7.6.

## 7.1 Contentores e infraestrutura

**Imagens.** Cada serviço Python tem um Dockerfile em 3 etapas: `base` (dependências e código), `teste` (mais as dependências de dev e os testes, usada só pela pipeline) e `final` (a imagem publicada, com o utilizador `appuser` em vez de root, `APP_COMMIT_SHA` e `METRICAS_PORTA=9000`). A Web App tem 4 etapas e serve os ficheiros com `nginxinc/nginx-unprivileged`. As imagens de terceiros usam etiquetas exatas (`postgres:16.16`, `rabbitmq:4.1.8-management`, `prom/prometheus:v3.16.0`, `grafana/grafana:13.3.2`), mudadas em todos os sítios ao mesmo tempo. Fonte: `services/*/Dockerfile`; `CLAUDE.md`, "Stack".

| | Desenvolvimento (`deploy/dev/`) | Produção (`deploy/prod/`) |
| --- | --- | --- |
| Onde | VM `metro-dev`, runner `[self-hosted, dev]`; ou o portátil | VM `metro-prod`, runner `[self-hosted, prod]` |
| Contentores | 9 (4 serviços, 3 bases, RabbitMQ, Keycloak) e mais 2 no perfil `observabilidade` (Prometheus, Grafana) | 11 a correr (nginx da frente, 4 serviços, 4 bases incluindo a do Keycloak, RabbitMQ, Keycloak). Cada serviço tem duas cores, e só a ativa está a correr (7.2) |
| Entrada | Cada serviço na sua porta (8000 a 8003); o nginx do contentor da Web App encaminha `/api/core/` e `/api/bilhetes/` | Só o nginx da frente: HTTPS na 443 e a 80 a redirecionar para HTTPS (desde 05/12, 7.6.1); o resto só na rede interna `metro-interna` |
| Portas só no `127.0.0.1` | AMQP 5672, Prometheus 9090, Grafana 3000 | — |
| Keycloak | `start-dev`, arrancado à mão | `start`, com base própria (`keycloak-db`) |
| Reinício | `restart: unless-stopped` | `restart: unless-stopped`: depois de um reboot da VM, tudo volta sem intervenção |

Fonte: `deploy/dev/docker-compose.yml`, `deploy/prod/docker-compose.yml`; `deploy/prod/README.md`, topo, "Ficheiros" e "Se a VM reiniciar"; `deploy/dev/README.md`, "Keycloak".

**Rotas da produção.** O nginx tira o prefixo das APIs: `/api/core/linhas` chega ao Core como `/linhas`.

| Caminho público | Destino |
| --- | --- |
| `/` | Web App |
| `/api/core/…`, `/api/bilhetes/…`, `/api/notificacoes/…` | O serviço, sem o prefixo |
| `/auth/…` | Keycloak (`KC_HTTP_RELATIVE_PATH=/auth`) |
| `/health` | O próprio nginx |

Em todos os pedidos, o nginx passa os cabeçalhos `X-Forwarded-*` e o `X-Correlation-ID` (o do cliente ou um gerado por ele), que volta na resposta. Fonte: `deploy/prod/README.md`, "Rotas".

**Um serviço em baixo (RNF-01).** Os upstreams dos serviços estão só em `nginx/cores/ativas.conf` (incluído pelo `destinos.conf` da pasta fixa) e usam `resolve` (DNS interno do Docker, `valid=5s`). O nginx arranca mesmo com serviços parados. Um serviço parado só dá erro nas suas rotas: `504` nos primeiros ~5 s e depois `502`. Quando o serviço volta, mesmo com outro IP, o nginx encontra-o em ~5 s sem ser reiniciado. Fonte: `deploy/prod/README.md`, "Um serviço em baixo (RNF-01)".

**Runners.** Os jobs que usam o Docker do ambiente correm no runner da própria VM, e as imagens vêm sempre do GHCR (6.3). Os jobs que não precisam da VM (autorização, verificação do SHA) correm em `ubuntu-latest`. Fonte: `runs-on` nos workflows (6.1).

## 7.2 Estratégia de deploy (blue-green)

**Em dev: recriação do contentor.** O deploy de um serviço recria só esse contentor, com o mesmo nome. O serviço fica uns segundos em baixo, e o smoke test com rollback (6.5) protege contra uma versão que não arranca. Até 02/12, a produção fazia o mesmo (`promover.sh`, `up --no-deps`). Fonte: `deploy/dev/README.md`, "O que o `deploy.sh` faz"; 6.4.

**Em produção: blue-green (RNF-16, #77), ativo desde 02/12.** Preparado e provado no PR #81, e ligado à produção no PR #84: a promoção usa o `bluegreen.sh` e o rollback manual tem o seu workflow (6.4). Fonte: `deploy/prod/BLUEGREEN.md`, "Estado"; PR #81; PR #84.

- **Duas cores por serviço** (`core-blue`/`core-green`, …), numa sobreposição do compose (`docker-compose.cores.yml`). A cor ativa está só em `nginx/cores/ativas.conf`, gerado pelo script e nunca editado à mão.
- **Troca** (`bluegreen.sh`), em 8 passos: trinco; imagem confirmada no GHCR; migrações; a cor inativa sobe com a imagem nova; verificação pela rede interna (health e `/version` com o SHA) antes de receber tráfego; `ativas.conf` novo, `nginx -t` e reload; verificação pelo nginx da frente e 30 s de observação; só então para a cor anterior.
- **Rollback automático** se a verificação depois da troca falhar, e **rollback manual** com `--rollback`. Se a cor nova falhar antes da troca, o nginx não muda e o tráfego nunca lá chega (`falhou_antes_da_troca`).
- **Trinco** contra duas operações ao mesmo tempo (uma pasta criada com `mkdir`, que é atómico), além do grupo de concurrency `producao`.
- **Relay do outbox com as duas cores:** seguro sem mudar o código, porque cada lote é reservado com `FOR UPDATE SKIP LOCKED` e só as linhas confirmadas pelo broker são marcadas. Pode haver duplicados (entrega pelo menos uma vez); os consumidores são idempotentes pelo `id_evento`.
- **Migrações expand/contract:** a versão anterior corre sobre o esquema novo durante a troca e depois de um rollback, que não desfaz migrações.

Fonte: `deploy/prod/BLUEGREEN.md`.

**Prova fora de produção.** O `deploy/prod/testes-bluegreen/testar.sh` corre num projeto compose de teste, com `.env` falso, com tráfego contínuo pelo nginx durante cada operação e um mínimo de 100 pedidos por caso:

| Caso | Portátil (pedidos, erros) | metro-dev (pedidos, erros) |
| --- | --- | --- |
| a: troca A → B | 297, 0 | 1653, 0 |
| b1: versão que não arranca (falha antes da troca) | 849, 0 | 6401, 0 |
| b2: falha depois da troca (rollback automático) | 312, 0 | 1422, 0 |
| c: rollback manual | 257, 0 | 1724, 0 |
| Outbox no caso a | 160/160 publicadas, 0 duplicados | 170/170, 0 duplicados |

Fonte: PR #81, "Prova fora de produção". A prova com tráfego contínuo cobre só o Core; o mecanismo é o mesmo nos outros serviços (`BLUEGREEN.md`, "Limitação"). A ativação também foi provada fora de produção (`testar-ativacao.sh`, à data do PR #84 com 5 casos, a a e, 5/5 no portátil e na metro-dev, partindo do estado de produção de então; o caso f, do HTTPS, acrescentou-se na #106, e o valor final são 6 casos). Fonte: PR #84, "Prova da ativação".

**Ativação em produção (02/12).** É o primeiro arranque depois do merge da ativação (PR #84): run 46987008457, "Arranque da produção", às 22:38 UTC, com sucesso, com os SHAs que estavam em produção (core, bilhetes e notificações `213bc02`, web `00b1b04`). Antes, foram feitas cópias manuais das 4 bases e criada a etiqueta `prod-antes-ativacao`, para a reversão (PR #84, "Como foi feito"). Resultado, verificado na metro-prod:

- os 4 serviços a correr na cor blue (`*-blue`), saudáveis, e nenhum contentor sem cor;
- as cópias automáticas em `copias/antes-ativacao-20261202T223902Z/`, com a pasta em `700` (7.4);
- as migrações aplicadas em produção pela primeira vez (7.4);
- o `keycloak-db` não foi recriado.

**Primeira troca e prova do RNF-16 em produção.** A primeira troca foi a da Web App, às 22:43:49 UTC (blue → green, 51 s; run 46987815214). Seguiram-se as Notificações e o Bilhetes. No Core repetiu-se em produção a prova feita fora dela:

1. promoção com `simular_falha=true`: rollback automático para blue em 83 s, run vermelho de propósito (46988695833);
2. promoção real para green, 45 s (46989043776);
3. rollback manual pelo `rollback-prod.yml`, de volta a blue, 42 s (46989290501);
4. promoção final para green, 45 s (46989531076).

No fim, os 4 serviços estão em `d477bf2`, todos na cor green. Fonte: `historico-promocoes.jsonl` da metro-prod e os runs (6.4).

## 7.3 Configuração e segredos (RNF-10)

**Configuração em código.** Tudo o que define os ambientes está no repositório e chega às VMs pelo checkout do runner: os dois compose, o nginx de produção (`destinos-bluegreen.conf`, `rotas.conf`, `metro.conf` e o `metro_https.conf`, o HTTPS com certificado de uma autoridade própria), o realm do Keycloak (`deploy/dev/keycloak/`, usado nos dois ambientes; o `arrancar.sh` troca os URLs do cliente `web`), o Prometheus, as regras de alerta e os seus testes, e o provisioning e o painel do Grafana. Fonte: `deploy/prod/README.md`, "Ficheiros"; `deploy/dev/README.md`, "Prometheus e Grafana".

**Segredos.** Só os nomes; os valores existem só nos GitHub Secrets e no `.env` de cada VM.

| Ambiente | Segredos | Fonte |
| --- | --- | --- |
| Dev | `POSTGRES_PASSWORD`, `BILHETES_DB_PASSWORD`, `NOTIFICACOES_DB_PASSWORD`, `RABBITMQ_PASSWORD`, `GRAFANA_ADMIN_PASSWORD` (opcional) | `deploy/dev/README.md`, "Segredos do repositório usados pelo deploy" |
| Produção | `PROD_CORE_DB_PASSWORD`, `PROD_BILHETES_DB_PASSWORD`, `PROD_NOTIFICACOES_DB_PASSWORD`, `PROD_KEYCLOAK_DB_PASSWORD`, `PROD_RABBITMQ_PASSWORD`, `PROD_KEYCLOAK_ADMIN_PASSWORD` | `deploy/prod/README.md`, "Onde estão os segredos" |

- **O `.env` é escrito pelos scripts e nunca à mão.** Em dev, o `deploy.sh` escreve-o com `chmod 600` em cada deploy, e o `actions/checkout` apaga-o na execução seguinte. Em produção, o `arrancar.sh` escreve-o na pasta fixa, com permissões `600`. A promoção não recebe nenhum segredo `PROD_*`: só troca a linha da imagem. Fonte: `deploy/dev/README.md`, passo 2; `deploy/prod/README.md`, "Onde estão os segredos"; `promover-prod.yml`, comentário do passo.
- **Passwords geradas e enviadas por pipe.** `openssl rand -hex 24 | gh secret set <nome>`: ninguém as escreve nem as vê. Só têm letras e algarismos, porque vão dentro de URLs (`DATABASE_URL`, `RABBITMQ_URL`). Fonte: `deploy/prod/README.md`, "Primeiro arranque", passo 1.
- **Nos logs, só nomes.** Um segredo em falta ou inválido dá um erro com o nome, nunca com o valor. Nos testes de integração, as passwords são geradas no job e mascaradas (`::add-mask::`). Fonte: `deploy/dev/README.md`, "Segredos…"; `servico.yml` l.114–115.
- **Rotação manual.** O Postgres e o RabbitMQ só usam a password do segredo quando criam o volume: para mudar uma password, muda-se primeiro dentro da base (ou com o `rabbitmqctl`) e só depois no GitHub. Fonte: `deploy/prod/README.md`, "Passwords: o que acontece quando mudam"; `deploy/dev/README.md`, "Volume criado com outra password".

**Riscos aceites** (`deploy/prod/README.md`, "Riscos aceites"):

- O plano Free não tem environments em repositórios privados. Por isso, os segredos `PROD_*` são segredos do repositório, que um workflow de qualquer branch pode ler. A verificação de quem lança só protege os dois workflows de produção. Mitigações: só os três membros têm escrita, os PRs que mexem em `.github/workflows/` são revistos, e os valores só servem para a VM, cujas bases não estão expostas.
- As passwords aparecem em `docker inspect` para quem está no grupo `docker` da VM.
- A consola de administração do Keycloak está acessível pelo nginx a partir da rede do DEI. Deve ser restringida antes de haver IP público.

## 7.4 Dados persistentes

**Uma base por serviço, cada uma com o seu volume.** Em produção: `core-db`, `bilhetes-db`, `notificacoes-db` e `keycloak-db`, e ainda o volume do RabbitMQ (`metroisjustabus-prod_*-dados`). Em dev, o mesmo sem o Keycloak, e mais o volume do Prometheus. Nenhum serviço lê a base de outro. Fonte: `volumes` dos dois `docker-compose.yml`; `CLAUDE.md`, "Arquitetura".

**Migrações do esquema (#76).** Em dev, o `deploy.sh` corre o `deploy/dev/migrar.sh` antes de recriar o Core, o Bilhetes ou as Notificações:

- uma tabela de controlo `esquema_migracoes` por base, com o nome, o checksum SHA-256, a data e o modo (`aplicada` ou `linha de base`); um script registado nunca volta a correr;
- cada script corre numa transação com o seu registo: se falhar, não fica nada dele e os seguintes não correm;
- antes de aplicar o que quer que seja, valida a pasta inteira: os nomes, a numeração, nenhum `BEGIN`/`COMMIT` de topo e os checksums dos scripts já aplicados. Um script aplicado e depois editado é recusado;
- **linha de base:** nas bases que já existiam, sem tabela de controlo, cada script antigo é detetado pelos objetos que cria e registado sem ser corrido. Um estado parcial ou fora de ordem dá erro, sem escrever nada. Os scripts antigos não se reaplicam porque o `setval` do Core 02 e o `UPDATE` do Bilhetes 03 só eram seguros por causa do código, não da base;
- **regras para scripts novos:** um ficheiro novo, nunca editar um aplicado; sem `BEGIN`/`COMMIT` de topo nem `CREATE INDEX CONCURRENTLY`; compatível com a versão anterior do serviço, porque o rollback não desfaz a migração.

Fonte: `deploy/dev/README.md`, "Migrações do esquema"; PR #80.

Os testes (`deploy/dev/testes-migracoes/testar.sh`, também na pipeline do Core, do Bilhetes e das Notificações) têm 12 casos e passam 12/12 (eram 10 na #76; as Notificações, #99, acrescentaram 2). Com versões estragadas do `migrar.sh`, falham os casos certos (2 a 5, 9 e 7). Fonte: PR #80, "Testes".

**Em produção, as migrações são automáticas desde a ativação (02/12)**, com o mesmo `migrar.sh`: no arranque, depois de as bases ficarem saudáveis, e em cada promoção do Core, do Bilhetes e das Notificações, com o `migrar.sh` e os scripts **do SHA promovido** (o `preparar-migracoes.sh` extrai-os com `git archive`). Se uma migração falhar, a promoção para e a versão anterior continua a servir. As montagens do `initdb.d` saíram do compose de produção. Até à ativação, os scripts eram aplicados à mão, com o psql de dentro do contentor. Fonte: `deploy/prod/README.md`, "Migrações automáticas (#76)" e "Recurso manual".

**Primeira execução em produção** (o arranque de ativação, run 46987008457), pela `esquema_migracoes` de cada base:

| Base | `linha de base` (já existia, registado sem correr) | `aplicada` (corrida nesse arranque) |
| --- | --- | --- |
| Core | `01`, `02` | `03` |
| Bilhetes | `01` | `02`, `03`, `04` |

O `03-linhas-ativas` do Core nunca tinha sido aplicado em produção. A deteção da linha de base deu pela falta dele, e o `migrar.sh` aplicou-o. O script é da #9 (commit `ef05a7a`, 29/11), posterior ao `213bc02` que estava em produção, e por isso nunca chegou pelo `initdb.d`. O `d477bf2`, promovido a seguir, já o usa (`services/core/app/repositorio.py`, `l.ativa`). No Bilhetes de produção só havia o `01`, também do `initdb.d`; o `02` a `04` foram aplicados de verdade, cada um na sua transação. Fonte: `esquema_migracoes` das duas bases de produção, recolhida a 02/12; `git show -s ef05a7a`; `git merge-base --is-ancestor ef05a7a 213bc02` (não é antecessor).

**Cópias de segurança.** Não há mecanismo periódico. Há três conjuntos de cópias, todos manuais ou de um só momento:

- **Na ativação, automáticas:** o arranque guardou, antes de mudar qualquer coisa, o `.env`, o `docker-compose.yml`, o `nginx/destinos.conf` e o `pg_dump -Fc` das 4 bases de produção, em `copias/antes-ativacao-20261202T223902Z/`, na pasta fixa da VM (pasta `700`, ficheiros `600`, fora de todas as montagens). Ficam enquanto a ativação puder ser revertida. Fonte: `deploy/prod/BLUEGREEN.md`, "Cópias de segurança".
- **Antes da ativação, manual:** um `pg_dump` das 4 bases de produção. Fonte: PR #84, "Como foi feito".
- **Em dev:** um `pg_dump` manual das bases antes do PR #80. Fonte: corpo do PR #80, "Depois do merge".

O DEI não respondeu sobre cópias das VMs, por isso não há snapshots das VMs. O que existe são as cópias das bases feitas pelo grupo antes de cada alteração de esquema em produção (em `~/backups`, pasta `700` e ficheiros `600`) e as cópias automáticas `copias/antes-ativacao-*` do `arrancar.sh`.

**Avisos contra a perda de dados.** Os dois READMEs proíbem o `docker compose down -v`, que apaga os volumes: em dev, as bases; em produção, também as contas dos passageiros. Fonte: `deploy/dev/README.md`, "Volume criado com outra password"; `deploy/prod/README.md`, "Se a VM reiniciar".

## 7.5 Monitorização, logs e diagnóstico de falhas

**Logs (RNF-12).** Os serviços Python escrevem uma linha JSON por evento no stdout, com `timestamp`, `nivel`, `servico`, `logger`, `mensagem` e `correlation_id`, e uma linha de acesso por pedido (`metodo`, `caminho` sem query string, `estado`, `duracao_ms`). O ID vem do cabeçalho `X-Correlation-ID`, ou é gerado, e passa para os eventos do outbox. O nginx de produção escreve também uma só linha JSON por pedido, com o `destino`. Nunca se registam tokens, cabeçalhos, corpos nem query strings (RNF-10, RNF-11). Para seguir um pedido pelo sistema:

```bash
docker compose logs --no-log-prefix nginx core bilhetes notificacoes | grep '"<correlation_id>"'
```

Fonte: `CLAUDE.md`, "Logs e ID de correlação"; `deploy/prod/README.md`, "Logs e diagnóstico".

**Exceção conhecida:** o log de erros do nginx (por exemplo, `no live upstreams`) regista o pedido completo, com a query string. O formato não é configurável, e o nível não se baixa porque são estas as linhas do diagnóstico. Por isso, as APIs nunca põem dados sensíveis na query string. Fonte: `deploy/prod/README.md`, "Logs e diagnóstico".

**Métricas (#74).** Cada serviço Python serve o `/metrics` na porta interna 9000, nunca publicada nem encaminhada pelo nginx; na porta da API dá 404. Há 3 famílias: `metro_http_pedidos_total`, `metro_http_erros_total` (`4xx` e `5xx`) e o histograma `metro_http_duracao_segundos`, por serviço, método, rota e código. A rota é o modelo (`/bilhetes/{bilhete_id}`), nunca o caminho real: as etiquetas não levam IDs, códigos de bilhete nem tokens. O RabbitMQ exporta as suas métricas, com as mensagens por fila. Fonte: `deploy/dev/README.md`, "Prometheus e Grafana"; PR #78.

**Prometheus e Grafana em dev.** No perfil `observabilidade` do compose, com as portas só em `127.0.0.1` (acesso por túnel SSH). O Grafana não tem acesso anónimo e recusa arrancar sem password. A configuração, a fonte de dados e o painel (pedidos/s, erros/s, p95 por serviço e mensagens por fila) estão em código. Fonte: `deploy/dev/README.md`, "Prometheus e Grafana"; PR #78.

**Alerta `TaxaDeErros5xxAlta`.** Dispara quando mais de 5% das respostas de um serviço são 5xx durante 5 minutos seguidos, só com pelo menos 1 pedido por minuto. Os testes do `promtool` provam 4 casos: dispara com 10%; não dispara com 1%, com um pico de 3 minutos nem com tráfego quase nulo. Correm na pipeline (6.2, gate 2). Não há Alertmanager: o alerta vê-se no Prometheus e no Grafana. Fonte: `deploy/dev/README.md`, "Alerta `TaxaDeErros5xxAlta`".

**Em produção (#139).** Os mesmos Prometheus e Grafana, com as mesmas regras e o mesmo painel, num projeto compose próprio (`metro-observabilidade`) que não toca nos serviços em execução. O Prometheus entra na rede interna da produção e descobre as cores do blue-green pelo DNS do Docker: só as cores a correr resolvem, por isso uma troca não deixa alvos em baixo nem pede reconfiguração. Portas só em `127.0.0.1` (túnel SSH). Liga-se e desliga-se pelo workflow `observabilidade-prod.yml` (só os membros do grupo), que verifica a cor ativa de cada serviço no Prometheus. Prova fora de produção: `deploy/prod/testes-observabilidade/testar.sh`. Fonte: `deploy/prod/README.md`, "Monitorização".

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

**Porquê o plano B.** O DEI não respondeu aos pedidos de certificado e de DNS: o helpdesk só reencaminhou o pedido, sem resposta. Por isso a produção não tem IP público nem DNS, e seguiu-se o plano B (#106): um certificado de uma autoridade própria.

**Certificado.** A autoridade foi criada com o mkcert no portátil do Diogo, e a chave da autoridade nunca sai de lá. O certificado cobre `10.17.0.204` e `metroisjustabus.dei.uc.pt` e foi emitido a 04/12/2026 às 15:43:49 UTC e é válido até 04/03/2029 às 15:43:49 UTC. No servidor ficam `fullchain.pem` (644), `privkey.pem` (600) e `rootCA.pem` (644).

**nginx.** A porta 443 serve as rotas; a 80 redireciona com 301 para HTTPS; a 8080 só está em `127.0.0.1` da VM, para as verificações internas. O nginx corre com o UID do dono da chave privada. Não há HSTS enquanto o certificado for de uma autoridade privada.

**Keycloak e serviços.** O `url_publico` é `https://10.17.0.204`. Em cada arranque, o `urls-cliente-web.sh` atualiza os redirect URIs do cliente `web` no Keycloak (idempotente). Uma correção encontrada pelo caminho: o `CORE_URL` das Notificações passou a `http://nginx:8080/api/core`.

**Ativação.** A primeira ativação do HTTPS recria o nginx uma vez: cerca de 2,5 s sem serviço, medido.

**Limitações.** Os browsers só confiam no site depois de instalada a autoridade: o Chrome e o Edge sim; o Firefox não, porque tem o seu próprio repositório de certificados. O `curl` do Windows precisa de `--ssl-no-revoke`. Sem IP público nem DNS, o acesso continua só pela rede privada do DEI. Fonte: `deploy/prod/README.md`, "Ativar o HTTPS".

**Operação a 05/12.**

| Operação | Run | Resultado |
| --- | --- | --- |
| Arranque da produção com HTTPS | 47510617778 | 10:40:59 → 10:42:20 UTC, 1 min 21 s, sucesso |
| Promoção do Core para `47237e2` | 47539738781 | 16:03:16 → 16:04:25 UTC, 1 min 9 s, sucesso |
| Promoção da Web App para `47237e2` | 47539874201 | 16:04:42 → 16:05:54 UTC, 1 min 12 s, sucesso |

As promoções foram verificadas com o `/version`, com 200 na pesquisa e com 401 no histórico de perturbações sem login. Entre o arranque e estas duas houve mais 4 promoções, todas com sucesso (10:51 a 10:56 UTC; runs 47511525765, 47511644382, 47511764508 e 47511877658). Com elas, o `historico-promocoes.jsonl` tem 16 registos: 3 de 29/11, 7 de 02/12 (o retrato da 6.4) e 6 de 05/12. Fonte: os runs e o `historico-promocoes.jsonl` da metro-prod.
