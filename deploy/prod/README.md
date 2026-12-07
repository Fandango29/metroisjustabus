# Ambiente de produção (metro-prod)

Produção do MetroIsJustABus na VM `metro-prod` (IP privado `10.17.0.204`, runner `[self-hosted, prod]`). Issues #36, #76 e #77; cobre RNF-10, RNF-15, RNF-16, RNF-17, RNF-20 e, para a produção, a #32.

- Os serviços usam as imagens já publicadas no GHCR, pela etiqueta do SHA do commit. Nunca são construídas na VM.
- O nginx é a única porta exposta. Os serviços, as bases de dados, o RabbitMQ e o Keycloak só existem na rede interna do Docker (`metro-interna`).
- Cada serviço tem duas cores (blue-green, RNF-16): a ativa recebe o tráfego, e a outra fica parada com a versão anterior, para o rollback. Ver [`BLUEGREEN.md`](BLUEGREEN.md).
- O esquema do Core, do Bilhetes e das Notificações é aplicado pelo `deploy/dev/migrar.sh` (#76), no arranque e em cada promoção.
- HTTPS na porta 443 com um certificado de uma autoridade própria (mkcert, #106), enquanto o DEI não entrega o IP público, o DNS `metroisjustabus.dei.uc.pt` e um certificado público. **Só os computadores com o `rootCA.pem` da autoridade instalado confiam no site** (ver [Ativar o HTTPS](#ativar-o-https)). A porta 80 só responde ao `/health` e redireciona para HTTPS.

```
                    VM metro-prod (portas 443 e 80 abertas; a 80 só redireciona)
  browser ──:80──▶  nginx ─┬─ /                   ──▶ web-<cor>           (Web App)
                           ├─ /api/core/          ──▶ core-<cor>          ──▶ core-db
                           ├─ /api/bilhetes/      ──▶ bilhetes-<cor>      ──▶ bilhetes-db
                           ├─ /api/notificacoes/  ──▶ notificacoes-<cor>  ──▶ notificacoes-db
                           └─ /auth/              ──▶ keycloak            ──▶ keycloak-db
                                                      rabbitmq (só rede interna)
  <cor> = blue ou green, a de nginx/cores/ativas.conf
```

Depois da ativação, os comandos do compose na pasta fixa usam sempre os dois ficheiros. Numa shell da VM:

```bash
cd ~/metroisjustabus-prod
export COMPOSE_FILE=docker-compose.yml:docker-compose.cores.yml
```

Os comandos `docker compose` deste ficheiro partem deste ponto.

## Rotas

| Caminho público | Destino | Notas |
| --- | --- | --- |
| `/` | `web-<cor>:8080` | Web App (SPA). `/version` é o da Web App |
| `/api/core/…` | `core-<cor>:8000` | O prefixo é tirado: `/api/core/linhas` chega como `/linhas` |
| `/api/bilhetes/…` | `bilhetes-<cor>:8000` | Idem |
| `/api/notificacoes/…` | `notificacoes-<cor>:8000` | Idem |
| `/auth/…` | `keycloak:8080` | Caminho mantido (o Keycloak corre com `KC_HTTP_RELATIVE_PATH=/auth`) |
| `/health` | o próprio nginx | `{"status":"ok","servico":"nginx"}` |

Em todos os pedidos, o nginx passa `X-Forwarded-For`, `-Proto`, `-Host` e `-Port` (a porta externa, 80 ou 443, não a 8080 do contentor). Passa também o `X-Correlation-ID`: o do cliente, ou um gerado pelo nginx. O ID volta na resposta, incluindo nas de erro.

## Ficheiros

| Ficheiro | O que é |
| --- | --- |
| `docker-compose.yml` | As bases, o RabbitMQ, o Keycloak, o nginx, a rede interna e os volumes, e os quatro serviços como modelo das cores (não se arrancam) |
| `docker-compose.cores.yml` | As duas cores de cada serviço (`core-blue`/`core-green`, …). Ver [`BLUEGREEN.md`](BLUEGREEN.md) |
| `.env.example` | Nomes das variáveis, com valores de exemplo. O `.env` real é escrito pelo `arrancar.sh`, e as linhas `<SERVIÇO>_<COR>_IMAGE` são depois mudadas só pelo `bluegreen.sh` |
| `arrancar.sh` | Arranque do ambiente completo: valida, faz as cópias de segurança (só na ativação), copia a configuração, escreve o `.env`, sobe a infraestrutura, aplica as migrações, sobe as cores ativas e verifica tudo pelo nginx |
| `bluegreen.sh` | Troca de versão de um serviço com verificação e rollback automático, rollback manual, e o `ativas.conf` inicial. Regista cada operação em `historico-promocoes.jsonl` |
| `preparar-migracoes.sh` | Extrai o `migrar.sh` e os scripts do esquema do SHA a promover (recusa um SHA anterior à #76) |
| `nginx/destinos-bluegreen.conf` | Destinos (upstreams) com o blue-green: inclui o `cores/ativas.conf`. É o `destinos.conf` da pasta fixa depois da ativação |
| `nginx/rotas.conf` | As rotas, partilhadas pelo HTTP e pelo HTTPS |
| `nginx/proxy-comum.conf` | Cabeçalhos passados aos serviços |
| `nginx/conf.d/metro.conf` | Servidores HTTP (8081: `/health` e redirecionamento; 8080: rotas só por dentro), ID de correlação e logs em JSON |
| `nginx/conf.d/metro_https.conf` | Servidor HTTPS (8443). O `arrancar.sh` só o copia com `URL_PUBLICO` em `https://` |
| `urls-cliente-web.sh` | Põe os URLs do cliente `web` do Keycloak iguais ao `URL_PUBLICO` (chamado pelo `arrancar.sh` em todos os arranques) |
| `../../.github/workflows/arranque-prod.yml` | Workflow que corre o `arrancar.sh` na metro-prod com os segredos `PROD_*` |
| `../../.github/workflows/promover-prod.yml` | Workflow que confirma o SHA e corre o `preparar-migracoes.sh` e o `bluegreen.sh` na metro-prod (sem segredos `PROD_*`) |
| `../../.github/workflows/rollback-prod.yml` | Workflow do rollback manual (`bluegreen.sh --rollback`), sem segredos |
| `../../.github/workflows/autorizar-prod.yml` | Verificação de quem lança, partilhada pelos três workflows (só os três membros do grupo) |

O esquema das bases vem de `deploy/dev/init-db*/` e o realm de `deploy/dev/keycloak/`: há uma só fonte de cada. O `arrancar.sh` copia-os. No realm, troca os redirect URIs e as origens do cliente `web` pelo URL público.

## Onde estão os segredos

- **No GitHub**, como segredos do repositório com o prefixo `PROD_` (Settings → Secrets and variables → Actions → Repository secrets). O plano Free não tem environments em repositórios privados (ver [Riscos aceites](#riscos-aceites)).
- **Na VM**, só em `~/metroisjustabus-prod/.env`, do utilizador do runner, com permissões `600`. O ficheiro é escrito pelo `arrancar.sh` a cada execução do workflow e nunca se edita à mão.
- Nunca no repositório (RNF-10).

| Segredo | Para quê |
| --- | --- |
| `PROD_CORE_DB_PASSWORD` | Base `core-db` (utilizador `core`) |
| `PROD_BILHETES_DB_PASSWORD` | Base `bilhetes-db` (utilizador `bilhetes`) |
| `PROD_NOTIFICACOES_DB_PASSWORD` | Base `notificacoes-db` (utilizador `notificacoes`) |
| `PROD_KEYCLOAK_DB_PASSWORD` | Base `keycloak-db` (utilizador `keycloak`) |
| `PROD_RABBITMQ_PASSWORD` | RabbitMQ (utilizador `metro`) |
| `PROD_KEYCLOAK_ADMIN_PASSWORD` | Administrador inicial do Keycloak (utilizador `admin`) |
| `PROD_GRAFANA_ADMIN_PASSWORD` | Administrador do Grafana (utilizador `admin`), só letras e números; usado só pelo `observabilidade-prod.yml` e escrito em `~/metroisjustabus-observabilidade/.env` (600). Ver [Monitorização](#monitorização) |

Os nomes de utilizador não são segredos: estão fixos no `arrancar.sh`. O acesso ao GHCR usa o `GITHUB_TOKEN` do workflow.

## Primeiro arranque

Ninguém escreve passwords à mão: são geradas e enviadas diretamente para o GitHub, e só o runner da metro-prod as recebe.

1. **Criar os segredos** (uma vez), num terminal com o `gh` autenticado no repositório. Cada password é gerada com 48 caracteres hexadecimais (só letras e números, para não partir o `DATABASE_URL`) e enviada pelo pipe, sem aparecer no ecrã nem no histórico:

   ```bash
   for s in PROD_CORE_DB_PASSWORD PROD_BILHETES_DB_PASSWORD PROD_NOTIFICACOES_DB_PASSWORD \
            PROD_KEYCLOAK_DB_PASSWORD PROD_RABBITMQ_PASSWORD PROD_KEYCLOAK_ADMIN_PASSWORD; do
     openssl rand -hex 24 | gh secret set "$s"
   done
   gh secret list    # confirma os nomes (os valores nunca se podem ler)
   ```

   Se alguém precisar de entrar na consola do Keycloak com o `admin`, gera a password no gestor de passwords da equipa, só com letras e números, e cola-a no pedido de `gh secret set PROD_KEYCLOAK_ADMIN_PASSWORD`, que não a mostra. A seguir corre o arranque. Assim o valor fica só no gestor e no GitHub.

2. **Pré-requisitos da VM** (uma vez): Docker com o plugin `compose` (v2.24 ou mais recente), `jq` e `curl`, e o utilizador do runner no grupo `docker`.

3. **Merge na `main`.** O GitHub só mostra um `workflow_dispatch` depois de o ficheiro do workflow estar no ramo por omissão.

4. **Escolher os SHAs**, só no primeiro arranque: o último run com sucesso de cada pipeline na `main`. São diferentes por serviço, porque cada pipeline só corre quando o seu serviço muda. Num arranque seguinte, usar os SHAs que estão em produção (ver [Que SHAs estão em produção](#que-shas-estão-em-produção)):

   ```bash
   for w in core bilhetes notificacoes web; do
     echo "$w: $(gh run list --workflow ci-cd-$w.yml --branch main --status success -L 1 --json headSha -q '.[0].headSha')"
   done
   ```

5. **Correr o workflow** "Arranque da produção". Só os três membros do grupo o podem lançar; com outra conta, o primeiro job falha antes de qualquer segredo ser usado:

   ```bash
   gh workflow run arranque-prod.yml \
     -f sha_core=<sha> -f sha_bilhetes=<sha> -f sha_notificacoes=<sha> -f sha_web=<sha>
   gh run watch
   ```

   O runner da metro-prod copia a configuração para `~/metroisjustabus-prod`, escreve o `.env` (`600`) e descarrega as imagens. Depois sobe a infraestrutura, aplica as migrações do Core, do Bilhetes e das Notificações (`migrar.sh`) e sobe as cores ativas, sempre à espera dos healthchecks. No fim verifica pelo nginx:
   - que os serviços respondem e estão nos SHAs pedidos;
   - que o Keycloak anuncia `https://10.17.0.204/auth/realms/metroisjustabus`, sem `:8080`;
   - que o `X-Correlation-ID` passa.

   O resumo do job mostra a cor ativa e o SHA de cada serviço e a `esquema_migracoes` das duas bases. Os passos todos, a ativação e as cópias de segurança estão em [`BLUEGREEN.md`](BLUEGREEN.md), "Arranque e ativação".

6. **Testar** de um computador do grupo, na rede do DEI e com a autoridade instalada: `https://10.17.0.204/`, `https://10.17.0.204/api/core/linhas` e `https://10.17.0.204/auth/realms/metroisjustabus/account`.

O mesmo workflow serve para voltar a arrancar o ambiente, por exemplo para aplicar uma alteração à configuração (nginx, compose, realm). Só recria os contentores que mudaram. Para pôr uma versão nova de um serviço, usa-se a [promoção](#promover-um-serviço), que tem verificação e rollback.

> **Atenção: o arranque com SHAs antigos desfaz as promoções, sem aviso.** O arranque escreve a linha da cor ativa de cada serviço com os SHAs que recebe. Se receber o SHA de um serviço anterior ao que foi promovido, volta a pôr essa versão, e a cor ativa é recriada no lugar. Antes de correr o arranque, ver [que SHAs estão em produção](#que-shas-estão-em-produção) e usar esses.

## Promover um serviço

O workflow "Promover para produção" (`promover-prod.yml`) leva **um** serviço para uma versão nova. Usa a mesma imagem que passou na pipeline e no deploy em dev, pela etiqueta do SHA, e nunca a constrói na VM. É a entrega contínua com aprovação manual (RNF-16, RNF-17): a aprovação é o próprio acto de correr o workflow, que só os três membros do grupo podem lançar e que fica registado no GitHub e no resumo do job.

```bash
# SHA do último run com sucesso da pipeline do serviço na main
gh run list --workflow ci-cd-core.yml --branch main --status success -L 1 --json headSha -q '.[0].headSha'

gh workflow run promover-prod.yml -f servico=core -f sha=<sha>
gh run watch
```

O que acontece, por esta ordem (os passos do `bluegreen.sh` em detalhe estão em [`BLUEGREEN.md`](BLUEGREEN.md), "Troca de versão"):

1. **Quem lançou** (`autorizar-prod.yml`, a mesma verificação do arranque). Com outra conta, o workflow falha logo.
2. **O SHA passou na pipeline** (job em `ubuntu-latest`, fora da VM). O SHA tem de ter um run com sucesso de `ci-cd-<serviço>.yml` na `main`, o que inclui os testes, a imagem e o deploy em dev com smoke test. Se não tiver, o workflow falha e a produção não é tocada.
3. **Migrações do SHA promovido** (só no Core e no Bilhetes): o `preparar-migracoes.sh` extrai o `migrar.sh` e os scripts do esquema desse SHA para uma pasta temporária. Um SHA anterior à #76 é recusado aqui, antes de qualquer mudança.
4. **Na metro-prod**, o `bluegreen.sh` confirma a imagem no GHCR e aplica as migrações. Se algo falhar aqui, a produção não muda.
5. **A versão nova sobe na cor inativa**, ao lado da que está a servir: o script muda só a linha `<SERVIÇO>_<COR>_IMAGE` do `.env` (de forma atómica, `600`, sem a mostrar) e sobe só essa cor. As bases, os outros serviços, a cor ativa e a configuração não mudam. A promoção não copia o `docker-compose.yml` nem o `nginx/`: isso é só no arranque.
6. **Verificação pela rede interna**, antes de receber tráfego (health e SHA). Se falhar, o nginx não muda (`falhou_antes_da_troca`).
7. **Troca** (`ativas.conf`, `nginx -t` e reload), **verificação pelo nginx da frente** e **observação** de 30 s. Qualquer falha dá **rollback automático** para a cor anterior, que ainda está a correr. O workflow falha, com `::error::`, e o resultado fica `rollback` (a versão anterior voltou a servir) ou `rollback_falhou`.
8. Com sucesso, a cor anterior é parada. O contentor fica, para o [rollback manual](#rollback-manual).

Para demonstrar o rollback automático, corre-se com `-f simular_falha=true`: depois da troca, a verificação da versão nova pede um caminho de health que não existe.

Promover o SHA que já está ativo não muda nada: só repete a verificação pelo nginx.

### Rollback manual

Volta à outra cor, com a versão que ela tem (a de antes da última troca com sucesso). Sem SHA e sem migrações (o rollback não desfaz o esquema):

```bash
gh workflow run rollback-prod.yml -f servico=core
gh run watch
```

### Histórico das promoções (métricas DORA)

Cada troca e cada rollback que chegam a mudar alguma coisa acrescentam uma linha JSON a `~/metroisjustabus-prod/historico-promocoes.jsonl`. A mesma linha vai, numa tabela, para o resumo do job:

```json
{"data":"2026-12-03T11:04:51Z","quem":"Fandango29","servico":"core","sha_anterior":"7464c97…","sha_novo":"213bc02…","resultado":"sucesso","duracao_s":52,"acao":"troca","cor_anterior":"blue","cor_nova":"green"}
```

- `data` é o início da operação, em UTC, e `duracao_s` é a duração total.
- `acao` é `troca` (promoção) ou `rollback_manual`. As linhas de antes do blue-green não têm `acao` nem cores: são todas promoções.
- `resultado` é `sucesso`, `rollback`, `falhou_antes_da_troca`, `rollback_falhou` ou `erro`. O `erro` aparece quando o script é interrompido a meio depois de ter mudado alguma coisa, por exemplo com o job cancelado; nesse caso confirma-se o `nginx/cores/ativas.conf`, as linhas `<SERVIÇO>_*_IMAGE` e os contentores das duas cores. Um `SIGKILL` não pode ser apanhado e não deixa linha.
- As falhas antes de mudar alguma coisa (autorização, SHA, imagem, migrações) não entram no histórico. Ficam só no resumo do job.

Para o relatório, na VM:

```bash
cd ~/metroisjustabus-prod
# Frequência de deploy: promoções com sucesso por dia (sem os rollbacks manuais)
jq -s 'map(select(.resultado == "sucesso" and (.acao // "troca") == "troca")) | group_by(.data[0:10]) | map({dia: .[0].data[0:10], promocoes: length})' historico-promocoes.jsonl
# Taxa de falha das alterações (só as promoções)
jq -s 'map(select((.acao // "troca") == "troca")) | {total: length, falhadas: (map(select(.resultado != "sucesso")) | length)}' historico-promocoes.jsonl
# Tempo de recuperação: duração das promoções que acabaram em rollback
jq -c 'select(.resultado == "rollback") | {data, servico, duracao_s}' historico-promocoes.jsonl
```

O lead time de uma alteração é a diferença entre a `data` da promoção e a data do commit, que se obtém no repositório com `git show -s --format=%cI <sha_novo>`.

### Que SHAs estão em produção

Antes de correr o arranque, para não desfazer promoções:

```bash
cd ~/metroisjustabus-prod
export COMPOSE_FILE=docker-compose.yml:docker-compose.cores.yml
docker compose ps --format "{{.Service}} {{.Image}}"     # o que está a correr agora (as cores ativas)
cat nginx/cores/ativas.conf                             # a cor ativa de cada serviço
```

O `docker compose ps` é a fonte certa: mostra as cores que estão a correr (a ativa de cada serviço; a outra está parada), com o SHA na etiqueta da imagem, incluindo o que veio do último arranque. Corre-se o arranque com esses SHAs, mudando apenas o que se quer mesmo mudar.

## Alterações ao esquema numa base existente

### Migrações automáticas (#76)

O esquema do Core, do Bilhetes e das Notificações é aplicado pelo `deploy/dev/migrar.sh` (ver `deploy/dev/README.md`, "Migrações do esquema"), como em dev:

- **Arranque:** o `arrancar.sh` corre `migrar.sh --servico core --pasta <pasta fixa>/init-db -- <argumentos do compose da pasta fixa>` (e o mesmo para o Bilhetes, com `init-db-bilhetes`, e para as Notificações, com `init-db-notificacoes`) depois de as bases ficarem saudáveis e antes de subir as cores.
- **Promoção:** o `bluegreen.sh` corre-o antes de subir a cor nova, com o `migrar.sh` e os scripts **do SHA promovido** (o `preparar-migracoes.sh` extrai-os com `git archive` para uma pasta temporária), porque a promoção não copia configuração. Se a migração falhar, a promoção para e a versão anterior continua a servir.
- **Sem `initdb.d`:** as montagens `init-db` e `init-db-bilhetes` saíram do compose de produção, como em dev. As Notificações mantêm a sua.
- **Primeira execução (a ativação, 02/12):** as bases de produção não tinham tabela de controlo. A linha de base regista o que já existe sem o correr e aplica o resto, cada script na sua transação:
  - **Core:** `01` e `02` como `linha de base`. O `03-linhas-ativas` foi **aplicado**: nunca tinha sido aplicado em produção (é posterior ao Core que lá estava), e a deteção deu pela falta dele;
  - **Bilhetes:** só tinha o `01` (do `initdb.d`), que fica como `linha de base`. O `02` a `04` foram aplicados de verdade (o `UPDATE` do `03` faz então o acerto para que foi escrito).

  O resumo do job do arranque mostra a `esquema_migracoes` das duas bases.

As regras para os scripts novos são as de dev (nunca editar um script aplicado; Core `04`+, Bilhetes `05`+) e mais uma, do blue-green: cada script tem de servir também a versão anterior do serviço (expand/contract), porque as duas cores partilham a base (ver [`BLUEGREEN.md`](BLUEGREEN.md), "Migrações com duas cores").

### Recurso manual

Só para corrigir uma base à mão, por exemplo quando o `migrar.sh` recusa um estado parcial. Nunca para aplicar os scripts do esquema: esses são do `migrar.sh`, e um script aplicado à mão fica sem registo na `esquema_migracoes`. O comando usa o psql de dentro do contentor (no `core-db`, `POSTGRES_USER` e `POSTGRES_DB` são o `CORE_DB_USER` e o `CORE_DB_NAME`): não pede password nem obriga a abrir o `.env`. Numa shell da VM:

```bash
cd ~/metroisjustabus-prod
docker compose exec -T core-db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1' < correcao.sql
docker compose exec -T core-db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT * FROM esquema_migracoes ORDER BY nome"'
```

O que segue é o procedimento de antes da ativação, que fica como registo dos scripts que a produção recebeu à mão.

O Postgres só corria os scripts de `init-db/` ao criar o volume, e a promoção não copiava configuração. Um script novo do esquema aplicava-se à mão, **antes** de promover o serviço que precisava dele. Numa shell da VM:

```bash
cd ~/metroisjustabus-prod
docker compose exec -T core-db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1' < init-db/03-linhas-ativas.sql
```

O ficheiro só chega a `~/metroisjustabus-prod/init-db/` num arranque. Antes disso, usa-se a cópia do repositório (`deploy/dev/init-db/03-linhas-ativas.sql`, por exemplo do checkout do runner).

Os scripts do Bilhetes aplicam-se da mesma forma, no `bilhetes-db` e a partir de `init-db-bilhetes/` (no arranque, vêm de `deploy/dev/init-db-bilhetes/`):

```bash
cd ~/metroisjustabus-prod
docker compose exec -T bilhetes-db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1' < init-db-bilhetes/02-tipos-ilimitados-so-passes.sql
docker compose exec -T bilhetes-db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1' < init-db-bilhetes/03-primeira-validacao.sql
docker compose exec -T bilhetes-db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1' < init-db-bilhetes/04-outbox.sql
```

| Script | Issue | Sem ele |
| --- | --- | --- |
| `03-linhas-ativas.sql` | #9 (RF-03, A-15) | `GET /api/core/paragens/{id}` dá 500 |
| `init-db-bilhetes/02-tipos-ilimitados-so-passes.sql` | #25 (RF-21, A-01) | Nada falha: a API recusa os tipos ilimitados que não são passes, mas a base deixa de ter a mesma regra como defesa |
| `init-db-bilhetes/03-primeira-validacao.sql` | #27 (RF-25, A-01) | `POST /api/bilhetes/bilhetes` dá 500 (falta a coluna `primeira_validacao_em`): aplicar antes de promover o Bilhetes |
| `init-db-bilhetes/04-outbox.sql` | #59 (RF-22, RNF-04) | `POST /api/bilhetes/bilhetes` dá 500 (falta a tabela `outbox`, e a compra é desfeita): aplicar antes de promover o Bilhetes. Só cria a tabela e o índice novos, por isso pode ser aplicado antes, com o Bilhetes atual a correr |

## Variáveis novas de um serviço

A promoção só troca a imagem: o `docker-compose.yml` da pasta fixa só muda num arranque. As cores herdam o ambiente do serviço base (`extends`), por isso uma variável nova no `docker-compose.yml` chega às duas cores. Nos comandos abaixo, de antes do blue-green, `core` e `bilhetes` passam a ser a cor ativa (`core-blue`, …). Quando um serviço passa a precisar de variáveis novas, primeiro corre-se o arranque com os SHAs em produção (traz o compose novo) e só depois se promove a versão nova.

| Variáveis | Issue | Sem o compose novo |
| --- | --- | --- |
| `KEYCLOAK_ISSUER`, `KEYCLOAK_JWKS_URL`, `KEYCLOAK_CLIENTE` no `core` | #14 (RF-10, RF-11, RNF-09) | As rotas do staff (`/api/core/perturbacoes…`) dão 503. As consultas e o smoke test continuam bem, por isso a promoção não falha. |
| `KEYCLOAK_ISSUER`, `KEYCLOAK_JWKS_URL`, `KEYCLOAK_CLIENTE` no `bilhetes` e nas `notificacoes` | #24 (RF-51, RNF-09) | Hoje nada, porque estes serviços ainda não têm rotas protegidas. As que vierem (#25 a #28) dão 503 até haver um arranque com o compose novo. As rotas públicas e o smoke test não dependem delas. |
| `RABBITMQ_URL` no `core` | #16 (RF-13, RNF-04) | O Core responde e aceita as escritas, mas o relay não arranca (aviso `sem RABBITMQ_URL` nos logs). Os eventos `PerturbacaoAlterada` ficam na tabela `outbox` e só saem depois de um arranque com o compose novo. O smoke test passa, por isso a promoção não falha e a falta não se nota. |
| `RABBITMQ_URL` no `bilhetes` | #59 (RF-22, RNF-04) | O Bilhetes vende bilhetes, mas o relay não arranca (aviso `sem RABBITMQ_URL` nos logs). Os eventos `BilheteEmitido` ficam na tabela `outbox` do `bilhetes-db` e só saem depois de um arranque com o compose novo. O smoke test passa, por isso a promoção não falha e a falta não se nota. |

**Antes de promover o primeiro Bilhetes da #59**, correr o arranque com os SHAs que estão em produção (ver [Que SHAs estão em produção](#que-shas-estão-em-produção)), pela mesma razão do Core abaixo: é esse arranque que leva o `RABBITMQ_URL` do `bilhetes` ao compose da pasta fixa. Não há segredo novo. Aplicar também o `init-db-bilhetes/04-outbox.sql` antes de promover (ver acima). Para confirmar que a variável chegou, sem mostrar a password: `docker compose exec bilhetes printenv RABBITMQ_URL | sed 's/:[^:@]*@/:***@/'`.

**Antes de promover o primeiro Core da #16**, correr o arranque com os SHAs que estão em produção (ver [Que SHAs estão em produção](#que-shas-estão-em-produção)). É esse arranque que leva o `RABBITMQ_URL` ao compose da pasta fixa. O valor monta-se a partir do `RABBITMQ_DEFAULT_USER`/`RABBITMQ_DEFAULT_PASS` que o `.env` já tem; não há segredo novo. Para confirmar que chegou, sem mostrar a password: `docker compose exec core printenv RABBITMQ_URL | sed 's/:[^:@]*@/:***@/'`.

O issuer do Core, do Bilhetes e das Notificações é `${URL_PUBLICO}/auth/realms/metroisjustabus` (âncora `x-keycloak` no `docker-compose.yml`), o mesmo que o `arrancar.sh` verifica no fim. Ao mudar o `URL_PUBLICO` (HTTPS), o arranque atualiza o Keycloak e os três serviços juntos.

## Se a VM reiniciar

Não é preciso fazer nada: todos os contentores têm `restart: unless-stopped` e voltam com o Docker. As cores inativas foram paradas com `docker compose stop` e ficam paradas. Os dados estão nos volumes `metroisjustabus-prod_*-dados`.

Para confirmar, numa shell da VM, com o utilizador do runner:

```bash
cd ~/metroisjustabus-prod
export COMPOSE_FILE=docker-compose.yml:docker-compose.cores.yml
docker compose ps                        # todos "healthy" (só as cores ativas)
curl -s http://127.0.0.1:8080/health     # nginx (rotas em HTTP, só na VM)
curl -s http://127.0.0.1:8080/api/core/health
curl --cacert rootCA.pem https://10.17.0.204/health   # HTTPS, com o rootCA.pem da autoridade
```

Se algum serviço não voltar, ver os logs (`docker compose logs --tail 100 <serviço>`) e correr de novo o arranque com os SHAs que estão em produção (ver [Que SHAs estão em produção](#que-shas-estão-em-produção)). Nunca usar `docker compose down -v`: apaga os volumes, e com eles as bases de dados e as contas dos passageiros.

## Um serviço em baixo (RNF-01)

O nginx não depende de nenhum serviço para arrancar. Resolve os nomes dos contentores em execução pelo DNS interno do Docker (`resolve` nos upstreams de `cores/ativas.conf`, incluído pelo `destinos.conf`, com `valid=5s`). Por isso:

- um serviço parado só dá erro nas suas rotas; as outras continuam a responder;
- nos primeiros ~5 segundos o erro é `504`, porque o nginx ainda tem o IP antigo. Depois disso é `502`;
- o nginx arranca mesmo com serviços parados;
- quando o serviço volta, o nginx encontra-o em ~5 segundos, mesmo com outro IP, sem ser reiniciado.

O Core também não depende do `rabbitmq` (#16). Com o broker em baixo, continua a responder e a aceitar as escritas do staff. Os eventos ficam na tabela `outbox` e o relay tenta de novo com uma espera crescente (1, 2, 4… até 60 s). Quando o broker volta, saem por ordem de escrita, lote a lote. Com duas instâncias do Core (blue-green), a ordem entre perturbações não é garantida, e os consumidores usam o `ocorrido_em` (ver `docs/convencao-eventos.md`). Enquanto isso, os logs do Core mostram `relay do outbox sem conseguir publicar`, só com a classe do erro, sem URL nem password.

## Logs e diagnóstico

Os serviços Python e o nginx escrevem uma linha JSON por pedido no stdout, todas com o `correlation_id`. Para seguir um pedido pelo sistema:

```bash
cd ~/metroisjustabus-prod
docker compose logs --no-log-prefix nginx core-blue core-green bilhetes-blue bilhetes-green \
  notificacoes-blue notificacoes-green | grep '"<correlation_id>"'
```

O nginx escreve uma só linha por pedido, com `metodo`, `caminho` (sem query string), `estado`, `duracao_ms` e `destino` (IP do contentor, ou o nome do upstream quando não havia destino). Não regista cabeçalhos nem corpos (RNF-10, RNF-11). O `access_log` está dentro de cada `server` e não no `http`: no `http` somava-se ao `access_log ... main` do `nginx.conf` da imagem, e cada pedido saía duas vezes, uma delas com a query string.

**Exceção conhecida à RNF-12: o log de erros do nginx.** Quando um pedido falha no nginx (por exemplo, `no live upstreams` com um serviço em baixo), o nginx escreve uma linha no stderr com o pedido completo, incluindo a query string: `request: "GET /api/core/linhas?… HTTP/1.1", upstream: "http://core/linhas?…"`. O formato do `error_log` não é configurável, e o nível não se baixa porque estas linhas são precisamente as que servem para o diagnóstico. Por isso, as APIs nunca põem dados sensíveis na query string (tokens, passwords, emails, dados pessoais). Esses dados vão no corpo ou nos cabeçalhos, que o nginx não regista.

Uma alteração à configuração do nginx chega à produção correndo de novo o arranque, com os SHAs que estão em produção. O arranque copia os ficheiros e faz `nginx -s reload`.

RabbitMQ: a interface de gestão não está exposta. Usar `docker compose exec rabbitmq rabbitmqctl list_queues` (ou `list_users`, `status`).

## Aplicar uma alteração ao realm

O Keycloak de produção guarda tudo na `keycloak-db`, que tem volume. O `--import-realm` só importa quando o realm não existe, ou seja, no primeiro arranque. Depois disso, mudar `deploy/dev/keycloak/realm-metroisjustabus.json` não muda nada em produção, nem recriando o contentor. Os passos são:

1. Alterar o JSON no repositório, por PR para a `main`, e correr de novo o workflow com os SHAs atuais. Isto regenera `~/metroisjustabus-prod/keycloak/realm-metroisjustabus.json` com os URLs de produção e não recria nenhum contentor.

2. Aplicar a alteração na VM, em `~/metroisjustabus-prod`, com o `kcadm.sh` dentro do contentor. A função seguinte usa as credenciais de admin que o contentor já tem no ambiente, sem ninguém as escrever:

   ```bash
   cd ~/metroisjustabus-prod
   kc() { docker compose exec -T keycloak bash -c \
     'K=/opt/keycloak/bin/kcadm.sh; C="--config /tmp/kc.cfg"
      $K config credentials $C --server http://localhost:8080/auth --realm master \
        --user "$KC_BOOTSTRAP_ADMIN_USERNAME" --password "$KC_BOOTSTRAP_ADMIN_PASSWORD" >/dev/null &&
      $K "$@" $C; r=$?; rm -f /tmp/kc.cfg; exit $r' kc "$@"; }
   ```

   | O que mudou no JSON | Como se aplica |
   | --- | --- |
   | Cliente `web` (redirect URIs, origens, atributos) | Atualizar o cliente no lugar (comandos abaixo da tabela) |
   | Papéis, clientes ou grupos **novos** | `kc create partialImport -r metroisjustabus -s ifResourceExists=SKIP -o -f /opt/keycloak/data/import/realm-metroisjustabus.json` (só acrescenta; o que já existe fica igual) |
   | Atributos do realm (registo, `sslRequired`, …) | `kc update realms/metroisjustabus -s registrationAllowed=true` (um `-s` por campo) |
   | Um papel que já existe (descrição, papéis compostos) | `kc update roles/<papel> -r metroisjustabus -s description=…` e `kc add-roles` / `kc remove-roles` com `--rname <papel>` |

   Cliente `web`. O ID obtém-se primeiro, à parte: dentro do pipe, o `docker compose exec` do `$(…)` leria o JSON que o `jq` envia.

   ```bash
   ID_WEB=$(kc get clients -r metroisjustabus -q clientId=web --fields id --format csv --noquotes </dev/null | tr -d '\r')
   jq '.clients[] | select(.clientId == "web")' keycloak/realm-metroisjustabus.json \
     | kc update "clients/${ID_WEB}" -r metroisjustabus -f -
   kc get "clients/${ID_WEB}" -r metroisjustabus --fields redirectUris,webOrigins </dev/null
   ```

3. Confirmar com `kc get …`, como em `deploy/dev/keycloak/README.md`.

**Cliente `validador` (#86).** Depois do `partialImport` da tabela (papel `validador`, cliente `validador` e a sua conta de serviço), dar o papel à conta de serviço e confirmá-lo. O `add-roles` é idempotente e cobre o caso de o Keycloak ter criado a conta antes de o import a encontrar:

```bash
kc add-roles -r metroisjustabus --uusername service-account-validador --rolename validador </dev/null
kc get-roles -r metroisjustabus --uusername service-account-validador --effective --fields name </dev/null
```

Nenhum destes comandos mostra o segredo do cliente. Nunca correr `kc get clients` sem `--fields`, porque a representação do cliente traz o segredo. Só quando for preciso (o simulador, RF-36) se lê com `kc get clients/<id>/client-secret`, e o valor vai diretamente para um segredo do GitHub, nunca para o repositório nem para um log.

**Nunca usar `partialImport` com `ifResourceExists=OVERWRITE`.** Foi testado contra o Keycloak 26.4.7: o `OVERWRITE` apaga e recria os papéis do realm, com IDs novos, e os utilizadores perdem todos os papéis, incluindo o `default-roles-metroisjustabus` (o papel `passageiro`). Em produção isso tirava o acesso a todos os passageiros.

## Ativar o HTTPS

Plano B da #106: um certificado emitido por uma autoridade própria (mkcert, no portátil do Diogo) para o IP da metro-prod e para o nome DNS pedido ao DEI, até haver um certificado público.

Portas do nginx (no contentor → na VM): `8443` (TLS, as rotas) → `443`; `8081` (`/health` e `301` para HTTPS) → `80`; `8080` (as rotas em HTTP) → só `127.0.0.1:8080`, para a rede interna (`CORE_URL` das Notificações), o healthcheck e as verificações do `arrancar.sh` e do `bluegreen.sh`.

### No portátil do Diogo (uma vez)

```bash
mkcert -install                                   # cria a autoridade local (rootCA.pem + rootCA-key.pem)
mkcert -cert-file metro-prod.crt -key-file metro-prod.key 10.17.0.204 metroisjustabus.dei.uc.pt
mkcert -CAROOT                                    # mostra a pasta da autoridade
```

O `rootCA.pem` (público) está na pasta que o `mkcert -CAROOT` mostra. O `rootCA-key.pem`, na mesma pasta, **nunca sai do portátil**: quem o tiver pode emitir certificados em que os computadores do grupo confiam, para qualquer site.

### Copiar para a VM com os nomes que o `arrancar.sh` espera

```bash
ssh <utilizador do runner>@10.17.0.204 'install -d -m 700 ~/metroisjustabus-prod/certs'
scp metro-prod.crt <utilizador do runner>@10.17.0.204:~/metroisjustabus-prod/certs/fullchain.pem
scp metro-prod.key <utilizador do runner>@10.17.0.204:~/metroisjustabus-prod/certs/privkey.pem
ssh <utilizador do runner>@10.17.0.204 'chmod 600 ~/metroisjustabus-prod/certs/privkey.pem && chmod 644 ~/metroisjustabus-prod/certs/fullchain.pem'
```

Com o utilizador do runner: é o dono da chave e, por isso, o UID com que o nginx corre. O `arrancar.sh` lê-o (`stat -c %u`) e escreve `NGINX_USER=<uid>:0` no `.env`; a imagem `nginx-unprivileged` serve para qualquer UID com o grupo 0. Assim a chave fica `600` do utilizador do runner, sem `chown` nem leitura por mais ninguém. Depois, apaga-se o `metro-prod.key` do portátil ou guarda-se só lá (nunca no repositório nem na nuvem). O certificado do mkcert só tem o certificado final; chega como `fullchain.pem`, porque a autoridade o assina diretamente.

Com `url_publico` em `https://`, o `arrancar.sh` recusa, antes de mexer em nada, se faltar o `fullchain.pem` ou o `privkey.pem`, se a chave não for `600`, se for do root ou se a pasta `certs` estiver dentro do checkout (as mensagens só têm o caminho). Com `http://` não exige certificados, não carrega o `metro_https.conf` e usa o utilizador `101:0` (só para os testes: a porta 80 da VM continua a redirecionar para um HTTPS que não existe).

### Ativar

Depois do merge, correr o "Arranque da produção" com os SHAs em produção (ver [Que SHAs estão em produção](#que-shas-estão-em-produção)) e `url_publico=https://10.17.0.204` (a omissão). O nginx é recriado uma vez (portas, utilizador e volume dos certificados novos): durante alguns segundos (2 a 4 s na prova da ativação) o site não responde em nenhuma rota. As promoções e os rollbacks seguintes não o recriam (só `nginx -s reload`), nem os arranques seguintes com a mesma configuração. O Keycloak também é recriado (muda o `KC_HOSTNAME`) e os três serviços Python (muda o `KEYCLOAK_ISSUER`). O `urls-cliente-web.sh` atualiza no lugar os URLs do cliente `web` (nunca `partialImport`). Confirmar que o `issuer` em `https://10.17.0.204/auth/realms/metroisjustabus/.well-known/openid-configuration` começa por `https://` e não tem porta.

### Instalar e remover a autoridade nos computadores do grupo

Só o `rootCA.pem`. O Diogo envia-o por um canal do grupo; confirmar a impressão digital por outro canal: `openssl x509 -in rootCA.pem -noout -fingerprint -sha256`.

- Windows (só o utilizador atual): `certutil -user -addstore Root rootCA.pem`. Remover: `certutil -user -delstore Root "<CN da autoridade>"` (o CN vê-se com `openssl x509 -in rootCA.pem -noout -subject` e começa por `mkcert`).
- macOS: `sudo security add-trusted-cert -d -r trustRoot -k /Library/Keychains/System.keychain rootCA.pem`. Remover: `sudo security delete-certificate -c "<CN>" /Library/Keychains/System.keychain`.
- Linux (Debian/Ubuntu): copiar para `/usr/local/share/ca-certificates/metro-rootCA.crt` e `sudo update-ca-certificates`. Remover o ficheiro e `sudo update-ca-certificates --fresh`.
- O Firefox usa o seu próprio armazém: Definições → Certificados → Autoridades → Importar (e Eliminar, para remover).
- No portátil do Diogo, `mkcert -uninstall` remove a autoridade do sistema (a pasta do `-CAROOT` fica; só se apaga quando o plano B acabar).

### Renovar (IP novo ou certificado a expirar)

O certificado do mkcert dura cerca de 2 anos e 3 meses; a autoridade, 10 anos. Se o IP da metro-prod mudar: gerar outro certificado com o IP novo (o mesmo comando e a mesma autoridade, por isso ninguém reinstala nada), copiá-lo com os `scp` acima e correr o arranque com `url_publico=https://<IP novo>` (o `urls-cliente-web.sh` atualiza o cliente `web`). Atualizar a omissão do workflow e do `arrancar.sh` num PR.

### Limitação

Só os computadores com o `rootCA.pem` instalado confiam no site. Nos outros, o browser mostra um aviso e o login não deve ser feito (não se ensina a aceitar o aviso). Sem HSTS enquanto o certificado for o do mkcert: um HSTS de um ano prendia os browsers do grupo a este certificado quando o DEI entregasse o nome. Quando o DEI entregar o nome e um certificado público: trocar os ficheiros em `certs/`, correr o arranque com `url_publico=https://metroisjustabus.dei.uc.pt`, repor o `Strict-Transport-Security` no `metro_https.conf` e remover a autoridade dos computadores.

## Monitorização

Prometheus e Grafana (RNF-12, #139), os mesmos do dev (`deploy/dev/README.md`, "Prometheus e Grafana"), num projeto compose próprio (`metro-observabilidade`) que não toca nos serviços em execução: nem no `docker-compose.yml`, nem no `docker-compose.cores.yml`, nem no `arrancar.sh` ou no `bluegreen.sh`.

- **Ficheiros:** `docker-compose.observabilidade.yml` e `prometheus/prometheus.yml` (de produção); as regras (`deploy/dev/prometheus/regras`), o provisioning e o painel do Grafana (`deploy/dev/grafana`) são os do dev, sem cópia no repositório. O `observabilidade.sh ligar` copia-os para a pasta fixa `~/metroisjustabus-observabilidade/` e escreve lá o `.env` (600) só com a password do Grafana.
- **Alvos:** o Prometheus entra na rede `metroisjustabus-prod_metro-interna` e descobre as cores pelo DNS do Docker (`core-blue`, `core-green`, …, porta interna 9000). Só resolvem as cores a correr: a ativa, e as duas durante uma troca. A cor parada não aparece, por isso uma troca não deixa alvos DOWN nem pede reconfiguração. Cada série tem `instance` = nome da cor e `cor` = `blue`/`green`; a regra `TaxaDeErros5xxAlta` e o painel agregam por `servico`.
- **RabbitMQ:** lido na `rabbitmq:15692`, só informativo. Se o plugin `rabbitmq_prometheus` não estiver ativo na imagem de produção, o `verificar` só o diz: não se ativa nesta tarefa.
- **Portas:** 9090 e 3000 só em `127.0.0.1` da VM. O Grafana fica só na rede própria (lê o Prometheus, nunca os serviços), sem acesso anónimo e sem registo, e recusa arrancar sem password. O histórico do Prometheus fica 15 dias no volume `prometheus-dados`.

Ligar, atualizar a configuração ou desligar: workflow `observabilidade-prod.yml` (Actions → Monitorização da produção → Run workflow), só por um dos três membros do grupo, no grupo de concurrency `producao`. O `ligar` precisa do segredo `PROD_GRAFANA_ADMIN_PASSWORD` e da rede da produção (arrancada antes); arranca, recarrega o Prometheus com SIGHUP se a configuração mudou e corre o `verificar` (a cor ativa de cada serviço, lida do `nginx/cores/ativas.conf`, a 1 no Prometheus, até 90 s; o Grafana saudável). Os alvos e as cores ficam no resumo do job. O `desligar` faz `compose down` sem `-v`: o histórico fica.

Ver os painéis, a partir de um computador do grupo na VPN:

```bash
ssh -L 9090:127.0.0.1:9090 -L 3000:127.0.0.1:3000 <utilizador>@<vm-prod>
# depois: http://localhost:3000 (Grafana, admin) e http://localhost:9090 (Prometheus)
```

Prova fora de produção (na metro-dev, sem portas e com label própria): `bash deploy/prod/testes-observabilidade/testar.sh`.

## Blue-green (RNF-16)

As rotas (`rotas.conf`) apontam para nomes de upstream (`core`, `bilhetes`, …). Os destinos reais estão no `destinos.conf` da pasta fixa, que inclui o `cores/ativas.conf`, gerado só pelo `bluegreen.sh`. Trocar de versão é subir a cor inativa, verificá-la, gerar o `ativas.conf` novo, correr `nginx -t` e fazer reload. As pastas `nginx/` estão montadas inteiras, por isso o nginx vê o ficheiro novo sem ser recriado. O desenho, os passos, o rollback, a ativação, as cópias de segurança, a reversão e as provas estão em [`BLUEGREEN.md`](BLUEGREEN.md).

## Passwords: o que acontece quando mudam

- O Postgres só usa `POSTGRES_PASSWORD` quando cria o volume. O Keycloak só cria o `admin` quando a base está vazia. Mudar um destes segredos no GitHub depois do primeiro arranque **não** muda a password na base. O workflow seguinte escreve o valor novo no `.env` e o serviço deixa de conseguir entrar.
- Por isso, a rotação de uma password é um procedimento à parte, ainda não automatizado: muda-se a password dentro da base (`ALTER USER`, ou na consola do Keycloak) para o mesmo valor do segredo novo, e só depois se corre o workflow.
- O `admin` do Keycloak criado no arranque é temporário (o Keycloak 26 mostra um aviso na consola). Criar um administrador definitivo, com 2FA, é um passo posterior.

## Riscos aceites

- **Segredos `PROD_*` acessíveis a qualquer workflow de qualquer ramo.** No plano Free não há environments em repositórios privados, por isso os segredos de produção são segredos do repositório. Um workflow de qualquer ramo, incluindo um ramo novo com um workflow novo, pode lê-los e enviá-los para fora. A verificação de quem lança (`autorizar-prod.yml`) protege apenas o `arranque-prod.yml`, o `promover-prod.yml` e o `rollback-prod.yml`, não os outros workflows. Mitigações:
  - só os três membros do grupo têm acesso de escrita ao repositório;
  - os PRs que mexem em `.github/workflows/` são revistos por outro membro antes do merge;
  - os valores são aleatórios, só servem para esta VM, e as bases e o RabbitMQ não estão expostos fora da rede interna.

  Quando houver environments (repositório público ou plano pago), os segredos passam para um environment `production` com revisores obrigatórios.
- **Passwords visíveis a quem tem acesso ao Docker na VM.** As passwords chegam aos contentores como variáveis de ambiente, por isso aparecem em `docker inspect`. Qualquer utilizador do grupo `docker` da metro-prod as pode ver, tal como o `.env`.
- **Consola de administração do Keycloak** (`/auth/admin`) acessível pelo nginx a partir da rede do DEI. Com o IP público passa a estar acessível da Internet, por isso deve ser restringida antes disso (p. ex. `allow`/`deny` no nginx).
- **HTTPS com autoridade própria (mkcert)**, só nos computadores do grupo com o `rootCA.pem` instalado, até haver certificado do DEI. O acesso continua só pela rede privada do DEI. Quem tiver a chave da autoridade (`rootCA-key.pem`, só no portátil do Diogo) pode emitir certificados em que esses computadores confiam.
