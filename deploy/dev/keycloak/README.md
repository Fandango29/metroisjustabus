# Keycloak: realm `metroisjustabus`

Configuração do serviço de identidade em dev (issue #22; base de RF-50, RF-51, A-18, A-19, RNF-10, RNF-20).

| Ficheiro | O que é |
| --- | --- |
| `realm-metroisjustabus.json` | Realm importado automaticamente no arranque (`start-dev --import-realm`) |
| `criar-utilizadores-teste.sh` | Cria um passageiro e um staff de teste, com passwords vindas de variáveis de ambiente |

O `docker-compose.yml` monta esta pasta em `/opt/keycloak/data/import` (só leitura). Se o realm já existir, o import é ignorado.

## O que o realm tem

- Papéis do realm: `passageiro`, `staff` e `administrador`. O `administrador` inclui `view-users`, `query-users` e `manage-users` do `realm-management`, para gerir as contas de staff (A-18).
- Registo de contas ativo (RF-50). O formulário só pede nome, email e password (A-19), e o email é o nome de utilizador. Toda a conta nova recebe `passageiro` pelo papel por omissão `default-roles-metroisjustabus`.
- Cliente `web`: público, Authorization Code com PKCE obrigatório (`S256`). Redirect URIs `http://localhost:5173/*` (Vite) e `http://10.17.0.189:8003/*` (nginx na metro-dev). O IP da metro-dev está desatualizado (a VM mudou de IP e ainda vai mudar quando o DEI o fixar). Quando estiver fixo, atualiza-se aqui. O login por esse endereço também precisa de HTTPS (ver abaixo).
- Os papéis do realm vão no access token em `realm_access.roles` (client scope `roles`).

## Como os serviços validam os tokens (RNF-09)

O Core, o Bilhetes e as Notificações usam o mesmo `app/autenticacao.py` (cópia idêntica nos três, ver o `CLAUDE.md`). Cada um aceita só access tokens RS256 assinados com uma chave do JWKS do realm. Valida `exp`/`iat`/`nbf`, o `iss`, o `typ` (`Bearer`, não o ID token) e o `azp`, que tem de ser o cliente `web`. Os papéis vêm de `realm_access.roles`.

- **`azp` em vez de `aud`.** O realm não tem mapper de audiência, e o papel por omissão não inclui papéis do cliente `account`. Por isso os tokens do cliente `web` podem não trazer `aud`. O `azp` diz que cliente pediu o token. Se um dia houver um mapper de audiência para os serviços, os serviços podem passar a validar o `aud`. Em produção, uma mudança ao realm segue os passos do `deploy/prod/README.md`.
- **Issuer e JWKS são URLs diferentes.** O `iss` dos tokens é o URL por onde o browser chegou ao Keycloak. Os serviços leem as chaves pela rede do Docker:

| Ambiente | `KEYCLOAK_ISSUER` | `KEYCLOAK_JWKS_URL` |
| --- | --- | --- |
| Dev no portátil | `http://localhost:8080/realms/metroisjustabus` (por omissão) | `http://keycloak:8080/realms/metroisjustabus/protocol/openid-connect/certs` (por omissão) |
| metro-dev | `http://<IP da VM>:8080/realms/metroisjustabus` | igual ao de cima |
| Produção | `${URL_PUBLICO}/auth/realms/metroisjustabus` (no compose) | `http://keycloak:8080/auth/realms/metroisjustabus/protocol/openid-connect/certs` |

Em dev o Keycloak corre em `start-dev`, sem hostname fixo, e o `iss` segue o host do pedido. Um token pedido por `localhost:8080` só é aceite por um serviço com o issuer `localhost`. Na metro-dev, o `deploy.sh` reescreve o `.env` sem estas variáveis, por isso os serviços ficam com o issuer `localhost` por omissão. Para testar o login pelo IP da VM é preciso passar `KEYCLOAK_ISSUER` ao compose. Sem Keycloak, as rotas públicas continuam a funcionar e só as rotas protegidas respondem 503.

Para experimentar à mão, é preciso um access token pedido pelo cliente `web` (Authorization Code com PKCE, p. ex. através do login da Web App), com `staff@teste.local`. Os tokens da consola de conta (`/realms/metroisjustabus/account`) têm `azp: account-console` e dão 401. O cliente `web` não tem `directAccessGrants`, por isso não há login por password no `curl`. Com o token de um passageiro, a resposta é 403. O token nunca se põe em ficheiros nem em issues.

O ficheiro foi escrito à mão, não exportado com `kc.sh export`. Uma exportação completa traz as chaves privadas do realm e segredos de clientes internos (RNF-10). O Keycloak gera-os no import. O ficheiro não tem utilizadores, passwords nem segredos.

**Para mudar a configuração**, edita-se o JSON. O import só acontece quando o realm não existe, por isso a seguir é preciso recriar o contentor: `docker compose up -d --force-recreate keycloak`.

## Arranque em dev local

```bash
cd deploy/dev
docker compose up -d keycloak     # credenciais de admin vêm do .env (ver .env.example)
docker compose logs keycloak | grep "Realm 'metroisjustabus' imported"
```

Arranque limpo, como pede a issue: `docker compose down -v && docker compose up keycloak`. Atenção: o `down -v` também apaga os volumes das bases de dados. Para recomeçar só o Keycloak, basta `docker compose up -d --force-recreate keycloak`, porque o Keycloak não tem volume.

## Arranque na metro-dev

A pipeline nunca sobe o Keycloak. O `deploy.sh` só faz `compose up` do serviço que está a implantar, e o Keycloak não é dependência de nenhum. Arranca-se à mão, uma vez, numa shell da VM, no diretório `deploy/dev` do checkout do runner (o mesmo onde corre o `deploy.sh`):

```bash
read -rp  "Utilizador admin: " KEYCLOAK_ADMIN_USER
read -rsp "Password admin: "   KEYCLOAK_ADMIN_PASSWORD; echo
export KEYCLOAK_ADMIN_USER KEYCLOAK_ADMIN_PASSWORD
docker compose up -d keycloak
unset KEYCLOAK_ADMIN_PASSWORD
```

- **De onde vêm as credenciais de admin:** a equipa escolhe-as e guarda-as fora do repositório (gestor de passwords da equipa). Só passam pela shell de quem arranca o Keycloak. O Compose dá prioridade às variáveis da shell sobre o `.env`. O `.env` da VM é reescrito pelo `deploy.sh` e não as tem. O `read -s` não as mostra nem as guarda no histórico.
- **Ciclo de vida (sem volume):** o administrador só é criado quando a base interna do Keycloak está vazia. `docker restart` e os reboots da VM (`restart: unless-stopped`) mantêm o contentor, e com ele o admin e os utilizadores de teste. Se o contentor for recriado (`down`, `--force-recreate`, mudança da configuração do serviço), o realm volta do JSON mas o admin e os utilizadores perdem-se. Nesse caso repetem-se os comandos acima e o script de utilizadores.
- O Keycloak 26 marca este administrador como temporário e mostra um aviso na consola. Em dev é aceitável.

## Utilizadores de teste

Com o Keycloak a correr, em `deploy/dev`:

```bash
read -rp  "Admin Keycloak: " KEYCLOAK_ADMIN_USER
read -rsp "Password admin: " KEYCLOAK_ADMIN_PASSWORD; echo
read -rsp "Password passageiro de teste: " TESTE_PASSAGEIRO_PASSWORD; echo
read -rsp "Password staff de teste: "      TESTE_STAFF_PASSWORD; echo
export KEYCLOAK_ADMIN_USER KEYCLOAK_ADMIN_PASSWORD TESTE_PASSAGEIRO_PASSWORD TESTE_STAFF_PASSWORD
./keycloak/criar-utilizadores-teste.sh
unset KEYCLOAK_ADMIN_PASSWORD TESTE_PASSAGEIRO_PASSWORD TESTE_STAFF_PASSWORD
```

São criados `passageiro@teste.local` (papel `passageiro`) e `staff@teste.local` (papéis `passageiro` e `staff`). Os emails mudam-se com `TESTE_PASSAGEIRO_EMAIL` e `TESTE_STAFF_EMAIL`. O script pode correr várias vezes: não duplica utilizadores, só volta a definir as passwords.

## Verificar o realm

Com as variáveis `KEYCLOAK_ADMIN_*` exportadas como acima:

```bash
kc() { docker compose exec -T -e KEYCLOAK_ADMIN_USER -e KEYCLOAK_ADMIN_PASSWORD keycloak sh -c \
  '/opt/keycloak/bin/kcadm.sh config credentials --config /tmp/kc.cfg --server http://localhost:8080 --realm master --user "$KEYCLOAK_ADMIN_USER" --password "$KEYCLOAK_ADMIN_PASSWORD" >/dev/null && /opt/keycloak/bin/kcadm.sh "$@" --config /tmp/kc.cfg; r=$?; rm -f /tmp/kc.cfg; exit $r' sh "$@"; }

kc get roles -r metroisjustabus --fields name
kc get realms/metroisjustabus --fields registrationAllowed,registrationEmailAsUsername,defaultRole
kc get clients -r metroisjustabus -q clientId=web --fields clientId,publicClient,redirectUris,webOrigins,attributes
kc get users -r metroisjustabus --fields username
kc get-roles -r metroisjustabus --uusername staff@teste.local --effective --fields name

# Access token de exemplo do staff: realm_access.roles tem de conter passageiro e staff
CID=$(kc get clients -r metroisjustabus -q clientId=web --fields id --format csv --noquotes | tr -d '\r')
UID_STAFF=$(kc get users -r metroisjustabus -q username=staff@teste.local --fields id --format csv --noquotes | tr -d '\r')
kc get "clients/$CID/evaluate-scopes/generate-example-access-token" -r metroisjustabus -q userId="$UID_STAFF" | grep -A4 realm_access
```

Registo manual: em `http://localhost:8080/realms/metroisjustabus/account` → "Register". A conta nova aparece com o papel `passageiro`.

## Testar o login da Web App no portátil

Login da Web App (#29, RF-50): Authorization Code com PKCE S256 pelo cliente `web`. Detalhes em `services/web/README.md`, "Login". Para testar no portátil só é preciso o Keycloak local, o Core e o `npm run dev`. Criar uma conta pelo "Criar conta" não precisa das credenciais de admin.

1. **Keycloak local**, em `deploy/dev`. Arranca-se à mão. As credenciais de admin só são precisas para os utilizadores de teste ou para a consola, e leem-se em separado, como na metro-dev:

   ```bash
   read -rp  "Utilizador admin: " KEYCLOAK_ADMIN_USER
   read -rsp "Password admin: "   KEYCLOAK_ADMIN_PASSWORD; echo
   export KEYCLOAK_ADMIN_USER KEYCLOAK_ADMIN_PASSWORD
   docker compose up -d keycloak
   unset KEYCLOAK_ADMIN_PASSWORD
   docker compose logs keycloak | grep "Realm 'metroisjustabus' imported"
   ```

   Opcional: criar `passageiro@teste.local` e `staff@teste.local` com o `criar-utilizadores-teste.sh` ([Utilizadores de teste](#utilizadores-de-teste)).
2. **Core** em `http://localhost:8000`, como em `services/web/README.md` (p. ex. a imagem em memória).
3. **Web App**, em `services/web`: `npm ci` e `npm run dev`. O `/config.json` do Vite aponta para `http://localhost:8080`. Para outro Keycloak, usar `KEYCLOAK_URL=... npm run dev`.
4. Abrir **`http://localhost:5173`**, com `localhost` e não `127.0.0.1`. É o redirect URI do realm, e o browser só dá o Web Crypto (preciso para o PKCE) em `localhost` ou HTTPS.
5. Verificar:
   - Sem sessão, o cabeçalho mostra "Entrar" e "Criar conta", e as linhas e as perturbações abrem como antes.
   - **Criar conta** leva ao registo do Keycloak (nome, email, password). Depois de o submeter, volta-se à mesma página da Web App, já com o nome e "Sair". Na consola de admin, a conta nova tem o papel `passageiro`.
   - **Entrar** leva ao login do Keycloak e volta à mesma página. No pedido de autorização (separador Rede das ferramentas do browser) aparecem `response_type=code` e `code_challenge_method=S256`.
   - **Recarregar** a página mantém a sessão sem pedir a password (check-sso silencioso).
   - Os pedidos a `/api/core/...` levam `Authorization: Bearer …`. Em Application/Storage, o `localStorage` e o `sessionStorage` não têm tokens.
   - **Sair** termina a sessão no Keycloak (um novo "Entrar" pede de novo a password) e volta à página inicial como visitante.
   - Com o Keycloak parado, a Web App abre na mesma: o cabeçalho mostra "Entrar indisponível" ao fim de alguns segundos.

Os serviços aceitam estes tokens porque o issuer por omissão é `http://localhost:8080/realms/metroisjustabus`, o mesmo com que o browser chega ao Keycloak.

**Na metro-dev e na produção**, a Web App abre por HTTP num IP. Aí o browser não dá o Web Crypto e o cabeçalho mostra "Entrar indisponível (é preciso HTTPS)"; as páginas públicas funcionam. O login passa a funcionar quando o HTTPS for ligado. Na produção, segue-se o `deploy/prod/README.md` ("Ativar o HTTPS"), que já inclui o redirect URI do cliente `web`. Na metro-dev, é preciso também o redirect URI com o endereço fixo da VM neste realm e o `KEYCLOAK_ISSUER` dos serviços (ver acima). O `WEB_KEYCLOAK_URL` já está preparado no compose (`:8080`, o host da página).
