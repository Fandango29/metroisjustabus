# Ambiente de produção (metro-prod)

Produção do MetroIsJustABus na VM `metro-prod` (IP privado `10.17.0.186`, runner `[self-hosted, prod]`). Issue #36; cobre RNF-10, RNF-15, RNF-16 (preparação), RNF-17, RNF-20 e, para a produção, a #32.

- Os serviços usam as imagens já publicadas no GHCR, pela etiqueta do SHA do commit. Nunca são construídas na VM.
- O nginx é a única porta exposta. Os serviços, as bases de dados, o RabbitMQ e o Keycloak só existem na rede interna do Docker (`metro-interna`).
- Por agora só há HTTP na porta 80. O IP público e o DNS `metroisjustabus.dei.uc.pt` foram pedidos ao DEI; o HTTPS está preparado mas desligado (ver [Ativar o HTTPS](#ativar-o-https)).

```
                    VM metro-prod (só a porta 80 aberta; 443 quando houver HTTPS)
  browser ──:80──▶  nginx ─┬─ /                   ──▶ web            (Web App)
                           ├─ /api/core/          ──▶ core          ──▶ core-db
                           ├─ /api/bilhetes/      ──▶ bilhetes      ──▶ bilhetes-db
                           ├─ /api/notificacoes/  ──▶ notificacoes  ──▶ notificacoes-db
                           └─ /auth/              ──▶ keycloak      ──▶ keycloak-db
                                                      rabbitmq (só rede interna)
```

## Rotas

| Caminho público | Destino | Notas |
| --- | --- | --- |
| `/` | `web:8080` | Web App (SPA). `/version` é o da Web App |
| `/api/core/…` | `core:8000` | O prefixo é tirado: `/api/core/linhas` chega como `/linhas` |
| `/api/bilhetes/…` | `bilhetes:8000` | Idem |
| `/api/notificacoes/…` | `notificacoes:8000` | Idem |
| `/auth/…` | `keycloak:8080` | Caminho mantido (o Keycloak corre com `KC_HTTP_RELATIVE_PATH=/auth`) |
| `/health` | o próprio nginx | `{"status":"ok","servico":"nginx"}` |

Em todos os pedidos, o nginx passa `X-Forwarded-For`, `-Proto`, `-Host` e `-Port` (a porta externa, 80 ou 443, não a 8080 do contentor). Passa também o `X-Correlation-ID`: o do cliente, ou um gerado pelo nginx. O ID volta na resposta, incluindo nas de erro.

## Ficheiros

| Ficheiro | O que é |
| --- | --- |
| `docker-compose.yml` | Os 11 contentores, a rede interna e os volumes |
| `.env.example` | Nomes das variáveis, com valores de exemplo. O `.env` real é escrito pelo `arrancar.sh` |
| `arrancar.sh` | Arranque do ambiente completo: valida, copia a configuração, escreve o `.env`, faz `pull` e `up` e verifica tudo pelo nginx |
| `promover.sh` | Promoção de um só serviço: troca a sua linha `<SERVIÇO>_IMAGE` no `.env`, recria só esse contentor, faz o smoke test pelo nginx e o rollback, e regista o resultado em `historico-promocoes.jsonl` |
| `nginx/destinos.conf` | Destinos dos serviços (upstreams). O único ficheiro a mudar no blue-green |
| `nginx/rotas.conf` | As rotas, partilhadas pelo HTTP e pelo HTTPS |
| `nginx/proxy-comum.conf` | Cabeçalhos passados aos serviços |
| `nginx/conf.d/metro.conf` | Servidor HTTP, ID de correlação e logs em JSON |
| `nginx/conf.d/https.conf.desativado` | Servidor HTTPS, pronto mas não carregado |
| `../../.github/workflows/arranque-prod.yml` | Workflow que corre o `arrancar.sh` na metro-prod com os segredos `PROD_*` |
| `../../.github/workflows/promover-prod.yml` | Workflow que confirma o SHA e corre o `promover.sh` na metro-prod (sem segredos `PROD_*`) |
| `../../.github/workflows/autorizar-prod.yml` | Verificação de quem lança, partilhada pelos dois workflows (só os três membros do grupo) |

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

   O runner da metro-prod copia a configuração para `~/metroisjustabus-prod`, escreve o `.env` (`600`), descarrega as imagens e sobe tudo, à espera dos healthchecks. No fim verifica pelo nginx:
   - que os serviços respondem e estão nos SHAs pedidos;
   - que o Keycloak anuncia `http://10.17.0.186/auth/realms/metroisjustabus`, sem `:8080`;
   - que o `X-Correlation-ID` passa.

6. **Testar** de uma máquina na rede do DEI: `http://10.17.0.186/`, `http://10.17.0.186/api/core/linhas` e `http://10.17.0.186/auth/realms/metroisjustabus/account`.

O mesmo workflow serve para voltar a arrancar o ambiente, por exemplo para aplicar uma alteração à configuração (nginx, compose, realm). Só recria os contentores que mudaram. Para pôr uma versão nova de um serviço, usa-se a [promoção](#promover-um-serviço), que tem smoke test e rollback.

> **Atenção: o arranque com SHAs antigos desfaz as promoções, sem aviso.** O arranque escreve as quatro linhas `*_IMAGE` do `.env` com os SHAs que recebe. Se receber o SHA de um serviço anterior ao que foi promovido, volta a pôr essa versão. Antes de correr o arranque, ver [que SHAs estão em produção](#que-shas-estão-em-produção) e usar esses.

## Promover um serviço

O workflow "Promover para produção" (`promover-prod.yml`) leva **um** serviço para uma versão nova. Usa a mesma imagem que passou na pipeline e no deploy em dev, pela etiqueta do SHA, e nunca a constrói na VM. É a entrega contínua com aprovação manual (RNF-16, RNF-17): a aprovação é o próprio acto de correr o workflow, que só os três membros do grupo podem lançar e que fica registado no GitHub e no resumo do job.

```bash
# SHA do último run com sucesso da pipeline do serviço na main
gh run list --workflow ci-cd-core.yml --branch main --status success -L 1 --json headSha -q '.[0].headSha'

gh workflow run promover-prod.yml -f servico=core -f sha=<sha>
gh run watch
```

O que acontece, por esta ordem:

1. **Quem lançou** (`autorizar-prod.yml`, a mesma verificação do arranque). Com outra conta, o workflow falha logo.
2. **O SHA passou na pipeline** (job em `ubuntu-latest`, fora da VM). O SHA tem de ter um run com sucesso de `ci-cd-<serviço>.yml` na `main`, o que inclui os testes, a imagem e o deploy em dev com smoke test. Se não tiver, o workflow falha e a produção não é tocada.
3. **Na metro-prod, antes de mexer em nada**, o `promover.sh` confirma que a imagem existe no GHCR, lê a versão atual (a linha `<SERVIÇO>_IMAGE`) e descarrega a imagem nova. Se algo falhar aqui, a produção não muda.
4. **Só o serviço escolhido muda.** O script troca só a linha `<SERVIÇO>_IMAGE` do `.env`, de forma atómica: escreve uma cópia com permissões `600` ao lado e troca-a com `mv`. Nunca mostra o ficheiro. Depois recria só esse contentor (`up --no-deps`), à espera do healthcheck. As bases, os outros serviços, o nginx e a configuração não mudam. A promoção não copia o `docker-compose.yml` nem o `nginx/`: isso é só no arranque.
5. **Smoke test pelo nginx**, em `http://localhost` dentro da VM:
   - core, bilhetes e notificações: `/api/<serviço>/health` (`status: ok`) e `/api/<serviço>/version` (serviço e SHA novo);
   - web: `/version` (serviço e SHA novo) e `/`. Pelo nginx, o `/health` é o do próprio nginx; o da Web App é o healthcheck do contentor, que o passo 4 já espera.
6. **Rollback automático** se o passo 4 ou o 5 falhar. O script repõe a linha anterior, recria o contentor e repete o smoke test com o SHA anterior. O workflow falha sempre, com `::error::`, e o resultado fica `rollback` (a versão anterior ficou saudável) ou `rollback_falhou` (ver `docker compose logs <serviço>`).

Para demonstrar o rollback, corre-se com `-f simular_falha=true`: o smoke test da versão nova pede um caminho de health que não existe, como no deploy de dev.

Promover o SHA que já está em produção não recria o contentor: só repete o smoke test.

### Histórico das promoções (métricas DORA)

Cada promoção que chega ao passo 4 acrescenta uma linha JSON a `~/metroisjustabus-prod/historico-promocoes.jsonl`. A mesma linha vai, numa tabela, para o resumo do job:

```json
{"data":"2026-11-29T11:04:51Z","quem":"Fandango29","servico":"core","sha_anterior":"7464c97…","sha_novo":"213bc02…","resultado":"sucesso","duracao_s":15}
```

- `data` é o início da promoção, em UTC, e `duracao_s` é a duração total.
- `resultado` é `sucesso`, `rollback`, `rollback_falhou` ou `erro`. O `erro` aparece quando o script é interrompido a meio, por exemplo com o job cancelado; nesse caso confirma-se a linha `<SERVIÇO>_IMAGE` e o contentor. Um `SIGKILL` não pode ser apanhado e não deixa linha.
- As falhas dos passos 1 a 3 não são promoções e não entram no histórico. Ficam só no resumo do job.

Para o relatório, na VM:

```bash
cd ~/metroisjustabus-prod
# Frequência de deploy: promoções com sucesso por dia
jq -s 'map(select(.resultado == "sucesso")) | group_by(.data[0:10]) | map({dia: .[0].data[0:10], promocoes: length})' historico-promocoes.jsonl
# Taxa de falha das alterações
jq -s '{total: length, falhadas: (map(select(.resultado != "sucesso")) | length)}' historico-promocoes.jsonl
# Tempo de recuperação: duração das promoções que acabaram em rollback
jq -c 'select(.resultado == "rollback") | {data, servico, duracao_s}' historico-promocoes.jsonl
```

O lead time de uma alteração é a diferença entre a `data` da promoção e a data do commit, que se obtém no repositório com `git show -s --format=%cI <sha_novo>`.

### Que SHAs estão em produção

Antes de correr o arranque, para não desfazer promoções:

```bash
cd ~/metroisjustabus-prod
docker compose ps --format "{{.Service}} {{.Image}}"     # o que está a correr agora
# Última promoção com sucesso de cada serviço
jq -s 'map(select(.resultado == "sucesso")) | group_by(.servico) | map(last | {servico, sha: .sha_novo})' historico-promocoes.jsonl
```

O `docker compose ps` é a fonte certa: mostra o que está a correr, incluindo o que veio do último arranque. O histórico só tem as promoções. Corre-se o arranque com os SHAs que o `docker compose ps` mostra, mudando apenas o que se quer mesmo mudar.

## Alterações ao esquema numa base existente

O Postgres só corre os scripts de `init-db/` ao criar o volume, e a promoção não copia configuração. Um script novo do esquema aplica-se à mão, **antes** de promover o serviço que precisa dele. O comando usa o psql de dentro do contentor (no `core-db`, `POSTGRES_USER` e `POSTGRES_DB` são o `CORE_DB_USER` e o `CORE_DB_NAME`): não pede password nem obriga a abrir o `.env`. Numa shell da VM:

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

### Migrações automáticas (desenho, #76; ainda não ligado)

Em dev, o esquema já é aplicado pelo `deploy/dev/migrar.sh` (ver `deploy/dev/README.md`, "Migrações do esquema"). Em produção, enquanto isto não estiver ligado, vale o procedimento à mão acima. O desenho, para a parte da #76 que depende do DEI:

- **Arranque:** o `arrancar.sh` corre `bash migrar.sh --servico core --pasta "${PASTA}/init-db" -- <argumentos do compose da pasta fixa>` (e o mesmo para o Bilhetes, com `init-db-bilhetes`) depois de as bases ficarem saudáveis e antes de arrancar os serviços.
- **Promoção:** o `promover.sh` corre-o antes de recriar o contentor, com os scripts do SHA promovido: `git archive <sha> deploy/dev/init-db…` para uma pasta temporária, porque a promoção não copia configuração. Se a migração falhar, a promoção para e o serviço anterior continua a correr.
- **Sem `initdb.d`:** as montagens `init-db` e `init-db-bilhetes` saem também do compose de produção, como em dev.
- **Primeira execução:** a base de produção não tem tabela de controlo. A linha de base regista o que já existe sem o correr e aplica o resto: se o Bilhetes de produção só tiver o `01` (do `initdb.d`), o `01` fica como `linha de base` e o `02` a `04` são aplicados de verdade, cada um na sua transação (o `UPDATE` do `03` faz então o acerto para que foi escrito).

## Variáveis novas de um serviço

A promoção só troca a imagem: o `docker-compose.yml` da pasta fixa só muda num arranque. Quando um serviço passa a precisar de variáveis novas, primeiro corre-se o arranque com os SHAs em produção (traz o compose novo) e só depois se promove a versão nova.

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

Não é preciso fazer nada: todos os contentores têm `restart: unless-stopped` e voltam com o Docker. Os dados estão nos volumes `metroisjustabus-prod_*-dados`.

Para confirmar, numa shell da VM, com o utilizador do runner:

```bash
cd ~/metroisjustabus-prod
docker compose ps                        # todos "healthy"
curl -s http://localhost/health          # nginx
curl -s http://localhost/api/core/health
```

Se algum serviço não voltar, ver os logs (`docker compose logs --tail 100 <serviço>`) e correr de novo o arranque com os SHAs que estão em produção (ver [Que SHAs estão em produção](#que-shas-estão-em-produção)). Nunca usar `docker compose down -v`: apaga os volumes, e com eles as bases de dados e as contas dos passageiros.

## Um serviço em baixo (RNF-01)

O nginx não depende de nenhum serviço para arrancar. Resolve os nomes dos contentores em execução pelo DNS interno do Docker (`resolve` em `destinos.conf`, com `valid=5s`). Por isso:

- um serviço parado só dá erro nas suas rotas; as outras continuam a responder;
- nos primeiros ~5 segundos o erro é `504`, porque o nginx ainda tem o IP antigo. Depois disso é `502`;
- o nginx arranca mesmo com serviços parados;
- quando o serviço volta, o nginx encontra-o em ~5 segundos, mesmo com outro IP, sem ser reiniciado.

O Core também não depende do `rabbitmq` (#16). Com o broker em baixo, continua a responder e a aceitar as escritas do staff. Os eventos ficam na tabela `outbox` e o relay tenta de novo com uma espera crescente (1, 2, 4… até 60 s). Quando o broker volta, saem por ordem de escrita, lote a lote. Com duas instâncias do Core (blue-green), a ordem entre perturbações não é garantida, e os consumidores usam o `ocorrido_em` (ver `docs/convencao-eventos.md`). Enquanto isso, os logs do Core mostram `relay do outbox sem conseguir publicar`, só com a classe do erro, sem URL nem password.

## Logs e diagnóstico

Os serviços Python e o nginx escrevem uma linha JSON por pedido no stdout, todas com o `correlation_id`. Para seguir um pedido pelo sistema:

```bash
cd ~/metroisjustabus-prod
docker compose logs --no-log-prefix nginx core bilhetes notificacoes | grep '"<correlation_id>"'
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

**Nunca usar `partialImport` com `ifResourceExists=OVERWRITE`.** Foi testado contra o Keycloak 26.4.7: o `OVERWRITE` apaga e recria os papéis do realm, com IDs novos, e os utilizadores perdem todos os papéis, incluindo o `default-roles-metroisjustabus` (o papel `passageiro`). Em produção isso tirava o acesso a todos os passageiros.

## Ativar o HTTPS

Quando o DEI entregar o IP público, o DNS `metroisjustabus.dei.uc.pt` e o certificado:

1. Na VM, pôr o certificado e a chave em `~/metroisjustabus-prod/certs/fullchain.pem` e `privkey.pem`, fora do repositório (RNF-10). No contentor, o nginx corre com o UID 101, por isso a chave tem de lhe pertencer e só ele a pode ler: `sudo chown 101:101 certs/privkey.pem && sudo chmod 600 certs/privkey.pem`, com `chmod 755 certs`.
2. No repositório, num PR:
   - renomear `nginx/conf.d/https.conf.desativado` para `https.conf`;
   - em `docker-compose.yml`, descomentar `"443:8443"` e o volume `./certs:/etc/nginx/certs:ro`;
   - em `nginx/conf.d/metro.conf`, trocar o `include rotas.conf` do servidor HTTP pelas duas linhas comentadas (redirecionamento 80 → 443);
   - no workflow, mudar o valor por omissão de `url_publico` para `https://metroisjustabus.dei.uc.pt`.
3. Depois do merge, correr o workflow com `url_publico=https://metroisjustabus.dei.uc.pt`. O nginx é recriado (portas novas) e o Keycloak também, porque muda o `KC_HOSTNAME`.
4. Como o realm já existe, o redirect URI novo do cliente `web` aplica-se como em [Aplicar uma alteração ao realm](#aplicar-uma-alteração-ao-realm) (linha "Cliente `web`").
5. Confirmar que o `issuer` em `https://metroisjustabus.dei.uc.pt/auth/realms/metroisjustabus/.well-known/openid-configuration` começa por `https://` e não tem porta.

O `X-Forwarded-Port` passa a 443 sozinho (o `map` em `metro.conf`).

## Preparação do blue-green (semana 3)

As rotas (`rotas.conf`) apontam para nomes de upstream (`core`, `bilhetes`, …), e os destinos reais estão só em `destinos.conf`. Para trocar de versão sem parar o serviço, arranca-se a versão nova num contentor com outro nome, muda-se o `server` do upstream e recarrega-se o nginx:

```bash
docker compose exec nginx nginx -t && docker compose exec nginx nginx -s reload
```

As pastas `nginx/` estão montadas inteiras, por isso o nginx vê o ficheiro editado sem ser recriado. O `arrancar.sh` faz este reload no fim de cada execução.

Por agora, a promoção (`promover.sh`) recria o contentor com o mesmo nome, por isso o serviço fica uns segundos em baixo. No blue-green muda só o passo que recria o contentor: a versão nova arranca ao lado, o smoke test é feito a ela, e a troca e o rollback passam a ser editar o `destinos.conf` e fazer reload. A validação do SHA, o histórico e o workflow ficam iguais.

## Passwords: o que acontece quando mudam

- O Postgres só usa `POSTGRES_PASSWORD` quando cria o volume. O Keycloak só cria o `admin` quando a base está vazia. Mudar um destes segredos no GitHub depois do primeiro arranque **não** muda a password na base. O workflow seguinte escreve o valor novo no `.env` e o serviço deixa de conseguir entrar.
- Por isso, a rotação de uma password é um procedimento à parte, ainda não automatizado: muda-se a password dentro da base (`ALTER USER`, ou na consola do Keycloak) para o mesmo valor do segredo novo, e só depois se corre o workflow.
- O `admin` do Keycloak criado no arranque é temporário (o Keycloak 26 mostra um aviso na consola). Criar um administrador definitivo, com 2FA, é um passo posterior.

## Riscos aceites

- **Segredos `PROD_*` acessíveis a qualquer workflow de qualquer ramo.** No plano Free não há environments em repositórios privados, por isso os segredos de produção são segredos do repositório. Um workflow de qualquer ramo, incluindo um ramo novo com um workflow novo, pode lê-los e enviá-los para fora. A verificação de quem lança (`autorizar-prod.yml`) protege apenas o `arranque-prod.yml` e o `promover-prod.yml`, não os outros workflows. Mitigações:
  - só os três membros do grupo têm acesso de escrita ao repositório;
  - os PRs que mexem em `.github/workflows/` são revistos por outro membro antes do merge;
  - os valores são aleatórios, só servem para esta VM, e as bases e o RabbitMQ não estão expostos fora da rede interna.

  Quando houver environments (repositório público ou plano pago), os segredos passam para um environment `production` com revisores obrigatórios.
- **Passwords visíveis a quem tem acesso ao Docker na VM.** As passwords chegam aos contentores como variáveis de ambiente, por isso aparecem em `docker inspect`. Qualquer utilizador do grupo `docker` da metro-prod as pode ver, tal como o `.env`.
- **Consola de administração do Keycloak** (`/auth/admin`) acessível pelo nginx a partir da rede do DEI. Com o IP público passa a estar acessível da Internet, por isso deve ser restringida antes disso (p. ex. `allow`/`deny` no nginx).
- **Só HTTP** até haver IP público e certificado. Por agora o acesso é só pela rede privada do DEI.
