# Web App

SPA em React (Vite) com as páginas públicas da rede (#55): linhas, paragens, horários,
próximas passagens, viagens e perturbações. Também tem o login com o Keycloak (#29, RF-50):
entrar, criar conta e sair. Não tem lógica de negócio: só chama as APIs dos serviços.

## Correr localmente (`npm run dev` com o Core local)

1. Pôr o Core a responder em `http://localhost:8000`. Há três formas:
   - **Em memória**, com os dados de exemplo e sem base de dados nem `.env` (na raiz do
     repositório):

     ```bash
     docker build --target final -t core-local services/core
     docker run --rm -p 127.0.0.1:8000:8000 core-local
     ```

     Ou, com Python 3.13: `pip install -r requirements.txt` e
     `uvicorn app.main:app --port 8000` na pasta `services/core`.
   - **Com o ambiente de dev completo** (`deploy/dev`), em que o Core já está na porta 8000.
   - **Noutro endereço**: indicar o Core no `CORE_URL`
     (p. ex. `CORE_URL=http://<IP da metro-dev>:8000 npm run dev`, com o Core da metro-dev
     pela VPN).
2. Na pasta `services/web`, com o Node 24:

   ```bash
   npm ci
   npm run dev
   ```

3. Abrir `http://localhost:5173` (com `localhost`, e não `127.0.0.1`: é o endereço que está
   no realm e o que o browser trata como seguro para o login).

Para experimentar o login, é preciso também o Keycloak local: ver
[Testar o login no portátil](../../deploy/dev/keycloak/README.md#testar-o-login-da-web-app-no-portátil).
Sem ele, as páginas públicas funcionam e o cabeçalho mostra "Entrar indisponível".

Outros comandos: `npm run lint`, `npm test` e `npm run test:cobertura`. A pipeline corre os
dois últimos no contentor de testes (`docker build --target teste`). Dependências novas entram
com a versão exata, e o `package-lock.json` gera-se no contentor `node:24.22.3-alpine`.

## Como os pedidos chegam ao Core (sem CORS)

A Web App chama sempre caminhos relativos, no mesmo endereço do site
(`/api/core/linhas`, ...). O Core não tem CORS. Quem encaminha depende do ambiente, e o
prefixo é sempre tirado (`/api/core/linhas` chega ao Core como `/linhas`):

| Ambiente | Quem encaminha `/api/core/` | Onde |
| --- | --- | --- |
| Portátil (`npm run dev`) | proxy do Vite → `CORE_URL` (por omissão `http://localhost:8000`) | `vite.config.js` |
| metro-dev (contentor, porta 8003) | nginx do contentor → `core:8000` na rede do compose | `nginx.conf` |
| Produção | nginx da frente → `core` (o contentor da Web App só recebe o resto) | `deploy/prod/nginx/rotas.conf` |

O nginx do contentor resolve o `core` em cada pedido pelo DNS do Docker: arranca sem o Core,
e um Core em baixo dá 502 só em `/api/core/`.

## Login (RF-50)

- **Fluxo:** Authorization Code com PKCE S256 no cliente público `web` do realm, com o
  [keycloak-js](https://www.npmjs.com/package/keycloak-js) (versão fixa). A password só se
  escreve na página do Keycloak. "Criar conta" abre o registo do Keycloak, e a conta nova
  recebe o papel `passageiro` (papel por omissão do realm). Sem implicit flow nem password
  na Web App.
- **Tokens só em memória.** Durante o redirect, o keycloak-js guarda no `localStorage` o estado
  do pedido (state, nonce, verificador PKCE) e apaga-o no regresso. Nunca guarda tokens. Ao
  recarregar a página, a sessão recupera-se sem password, pelo check-sso silencioso (um iframe
  invisível que acaba em `public/silent-check-sso.html`). O token renova-se 30 s antes de
  expirar. Se a sessão acabar, a app volta ao estado de visitante. "Sair" termina a sessão no
  Keycloak (por POST, sem o ID token na URL) e esquece os tokens.
- **Pedidos:** com sessão, o `api/cliente.js` junta `Authorization: Bearer` só aos pedidos
  `/api/...` do próprio site. Um 401 renova o token e repete o pedido uma vez; se a sessão
  acabou, a página mostra "A sessão terminou". Um 403 dá "não tem permissão".
- **Só em contexto seguro.** O PKCE precisa do Web Crypto do browser, que só existe em HTTPS ou
  em `localhost`. Por HTTP noutro endereço (hoje a metro-dev e a produção), o cabeçalho mostra
  "Entrar indisponível (é preciso HTTPS)" e as páginas públicas funcionam como antes. O login
  passa a funcionar aí quando o HTTPS for ligado (`deploy/prod/README.md`, "Ativar o HTTPS").
- **Esconder um botão não é segurança:** os serviços validam sempre o token e o papel (RNF-09).

### Onde está o Keycloak (`/config.json`)

A Web App lê o `/config.json` quando arranca: `{"keycloak": {"url", "realm", "cliente"}}`.
A mesma imagem serve em todos os ambientes, sem a reconstruir:

| Ambiente | Quem serve o `/config.json` | `url` do Keycloak |
| --- | --- | --- |
| Portátil (`npm run dev`) | `vite.config.js` | `KEYCLOAK_URL`, por omissão `http://localhost:8080` |
| metro-dev (contentor) | `nginx.conf` (template), variável `WEB_KEYCLOAK_URL` do compose | `:8080`, ou seja, o host por onde se abriu a página, na porta 8080 (sem IP fixo) |
| Produção | `nginx.conf` do contentor, valor por omissão do `Dockerfile` | `/auth`, no próprio site |

O `url` aceita um caminho (`/auth`), `:porta` ou um URL `http(s)` absoluto. O
`docker-entrypoint.d/12-validar-login-web.sh` recusa qualquer outro valor (o contentor não
arranca), e a app volta a validá-lo. O realm e o cliente mudam com `WEB_KEYCLOAK_REALM` e
`WEB_KEYCLOAK_CLIENTE`. Uma página aberta por um endereço que não esteja nos redirect URIs do
cliente `web` não consegue entrar: o check-sso desiste ao fim de 10 s e mostra "Entrar
indisponível".

### Cabeçalhos de segurança (nginx do contentor)

O login não precisa de nenhum. O nginx manda uma CSP mínima (`script-src 'self'`,
`object-src 'none'`, `base-uri 'self'`, `frame-ancestors 'self'`), `X-Content-Type-Options:
nosniff` e `Referrer-Policy: same-origin`. O `connect-src` e o `frame-src` não se restringem,
porque o Keycloak muda de origem por ambiente. Por isso, nada de scripts inline (nem no
`silent-check-sso.html`, que carrega o `silent-check-sso.js`). Um `add_header` num `location`
substitui os do `server`: quem acrescentar um repete-os lá.

### Páginas que exigem sessão ou papel

```jsx
// rotas.jsx
<Route path="bilhetes" element={<RotaProtegida papel="passageiro"><MeusBilhetes /></RotaProtegida>} />
<Route element={<RotaProtegida papel="staff" />}>
  <Route path="backoffice/perturbacoes" element={<GerirPerturbacoes />} />
</Route>
```

Sem sessão, a `RotaProtegida` leva ao login e volta à mesma página. Sem o papel, mostra "Sem
permissão". Dentro de um componente, `useSessao()` (de `autenticacao/contexto.js`) dá
`estado`, `nome`, `papeis`, `temPapel(papel)`, `entrar()`, `criarConta()` e `sair()`. Nos
testes, `renderNaRota(caminho, { sessao: passageiro() })`, com as sessões simuladas de
`testes/sessao.js` (por omissão, um visitante).

## Estrutura

```
src/
  main.jsx                cria a sessão do Keycloak e liga-a ao cliente da API
  App.jsx, rotas.jsx      sessão, router (react-router) e a lista de rotas: uma página nova entra em rotas.jsx
  api/cliente.js          o único sítio que chama o fetch: erros, tempo limite, X-Correlation-ID, Authorization
  api/core.js             consultas ao Core; os IDs entram no caminho só por segmento()
  autenticacao/           login (RF-50): /config.json, sessão do Keycloak (o único sítio com o
                          keycloak-js), ProvedorSessao/useSessao e RotaProtegida
  utils/caminhos.js       links das páginas (IDs com encodeURIComponent)
  utils/horas.js          datas e horas em hora de Lisboa (sem converter para o fuso do browser)
  hooks/usePedido.js      faz um pedido, cancela-o quando a página muda e dá "tentar de novo"
  componentes/            Layout (navegação e Conta), Estados (a carregar, vazio, erro), etiquetas de estado
  paginas/                uma página por rota, cada uma com o seu teste
  testes/                 API e sessão simuladas (sem rede), render numa rota e dados de exemplo
public/silent-check-sso.* fim do check-sso silencioso (iframe), sem scripts inline
```

### Acrescentar uma página

1. Criar `src/paginas/<Pagina>.jsx` e o teste `<Pagina>.test.jsx` (caminho feliz, vazio, erro e
   404/422, com `simularApi` e `renderNaRota`).
2. Acrescentar a rota em `src/rotas.jsx` e o caminho em `src/utils/caminhos.js`. Se a página for
   para o menu, acrescentá-la também à `NAVEGACAO` de `src/componentes/Layout.jsx`.
3. Fazer os pedidos com `usePedido` e mostrá-los com `ResultadoPedido`, que trata do "a
   carregar", do vazio e dos erros.

### Chamar outro serviço (p. ex. Bilhetes)

1. Criar `src/api/bilhetes.js` com `pedirJson('/api/bilhetes/...')`. Com sessão, o
   `Authorization` já vai sozinho (não se passa no parâmetro `cabecalhos`). As páginas que
   precisam dele ficam dentro de uma `RotaProtegida`.
2. Acrescentar o proxy de `/api/bilhetes/` no `vite.config.js` e no `nginx.conf`, como o do
   Core. Na produção, o nginx da frente já o encaminha.

### Regras

- Texto que vem das APIs (p. ex. a descrição de uma perturbação) entra sempre como texto no
  JSX. Nunca `dangerouslySetInnerHTML` nem `innerHTML`.
- IDs nos caminhos só por `segmento()` / `caminhos`. Nada de dados sensíveis na query string.
- Os erros nunca mostram detalhes técnicos (código HTTP, corpo de um 5xx, ID de correlação).
- O estado nunca depende só da cor: as etiquetas têm sempre texto.
