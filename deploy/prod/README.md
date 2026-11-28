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
| `nginx/destinos.conf` | Destinos dos serviços (upstreams). O único ficheiro a mudar no blue-green |
| `nginx/rotas.conf` | As rotas, partilhadas pelo HTTP e pelo HTTPS |
| `nginx/proxy-comum.conf` | Cabeçalhos passados aos serviços |
| `nginx/conf.d/metro.conf` | Servidor HTTP, ID de correlação e logs em JSON |
| `nginx/conf.d/https.conf.desativado` | Servidor HTTPS, pronto mas não carregado |
| `../../.github/workflows/arranque-prod.yml` | Workflow que corre o `arrancar.sh` na metro-prod com os segredos `PROD_*` |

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

4. **Escolher os SHAs**: o último run com sucesso de cada pipeline na `main`. São diferentes por serviço, porque cada pipeline só corre quando o seu serviço muda:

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

O mesmo workflow serve para voltar a arrancar o ambiente, ou para o arrancar com outros SHAs. Só recria os contentores que mudaram. A promoção de um serviço de cada vez, com smoke test e rollback, é a issue #37.

## Se a VM reiniciar

Não é preciso fazer nada: todos os contentores têm `restart: unless-stopped` e voltam com o Docker. Os dados estão nos volumes `metroisjustabus-prod_*-dados`.

Para confirmar, numa shell da VM, com o utilizador do runner:

```bash
cd ~/metroisjustabus-prod
docker compose ps                        # todos "healthy"
curl -s http://localhost/health          # nginx
curl -s http://localhost/api/core/health
```

Se algum serviço não voltar, ver os logs (`docker compose logs --tail 100 <serviço>`) e correr de novo o workflow com os mesmos SHAs. Nunca usar `docker compose down -v`: apaga os volumes, e com eles as bases de dados e as contas dos passageiros.

## Um serviço em baixo (RNF-01)

O nginx não depende de nenhum serviço para arrancar. Resolve os nomes dos contentores em execução pelo DNS interno do Docker (`resolve` em `destinos.conf`, com `valid=5s`). Por isso:

- um serviço parado só dá erro nas suas rotas; as outras continuam a responder;
- nos primeiros ~5 segundos o erro é `504`, porque o nginx ainda tem o IP antigo. Depois disso é `502`;
- o nginx arranca mesmo com serviços parados;
- quando o serviço volta, o nginx encontra-o em ~5 segundos, mesmo com outro IP, sem ser reiniciado.

## Logs e diagnóstico

Os serviços Python e o nginx escrevem uma linha JSON por pedido no stdout, todas com o `correlation_id`. Para seguir um pedido pelo sistema:

```bash
cd ~/metroisjustabus-prod
docker compose logs --no-log-prefix nginx core bilhetes notificacoes | grep '"<correlation_id>"'
```

O nginx regista `metodo`, `caminho` (sem query string), `estado`, `duracao_ms` e `destino` (IP do contentor, ou o nome do upstream quando não havia destino). Não regista cabeçalhos nem corpos (RNF-10, RNF-11).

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

## Passwords: o que acontece quando mudam

- O Postgres só usa `POSTGRES_PASSWORD` quando cria o volume. O Keycloak só cria o `admin` quando a base está vazia. Mudar um destes segredos no GitHub depois do primeiro arranque **não** muda a password na base. O workflow seguinte escreve o valor novo no `.env` e o serviço deixa de conseguir entrar.
- Por isso, a rotação de uma password é um procedimento à parte, ainda não automatizado: muda-se a password dentro da base (`ALTER USER`, ou na consola do Keycloak) para o mesmo valor do segredo novo, e só depois se corre o workflow.
- O `admin` do Keycloak criado no arranque é temporário (o Keycloak 26 mostra um aviso na consola). Criar um administrador definitivo, com 2FA, é um passo posterior.

## Riscos aceites

- **Segredos `PROD_*` acessíveis a qualquer workflow de qualquer ramo.** No plano Free não há environments em repositórios privados, por isso os segredos de produção são segredos do repositório. Um workflow de qualquer ramo, incluindo um ramo novo com um workflow novo, pode lê-los e enviá-los para fora. A verificação de quem lança protege apenas o `arranque-prod.yml`, não os outros workflows. Mitigações:
  - só os três membros do grupo têm acesso de escrita ao repositório;
  - os PRs que mexem em `.github/workflows/` são revistos por outro membro antes do merge;
  - os valores são aleatórios, só servem para esta VM, e as bases e o RabbitMQ não estão expostos fora da rede interna.

  Quando houver environments (repositório público ou plano pago), os segredos passam para um environment `production` com revisores obrigatórios.
- **Passwords visíveis a quem tem acesso ao Docker na VM.** As passwords chegam aos contentores como variáveis de ambiente, por isso aparecem em `docker inspect`. Qualquer utilizador do grupo `docker` da metro-prod as pode ver, tal como o `.env`.
- **Consola de administração do Keycloak** (`/auth/admin`) acessível pelo nginx a partir da rede do DEI. Com o IP público passa a estar acessível da Internet, por isso deve ser restringida antes disso (p. ex. `allow`/`deny` no nginx).
- **Só HTTP** até haver IP público e certificado. Por agora o acesso é só pela rede privada do DEI.
