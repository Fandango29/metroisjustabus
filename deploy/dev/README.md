# Ambiente de desenvolvimento (`deploy/dev`)

O `docker-compose.yml` desta pasta serve para duas coisas:

- **No portátil:** `docker compose up -d --build` com um `.env` copiado do `.env.example`.
- **Na metro-dev** (`10.17.0.206`, só pela VPN): a pipeline (`.github/workflows/servico.yml`, job "Deploy em desenvolvimento") corre o `deploy.sh` no checkout do runner `[self-hosted, dev]`.

O IP da metro-dev já mudou uma vez (era `10.17.0.189`) e pode voltar a mudar até o DEI o fixar.

## O que o `deploy.sh` faz

1. Guarda a imagem que está a correr, para o rollback.
2. Escreve o `.env` a partir dos segredos da pipeline, com `chmod 600`. O `.env` nunca vem do repositório e nunca se edita à mão na VM: o `actions/checkout` apaga-o em cada execução e o `deploy.sh` volta a escrevê-lo.
3. **Garante o RabbitMQ** (issue #43): `docker compose up -d --no-build --wait rabbitmq`. Se o contentor já está a correr com a mesma configuração, o compose não o recria. Depois confirma, pela API de gestão (`/api/whoami`), que o utilizador `metro` entra com o segredo. Se alguma destas verificações falhar, o script sai antes de tocar no serviço.
4. **Garante o Prometheus e o Grafana** (issue #74), só com o segredo `GRAFANA_ADMIN_PASSWORD`: `docker compose --profile observabilidade up -d --no-build --wait prometheus grafana` e depois um `SIGHUP` ao Prometheus, para recarregar a configuração e as regras. Sem o segredo, com um valor inválido, ou se não ficarem saudáveis, só um `::warning::`: o deploy do serviço continua (ver ["Prometheus e Grafana"](#prometheus-e-grafana)).
5. Descarrega a imagem do serviço do GHCR e recria só esse contentor (RNF-15).
6. Smoke test (`/health` e `/version` com o SHA). Se falhar, rollback para a imagem anterior.

O `deploy.ps1` (Windows) não garante o RabbitMQ, o Prometheus nem o Grafana, nem escreve as suas variáveis. Na metro-dev usa-se sempre o `deploy.sh`.

## Segredos do repositório usados pelo deploy

| Segredo | Para quê | Obrigatório |
| --- | --- | --- |
| `POSTGRES_PASSWORD` | Base de dados do Core (`core-db`) | Sempre |
| `BILHETES_DB_PASSWORD` | Base de dados do Bilhetes | No deploy do Bilhetes |
| `NOTIFICACOES_DB_PASSWORD` | Base de dados das Notificações | No deploy das Notificações |
| `RABBITMQ_PASSWORD` | RabbitMQ, utilizador fixo `metro` | Sempre (o broker é partilhado) |
| `GRAFANA_ADMIN_PASSWORD` | Grafana, utilizador fixo `admin` | Não: sem ele, o deploy salta o Prometheus e o Grafana com um aviso |

As passwords só podem ter letras e números, porque vão dentro de URLs (`DATABASE_URL`, `RABBITMQ_URL`) ou do `.env`. Se um segredo faltar ou for inválido, o erro (ou o aviso, no do Grafana) diz o nome do segredo, nunca o valor.

## Alterações ao esquema do Core numa base existente

O Postgres só corre os scripts de `init-db/` ao criar o volume. Num volume que já existe, como o da metro-dev, um script novo aplica-se à mão. Usa-se o psql de dentro do contentor e o script entra pelo stdin. O utilizador e a base vêm das variáveis do próprio contentor: não é preciso password nem abrir o `.env`. Na pasta `deploy/dev`:

```bash
docker compose exec -T core-db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1' < init-db/03-linhas-ativas.sql
```

O `03-linhas-ativas.sql` (#9, A-15) acrescenta a coluna `ativa` às linhas e é idempotente. Sem ele, `GET /paragens/{id}` (RF-03) dá 500. Aplica-se antes do deploy do Core que traz a RF-03.

## Alterações ao esquema do Bilhetes numa base existente

É igual ao Core, mas no contentor `bilhetes-db` e com os scripts de `init-db-bilhetes/`. Na pasta `deploy/dev`:

```bash
docker compose exec -T bilhetes-db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1' < init-db-bilhetes/02-tipos-ilimitados-so-passes.sql
docker compose exec -T bilhetes-db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1' < init-db-bilhetes/03-primeira-validacao.sql
docker compose exec -T bilhetes-db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1' < init-db-bilhetes/04-outbox.sql
```

O `02-tipos-ilimitados-so-passes.sql` (#25, RF-21) acrescenta à tabela `tipos_bilhete` a regra "viagens ilimitadas só nos passes" (mês civil ou pelo menos 1440 minutos) e é idempotente. A API do Bilhetes já aplica a regra; sem o script, só falta a defesa na base, e nada dá erro. Aplica-se antes ou depois do deploy do Bilhetes que traz a RF-21.

O `03-primeira-validacao.sql` (#27, RF-25) acrescenta à tabela `bilhetes` a coluna `primeira_validacao_em` e escreve a validade (`inicio_validade`, `fim_validade`) dos bilhetes com viagens comprados antes da #27, que começa na compra. É idempotente. Aplica-se **antes** do deploy do Bilhetes que traz a #27: sem a coluna, `POST /bilhetes` dá 500.

O `04-outbox.sql` (#59, RF-22, RNF-04) cria a tabela `outbox` do Bilhetes, igual à do Core, onde a compra escreve o evento `BilheteEmitido`. Só cria a tabela e o índice se não existirem, e não toca nas outras tabelas, por isso pode ser aplicado a qualquer momento, também antes do merge da #59. Aplica-se **antes** do deploy do Bilhetes que traz a #59: sem a tabela, a escrita do evento falha, a transação da compra é desfeita e `POST /bilhetes` dá 500.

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
