# Ambiente de desenvolvimento (`deploy/dev`)

O `docker-compose.yml` desta pasta serve para duas coisas:

- **No portátil:** `docker compose up -d --build` com um `.env` copiado do `.env.example`, e depois `bash migrar.sh --servico core` e `bash migrar.sh --servico bilhetes` para criar os esquemas (ver ["Migrações do esquema"](#migrações-do-esquema)). Quando o `.env.example` ganha variáveis novas, é preciso acrescentá-las ao `.env` local; senão as bases de dados não arrancam pela primeira vez.
- **Na metro-dev** (`10.17.0.206`, só pela VPN): a pipeline (`.github/workflows/servico.yml`, job "Deploy em desenvolvimento") corre o `deploy.sh` no checkout do runner `[self-hosted, dev]`.

O IP da metro-dev já mudou uma vez (era `10.17.0.189`) e pode voltar a mudar até o DEI o fixar.

## O que o `deploy.sh` faz

1. Guarda a imagem que está a correr, para o rollback.
2. Escreve o `.env` a partir dos segredos da pipeline, com `chmod 600`. O `.env` nunca vem do repositório e nunca se edita à mão na VM: o `actions/checkout` apaga-o em cada execução e o `deploy.sh` volta a escrevê-lo.
3. **Garante o RabbitMQ** (issue #43): `docker compose up -d --no-build --wait rabbitmq`. Se o contentor já está a correr com a mesma configuração, o compose não o recria. Depois confirma, pela API de gestão (`/api/whoami`), que o utilizador `metro` entra com o segredo. Se alguma destas verificações falhar, o script sai antes de tocar no serviço.
4. **Garante o Prometheus e o Grafana** (issue #74), só com o segredo `GRAFANA_ADMIN_PASSWORD`: `docker compose --profile observabilidade up -d --no-build --wait prometheus grafana` e depois um `SIGHUP` ao Prometheus, para recarregar a configuração e as regras. Sem o segredo, com um valor inválido, ou se não ficarem saudáveis, só um `::warning::`: o deploy do serviço continua (ver ["Prometheus e Grafana"](#prometheus-e-grafana)).
5. **Migra o esquema** (issue #76), só no Core e no Bilhetes: garante a base (`docker compose up -d --no-build --wait core-db` ou `bilhetes-db`) e corre o `migrar.sh` do serviço. Se falhar, o deploy para aqui e a versão anterior do serviço continua a correr (ver ["Migrações do esquema"](#migrações-do-esquema)).
6. Descarrega a imagem do serviço do GHCR e recria só esse contentor (RNF-15).
7. Smoke test (`/health` e `/version` com o SHA). Se falhar, rollback para a imagem anterior. O rollback não desfaz migrações: por isso cada script tem de funcionar com a versão anterior do serviço.

O `deploy.ps1` (Windows) não garante o RabbitMQ, o Prometheus nem o Grafana, nem escreve as suas variáveis, e não corre as migrações. Na metro-dev usa-se sempre o `deploy.sh`.

## Segredos do repositório usados pelo deploy

| Segredo | Para quê | Obrigatório |
| --- | --- | --- |
| `POSTGRES_PASSWORD` | Base de dados do Core (`core-db`) | Sempre |
| `BILHETES_DB_PASSWORD` | Base de dados do Bilhetes | No deploy do Bilhetes |
| `NOTIFICACOES_DB_PASSWORD` | Base de dados das Notificações | No deploy das Notificações |
| `RABBITMQ_PASSWORD` | RabbitMQ, utilizador fixo `metro` | Sempre (o broker é partilhado) |
| `GRAFANA_ADMIN_PASSWORD` | Grafana, utilizador fixo `admin` | Não: sem ele, o deploy salta o Prometheus e o Grafana com um aviso |

As passwords só podem ter letras e números, porque vão dentro de URLs (`DATABASE_URL`, `RABBITMQ_URL`) ou do `.env`. Se um segredo faltar ou for inválido, o erro (ou o aviso, no do Grafana) diz o nome do segredo, nunca o valor.

## Migrações do esquema

O esquema do Core (`init-db/`) e do Bilhetes (`init-db-bilhetes/`) é aplicado pelo `migrar.sh` (issue #76), e não pelo `/docker-entrypoint-initdb.d` do Postgres (essas montagens saíram do compose: num volume novo aplicavam os scripts sem registo). As Notificações continuam com o `init-db-notificacoes/` montado no `initdb.d`. As pastas mantêm o nome porque os testes de integração as usam (`TESTES_INIT_DB`).

```bash
bash migrar.sh --servico core       # ou bilhetes; na pasta deploy/dev
```

Como funciona:

- Cada base tem a tabela de controlo `esquema_migracoes` (`nome`, `checksum` SHA-256, `aplicada_em`, `modo`: `aplicada` ou `linha de base`). Um script registado nunca volta a correr.
- Os scripts `NN-nome.sql` da pasta que não estão registados aplicam-se por ordem, **cada um numa transação** com o seu registo: se um falhar, nada dele fica e os seguintes não correm.
- Antes de aplicar o que quer que seja, valida a pasta inteira: nomes `NN-[a-z0-9-]+.sql` sem números repetidos, nenhum `BEGIN`/`START TRANSACTION`/`COMMIT`/`END`/`ROLLBACK` de topo (o `BEGIN`/`END` dentro de um `DO $$ … $$` e o texto em comentários e strings não contam), e o checksum dos scripts já aplicados. Se um script aplicado foi editado: "O script X já foi aplicado em <data> com outro conteúdo. Os scripts aplicados não se editam: cria um script novo." Um script registado que já não está na pasta só dá um aviso.
- O checksum é calculado sobre o texto sem `\r`, e é esse texto que vai para o psql: o mesmo ficheiro com LF ou CRLF tem o mesmo checksum (o `.gitattributes` já força LF nos `.sql`).
- O psql corre dentro do contentor da base (`docker compose exec -T`), com o utilizador e a base do próprio contentor: nenhuma password passa pelos argumentos nem pelos logs.
- O `--pasta <dir>` muda a pasta dos scripts, e os argumentos depois de `--` vão para o `docker compose` (por omissão, o `docker-compose.yml` desta pasta). É assim que os testes e, mais tarde, a produção o usam.

### Linha de base

As bases que já existiam (a da metro-dev, a de produção e a do portátil) receberam os scripts pelo `initdb.d` ou à mão, sem registo. Quando a tabela de controlo ainda não existe, o `migrar.sh` deteta cada script anterior a este mecanismo **pelo seu efeito no esquema** e regista-o como `linha de base`, sem o correr:

| Serviço | Script | Objetos verificados |
| --- | --- | --- |
| Core | `01-rede.sql` | tabelas `linhas`, `paragens`, `linha_paragens` |
| Core | `02-horarios-perturbacoes.sql` | tabelas `tipos_dia`, `calendario_excecoes`, `viagens`, `viagem_horas`, `perturbacoes`, `perturbacao_paragens_nao_servidas`, `outbox` |
| Core | `03-linhas-ativas.sql` | coluna `linhas.ativa` |
| Bilhetes | `01-bilhetes.sql` | tabelas `tipos_bilhete`, `bilhetes` |
| Bilhetes | `02-tipos-ilimitados-so-passes.sql` | restrição `tipos_bilhete_ilimitado_so_passes` |
| Bilhetes | `03-primeira-validacao.sql` | coluna `bilhetes.primeira_validacao_em` |
| Bilhetes | `04-outbox.sql` | tabela `outbox` |

- Todos os objetos existem: aplicado (`linha de base`). Nenhum existe: por aplicar (corre a seguir, como `aplicada`). Só parte deles: erro "estado parcial".
- Os aplicados têm de ser os primeiros (01 a k). Um script aplicado depois de um por aplicar (p. ex. o 03 sem o 02) dá erro "estado inesperado".
- Nos dois erros, nada é escrito: corrige-se a base à mão e corre-se de novo. A tabela de controlo e os registos da linha de base são criados numa só transação.
- Porque não se reaplicam os scripts antigos: o `02` do Core volta a acertar a sequência das perturbações (`setval`), e o `02` do Core e o `03` do Bilhetes só não mexem em dados por invariantes do código (a aplicação não apaga linhas de exemplo; a compra escreve sempre a validade dos bilhetes com viagens), não da base.
- **Limite conhecido:** o `03` do Bilhetes aplicado à mão com o `ALTER` bem-sucedido e o `UPDATE` falhado seria visto como aplicado (em autocommit, as duas instruções não eram atómicas).
- Os scripts novos (Core `04`+, Bilhetes `05`+) não entram na lista: correm uma vez por base, pelo `migrar.sh`.

### Acrescentar uma migração

1. Um ficheiro novo com o número seguinte (p. ex. `init-db/04-<descricao>.sql`). **Nunca editar um script já aplicado**, nem os comentários: o checksum muda e o `migrar.sh` recusa tudo.
2. Sem `BEGIN`/`COMMIT` de topo (o `migrar.sh` já abre a transação) e sem `CREATE INDEX CONCURRENTLY` (não corre numa transação).
3. Compatível com a versão do serviço que está a correr: a migração corre antes de a versão nova arrancar, e o rollback do deploy não a desfaz. Para remover ou renomear uma coluna, primeiro uma versão que deixa de a usar e só depois a migração.
4. Não precisa de ser idempotente (corre uma vez por base), mas tem de funcionar numa base com dados.
5. O deploy do serviço aplica-a. Testes do `migrar.sh`: `bash deploy/dev/testes-migracoes/testar.sh` (também na pipeline do Core e do Bilhetes).

### Testes (`testes-migracoes/`)

O `testar.sh` arranca o `core-db` e o `bilhetes-db` do `testes-migracoes/compose.yml` num projeto próprio (`-p metro-testes-migracoes-<pid>`), com um `--env-file` falso gerado no momento, dados em tmpfs e sem portas. Nunca toca no projeto de dev nem lê nenhum `.env`, e faz `down -v` no fim, também quando falha. Os restos de execuções anteriores saem pela label `metro.testes=<MIGRACOES_ETIQUETA>` (`migracoes-local` por omissão; na pipeline, `migracoes-core` e `migracoes-bilhetes`). Cada caso começa com as bases vazias (a limpeza recusa outra base que não a `migracoes`) e usa cópias das pastas reais. A saída é só "OK 10/10" ou as falhas.

### Histórico dos scripts anteriores ao `migrar.sh`

- Core `03-linhas-ativas.sql` (#9, A-15): coluna `ativa` das linhas. Sem ela, `GET /paragens/{id}` (RF-03) dá 500.
- Bilhetes `02-tipos-ilimitados-so-passes.sql` (#25, RF-21): regra "viagens ilimitadas só nos passes" na base (a API já a aplica).
- Bilhetes `03-primeira-validacao.sql` (#27, RF-25): coluna `primeira_validacao_em` e a validade dos bilhetes com viagens comprados antes da #27. Sem a coluna, `POST /bilhetes` dá 500.
- Bilhetes `04-outbox.sql` (#59, RF-22, RNF-04): tabela `outbox` do Bilhetes. Sem ela, `POST /bilhetes` dá 500.

## RabbitMQ

- Imagem `rabbitmq:4.1.8-management`, a mesma da produção.
- **Portas:**
  - `15672` (interface de gestão) está publicada: `http://10.17.0.206:15672`, utilizador `metro`.
  - `5672` (AMQP) está publicada só em `127.0.0.1`. Os serviços chegam ao broker pela rede do compose (`rabbitmq:5672`) e ninguém precisa de AMQP do portátil para a metro-dev. No portátil, o loopback deixa correr um serviço fora do Docker contra o broker local.
- **`RABBITMQ_URL`:** o compose monta-o no Core, no Bilhetes e nas Notificações a partir de `RABBITMQ_DEFAULT_USER`/`RABBITMQ_DEFAULT_PASS` (`amqp://metro:<password>@rabbitmq:5672/`, vhost `/`). O Core usa-o desde a #16: o relay do outbox publica o `PerturbacaoAlterada` na exchange `metro.eventos`. O Bilhetes usa-o desde a #59, com o mesmo relay, para o `BilheteEmitido`. As Notificações ainda não o usam. Nenhum serviço o escreve nos logs, porque tem a password (RNF-11).
- **Broker em baixo (RNF-01):** o Core e o Bilhetes não dependem do `rabbitmq` para arrancar nem para responder: o Core aceita as escritas do staff e o Bilhetes vende bilhetes. Os eventos ficam na tabela `outbox` de cada serviço e saem quando o broker volta. Nos logs aparece `relay do outbox sem conseguir publicar`, com a classe do erro e a espera até à tentativa seguinte. Para ver o que falta publicar (no Bilhetes, trocar `core-db` por `bilhetes-db`): `docker compose exec -T core-db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT count(*) FROM outbox WHERE publicado_em IS NULL"'`.
- O exchange, as filas e as dead-letter queues seguem a [convenção de eventos](../../docs/convencao-eventos.md) e são declarados pelos serviços (a declaração é idempotente), não pelo deploy.

### Volume criado com outra password

O RabbitMQ só usa `RABBITMQ_DEFAULT_PASS` quando o volume está vazio. Se o volume já existia com outra password (ou se o segredo mudou), o `deploy.sh` falha com "O RabbitMQ não aceita o utilizador metro…". Há duas saídas, ambas numa shell da metro-dev, na pasta `deploy/dev` do checkout do runner:

**a) Trocar a password do utilizador `metro`** (os dados do broker ficam), com o mesmo valor que está no segredo `RABBITMQ_PASSWORD`:

```bash
read -rsp "Password do RabbitMQ (a do segredo): " P; echo
printf '%s\n' "$P" | docker compose exec -T rabbitmq sh -c 'read -r P; rabbitmqctl change_password metro "$P"'
unset P
```

A password não fica no histórico nem nos logs. O `rabbitmqctl` só a aceita como argumento, por isso aparece por instantes nos argumentos do processo, dentro da VM.

**b) Apagar só o volume do RabbitMQ** (perdem-se as filas e as mensagens do dev). No próximo deploy, o broker volta a ser criado com o segredo:

```bash
docker compose stop rabbitmq
docker compose rm -f rabbitmq
docker volume rm metroisjustabus-dev_rabbitmq-dados
```

**Nunca usar `docker compose down -v`: apagaria também as bases de dados do dev (`core-db`, `bilhetes-db`, `notificacoes-db`).**

### Verificar

```bash
docker compose ps rabbitmq                         # healthy
docker compose exec rabbitmq rabbitmqctl list_users
docker compose exec core printenv RABBITMQ_URL | sed 's/:[^:@]*@/:***@/'
```

## Prometheus e Grafana

Métricas dos três serviços e do RabbitMQ, com um alerta (RNF-12, issue #74).

- **Imagens:** `prom/prometheus:v3.16.0` e `grafana/grafana:13.3.2`, no perfil `observabilidade` do compose. Um `docker compose up -d` sem o perfil não os arranca. No portátil: `docker compose --profile observabilidade up -d prometheus grafana`, com `GRAFANA_ADMIN_PASSWORD` no `.env`.
- **Métricas dos serviços:** cada serviço serve o `/metrics` na porta interna `9000` (`METRICAS_PORTA`), fora da porta da API. Na porta da API (`8000`, publicada como `8000`–`8002` na metro-dev) o `/metrics` dá 404, e o nginx da Web App e o de produção só encaminham para a `8000`. A `9000` nunca é publicada: só o Prometheus a lê, pela rede do compose. Métricas: `metro_http_pedidos_total`, `metro_http_erros_total` (etiqueta `classe`: `4xx` ou `5xx`) e o histograma `metro_http_duracao_segundos`, por `servico`, `metodo`, `rota` e `codigo`. A `rota` é o modelo (`/bilhetes/{bilhete_id}`), nunca o caminho real; os pedidos a rotas inexistentes ficam em `sem_rota`.
- **RabbitMQ:** o plugin `rabbitmq_prometheus` está ativo (`rabbitmq/enabled_plugins`, montado só de leitura). O Prometheus lê a `15692` (não publicada): o `/metrics` agregado e o `/metrics/detailed?family=queue_coarse_metrics`, com as mensagens por fila (`rabbitmq_detailed_queue_messages`). O primeiro deploy depois da #74 recria o contentor do RabbitMQ uma vez, por causa da montagem nova (o volume e as filas ficam; os relays voltam a ligar-se sozinhos).
- **Configuração em código:** `prometheus/prometheus.yml`, `prometheus/regras/alertas.yml` e os testes da regra em `prometheus/testes/`. A pipeline corre `promtool check config`, `check rules` e `test rules` antes do deploy. O Grafana carrega a fonte de dados e o painel "MetroIsJustABus" de `grafana/provisioning` e `grafana/paineis` (só de leitura na interface: muda-se o JSON no repositório).
- **Acesso:** as portas `9090` (Prometheus) e `3000` (Grafana) estão publicadas só em `127.0.0.1` da VM. Não respondem pela VPN. O Grafana não tem acesso anónimo nem registo de contas, e recusa arrancar sem password (nunca usa `admin/admin`). Não tem volume: o estado vem todo do provisioning, e a password do segredo aplica-se sempre que o contentor é recriado.

### Túnel SSH

No portátil, com a VPN ligada:

```bash
ssh -L 9090:127.0.0.1:9090 -L 3000:127.0.0.1:3000 metro-dev
```

`metro-dev` é o alias da VM no `~/.ssh/config` do portátil (com o IP, o utilizador e a chave). Enquanto a sessão estiver aberta:

- Prometheus: `http://localhost:9090` (`Status > Targets`: cinco alvos `up`; `Alerts`: a regra `TaxaDeErros5xxAlta`).
- Grafana: `http://localhost:3000`, utilizador `admin` e a password do segredo `GRAFANA_ADMIN_PASSWORD`. Painel em `Dashboards > MetroIsJustABus`.

### Alerta `TaxaDeErros5xxAlta`

Dispara quando **mais de 5% das respostas de um serviço são 5xx durante 5 minutos seguidos**, por serviço:

- Só os 5xx: são falhas do sistema que o passageiro sente. Os 4xx (token em falta, bilhete inexistente…) são erros do cliente.
- Uma razão e não um número absoluto: serve para o pouco tráfego do dev e para a produção.
- **Tráfego mínimo de 1 pedido por minuto**, em média nos 5 minutos (`rate >= 1/60` por segundo). Abaixo disso, 1 erro em 3 pedidos já são 33%, e o alerta dispararia sem significado. Com menos tráfego, o alerta não avalia o serviço.
- `for: 5m`: um pico curto (p. ex. durante um deploy) não dispara.

Os testes em `prometheus/testes/alertas-teste.yml` provam os quatro casos: dispara com 10% de 5xx, não dispara com 1%, nem com um pico de 3 minutos, nem com tráfego quase nulo. Não há Alertmanager: o alerta vê-se no Prometheus (`Alerts`) e no Grafana.

### Verificar

Na metro-dev, na pasta `deploy/dev` do checkout do runner:

```bash
docker compose --profile observabilidade ps prometheus grafana        # healthy
curl -s -o /dev/null -w '%{http_code}\n' http://localhost:8000/metrics   # 404 (não está na porta da API)
docker compose --profile observabilidade exec prometheus wget -qO- http://core:9000/metrics | grep '^metro_http_pedidos_total' | head
```

## Keycloak

O deploy não arranca o Keycloak. Arranca-se à mão, como explica o [README do Keycloak](keycloak/README.md).

O Core, o Bilhetes e as Notificações validam os tokens das rotas protegidas com `KEYCLOAK_ISSUER`, `KEYCLOAK_JWKS_URL` e `KEYCLOAK_CLIENTE`. Os valores por omissão estão no `docker-compose.yml` e são os mesmos nos três; os nomes estão no `.env.example`. O issuer por omissão é o do `localhost`. Na metro-dev, os tokens pedidos pelo IP da VM só são aceites se os serviços arrancarem com o issuer desse IP. Ver ["Como os serviços validam os tokens"](keycloak/README.md#como-os-serviços-validam-os-tokens-rnf-09).
