# Web App

SPA em React (Vite) com as páginas públicas da rede (#55): linhas, paragens, horários,
próximas passagens, viagens e perturbações. Também tem o login com o Keycloak (#29, RF-50):
entrar, criar conta e sair. E os bilhetes (#61): os tipos à venda (público), a compra e os
meus bilhetes (só para o passageiro). Não tem lógica de negócio: só chama as APIs dos
serviços.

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
Sem ele, as páginas públicas funcionam e o cabeçalho mostra "Entrar indisponível". Para os
bilhetes, ver [Testar a compra e os meus bilhetes no portátil](#testar-a-compra-e-os-meus-bilhetes-no-portátil).

Outros comandos: `npm run lint`, `npm test` e `npm run test:cobertura`. A pipeline corre os
dois últimos no contentor de testes (`docker build --target teste`). Dependências novas entram
com a versão exata, e o `package-lock.json` gera-se no contentor `node:24.22.3-alpine`.

## Como os pedidos chegam aos serviços (sem CORS)

A Web App chama sempre caminhos relativos, no mesmo endereço do site
(`/api/core/linhas`, `/api/bilhetes/tipos-bilhete`, ...). Os serviços não têm CORS. Quem
encaminha depende do ambiente, e o prefixo é sempre tirado (`/api/core/linhas` chega ao Core
como `/linhas`, `/api/bilhetes/bilhetes/meus` chega ao Bilhetes como `/bilhetes/meus`):

| Ambiente | Quem encaminha `/api/core/` e `/api/bilhetes/` | Onde |
| --- | --- | --- |
| Portátil (`npm run dev`) | proxy do Vite → `CORE_URL` (por omissão `http://localhost:8000`) e `BILHETES_URL` (por omissão `http://localhost:8001`) | `vite.config.js` |
| metro-dev (contentor, porta 8003) | nginx do contentor → `core:8000` e `bilhetes:8000` na rede do compose | `nginx.conf` |
| Produção | nginx da frente → `core` e `bilhetes` (o contentor da Web App só recebe o resto) | `deploy/prod/nginx/rotas.conf` |

O nginx do contentor resolve o `core` e o `bilhetes` em cada pedido pelo DNS do Docker:
arranca sem eles, e um serviço em baixo dá 502 só nas suas rotas.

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
// rotas.jsx (as do passageiro já existem, #61; a do staff é um exemplo)
<Route element={<RotaProtegida papel="passageiro" />}>
  <Route path="meus-bilhetes" element={<MeusBilhetes />} />
</Route>
<Route element={<RotaProtegida papel="staff" />}>
  <Route path="backoffice/perturbacoes" element={<GerirPerturbacoes />} />
</Route>
```

Sem sessão, a `RotaProtegida` leva ao login e volta à mesma página. Sem o papel, mostra "Sem
permissão". Dentro de um componente, `useSessao()` (de `autenticacao/contexto.js`) dá
`estado`, `nome`, `papeis`, `temPapel(papel)`, `entrar()`, `criarConta()` e `sair()`. Nos
testes, `renderNaRota(caminho, { sessao: passageiro() })`, com as sessões simuladas de
`testes/sessao.js` (por omissão, um visitante; `soStaff()` é uma conta sem o papel
`passageiro`).

## Bilhetes (#61)

| Caminho | Acesso | O quê |
| --- | --- | --- |
| `/bilhetes` | público | RF-20: tipos à venda, com o preço em euros, as viagens, a validade e as condições |
| `/bilhetes/comprar?tipo=<id>` | passageiro | RF-22, RF-23: escolher o tipo e confirmar (pagamento simulado, A-10) |
| `/meus-bilhetes` | passageiro | RF-24, RF-25: lista com o estado, as viagens restantes, a validade e o preço pago |
| `/meus-bilhetes/<id>` | passageiro | RF-26: o mesmo, com o código em texto e em QR |

No menu lateral, "Bilhetes e preços" aparece sempre e "Os meus bilhetes" só com o papel
`passageiro`. Os pedidos estão em `src/api/bilhetes.js`.

- **Preços:** em cêntimos inteiros, até ao ecrã. O `utils/bilhetes.js` monta o valor em texto
  (`"1.50"`) e formata-o em pt-PT (`1,50 €`): nunca passa por um `float`.
- **Horas:** a validade vem do Bilhetes em hora de Lisboa (`+00:00`/`+01:00`) e lê-se do texto,
  sem converter para o fuso do browser. Um passe ainda não validado mostra "A partir da 1.ª
  validação". O estado vem calculado pelo Bilhetes e mostra-se com texto e símbolo.
- **Chave de idempotência (RF-23):** uma por tentativa de compra, gerada no primeiro clique com
  o `crypto.randomUUID` (a compra só existe com sessão, e a sessão só em contexto seguro) e
  guardada só num `ref` (nunca no storage nem no URL). Depois de uma falha de rede, do tempo
  limite ou de um 5xx, a compra pode ter sido feita: "Tentar de novo" repete com a **mesma**
  chave, e o Bilhetes devolve o mesmo bilhete (200) em vez de comprar outro. Depois de uma
  resposta certa (201, 200, 402, 404, 409) ou ao mudar de tipo, a próxima compra usa uma chave
  nova (`chaveContinuaDepoisDe` em `api/bilhetes.js`). O botão fica desativado enquanto o
  pedido corre, com uma guarda síncrona contra o duplo clique. A repetição automática depois de
  um 401 (token renovado) leva a mesma chave.
- **Respostas da compra:** 201 "Bilhete comprado"; 200 "Esta compra já tinha sido feita" (o
  mesmo bilhete, sem cobrar outra vez); 402 pagamento recusado, pode tentar de novo; 409 tipo
  desativado ou pedido já usado (recarrega os tipos); 404 tipo inexistente. Os outros erros
  pelas mensagens comuns, sem detalhes técnicos. A Web App nunca manda o
  `simular_falha_pagamento`.
- **Código (RF-26):** é a credencial do bilhete (A-11). Só aparece no corpo do detalhe, em
  texto e num QR gerado no browser pelo `qrcode-generator` (versão exata, sem dependências nem
  rede) e desenhado pelo React em SVG (`componentes/CodigoQR.jsx`, sem `innerHTML` nem data
  URLs). Nunca na lista, no título, num caminho ou query (o detalhe abre-se pelo ID), no `state`
  do router (o browser guarda-o no histórico), no `localStorage`/`sessionStorage` nem em logs.
  Com sessão, os pedidos usam `cache: 'no-store'`, para as respostas não ficarem na cache HTTP.

### Testar a compra e os meus bilhetes no portátil

O login só funciona em contexto seguro (`localhost` ou HTTPS), por isso este teste faz-se no
portátil, como o do login (#29), e não na metro-dev. Precisa do Keycloak local, do Core e do
Bilhetes locais em memória e do `npm run dev`. Tudo em `127.0.0.1`/`localhost`.

1. **Keycloak local**, como em
   [Testar o login no portátil](../../deploy/dev/keycloak/README.md#testar-o-login-da-web-app-no-portátil)
   (passo 1). A conta de passageiro cria-se pelo "Criar conta" (ou `passageiro@teste.local`,
   com o script de utilizadores de teste).
2. **Core** em memória na porta 8000, como em
   [Correr localmente](#correr-localmente-npm-run-dev-com-o-core-local).
3. **Bilhetes** em memória (sem `DATABASE_URL`: os quatro tipos de `app/dados.py`, sem relay
   nem broker), na raiz do repositório:

   ```bash
   docker build --target final -t bilhetes-local services/bilhetes
   docker run --rm -p 127.0.0.1:8001:8000 \
     --add-host=host.docker.internal:host-gateway \
     -e KEYCLOAK_ISSUER=http://localhost:8080/realms/metroisjustabus \
     -e KEYCLOAK_JWKS_URL=http://host.docker.internal:8080/realms/metroisjustabus/protocol/openid-connect/certs \
     bilhetes-local
   ```

   - `KEYCLOAK_ISSUER` tem de ser igual ao `iss` dos tokens. O Keycloak de dev (`start-dev`,
     sem hostname fixo) põe no `iss` o host por onde o browser entrou, `localhost:8080`.
   - `KEYCLOAK_JWKS_URL` é de onde o Bilhetes lê as chaves, de dentro do contentor (onde
     `localhost` é o próprio contentor). O Keycloak do compose de dev publica a porta 8080 no
     host, e o contentor chega ao host por `host.docker.internal`: o Docker Desktop já tem
     esse nome, e o `--add-host=…:host-gateway` dá-o também no Docker Engine em Linux.
   - O `app/autenticacao.py` não tem valores por omissão: sem estas duas variáveis, as rotas do
     passageiro dão 503 (as públicas funcionam).
   - Sem `PAGAMENTO_PERMITIR_FALHA_SIMULADA`: a Web App nunca pede a falha simulada.
   - Se a porta 8001 estiver ocupada (p. ex. pelo Bilhetes do ambiente de dev completo),
     publicar noutra (`-p 127.0.0.1:18001:8000`) e arrancar a Web App com
     `BILHETES_URL=http://localhost:18001 npm run dev`.
4. **Web App:** em `services/web`, `npm ci` e `npm run dev`; abrir **`http://localhost:5173`**.
5. Verificar, com as ferramentas do browser abertas:
   - **Tipos sem sessão:** "Bilhetes" mostra os quatro tipos, com os preços em euros (`1,50 €`,
     `4,50 €`, `12,00 €`, `40,00 €`), as viagens, a validade e as condições. Não há
     "Os meus bilhetes" no menu.
   - **Comprar sem sessão:** "Comprar" num tipo leva ao login do Keycloak e volta à compra desse
     tipo, já com sessão.
   - **Compra:** "Confirmar compra" mostra "Bilhete comprado". No separador Rede, o
     `POST /api/bilhetes/bilhetes` leva `Authorization: Bearer …` e `Idempotency-Key: <UUID>`, e
     o corpo é só `{"tipo_id": "…"}`.
   - **Repetição com a mesma chave:** em Rede, pôr "Offline" e confirmar uma compra: aparece
     "Não foi possível confirmar a compra" e o botão "Tentar de novo". Voltar a "Sem limitação"
     e carregar em "Tentar de novo": "Bilhete comprado". Os dois `POST` têm o **mesmo**
     `Idempotency-Key` e só há um bilhete novo em "Os meus bilhetes". (Offline, o pedido nem sai
     do browser, por isso aqui a resposta é um 201. O caso em que o primeiro pedido chegou e a
     repetição dá 200, "Esta compra já tinha sido feita", está coberto pelos testes do
     `Comprar.test.jsx`.)
   - **Compra nova:** "Comprar outro bilhete" e confirmar: o `Idempotency-Key` é outro.
   - **Os meus bilhetes:** cada bilhete com o estado em texto e símbolo, as viagens restantes, a
     validade em hora de Lisboa ("A partir da 1.ª validação" num passe) e o preço pago, sem o
     código.
   - **Detalhe:** "Ver o bilhete e o código" mostra o código em texto e o QR (pode ler-se com a
     câmara de um telemóvel: dá o mesmo texto).
   - **O código não sai da página:** a barra de endereço tem só `/meus-bilhetes/<id>`; nenhum URL
     do separador Rede tem o código (só o corpo das respostas); em Application/Storage, o
     `localStorage` e o `sessionStorage` não o têm (nem tokens).
   - **360 px:** no modo de dispositivo, com 360 px de largura, as páginas não têm deslocamento
     horizontal e o código parte-se em linhas.
   - **Staff sem passageiro** (uma conta só com o papel `staff`): sem "Os meus bilhetes" no menu,
     sem "Comprar" nos tipos, e `/meus-bilhetes` mostra "Sem permissão".

## Tema e menu (#70)

- **Cores e medidas:** só em `src/estilos/tema.css` (variáveis em `:root`: verde-mar
  `--cor-primaria`, âmbar `--cor-destaque` para o botão da ação principal, fundos, texto,
  sucesso/aviso/erro/neutro, cantos de 10px nos cartões e 8px nos botões e campos). O
  `src/estilos/app.css` usa só essas variáveis. A exceção é o QR, sempre preto sobre branco
  (os leitores precisam do contraste máximo). O `estilos.test.js` falha se aparecer uma cor
  literal fora do QR ou uma variável que o tema não define.
- **Cartões:** `.cartao` (dentro de `.lista-cartoes`, uma grelha que passa a 1 coluna no
  telemóvel), e o mesmo aspeto em `.viagem`, `.perturbacao`, `.lista-ligacoes a` e `.estado`.
  Botão da ação principal `.botao` (âmbar); as outras ações `.botao botao-secundario`.
  Mensagens: `.estado estado-erro` e `.estado estado-aviso`.
- **Pastilhas de estado:** as cores são só reforço; o estado lê-se sempre pelo texto e pelo
  símbolo (`componentes/Etiquetas.jsx`).
- **Menu lateral** (`componentes/MenuLateral.jsx`): o botão "Menu" do cabeçalho abre um
  `<dialog>` com `showModal()` (foco preso no painel, Esc fecha). Fecha também com "Fechar",
  com um clique no fundo e ao escolher uma página; o foco volta ao "Menu". A animação (180 ms)
  desliga-se com "reduzir movimento"; a 360 px, o painel ocupa no máximo 85% da largura.
- **Entradas do menu:** só em `src/navegacao.js`, por grupos (Viajar, Bilhetes, Gestão, Conta).
  Uma entrada com `papel` só aparece a quem o tem, e um grupo sem entradas não aparece (a
  Gestão, para quem não é staff). É só conforto: a `RotaProtegida` e os serviços
  continuam a verificar. Os testes confirmam que cada entrada é uma rota de `rotas.jsx`.
- **Testes:** o jsdom não tem `showModal()`; o `setupTests.js` tem um substituto mínimo (abre,
  fecha, Esc). O foco preso, a animação e o aspeto verificam-se no browser.

## Atividade de validação (#88, RF-35)

- `/gestao/validacoes` (`RotaProtegida papel="staff"`, grupo Gestão do menu): `GET /api/bilhetes/validacoes` por `api/bilhetes.js`, com os filtros `bilhete_id`, `linha_id`, `viagem_id`, `desde` e `ate`, `limite` 50 e `pagina`.
- Os filtros ficam no URL (os `datetime-local` como escritos, em hora de Lisboa) e o "Procurar" aplica-os; o pedido leva-os em ISO com o offset de Lisboa (`instanteDeLisboa`). O `ate` é exclusivo.
- Uma só tabela, que a 360 px passa a cartões (CSS). Nunca mostra o código do bilhete: a API não o devolve.

## Gerir perturbações (#161, RF-10, RF-11)

- `/gestao/perturbacoes` (`RotaProtegida papel="staff"`, grupo Gestão do menu): registar, alterar e encerrar. Escritas em `api/gestao.js` (`POST /perturbacoes`, `PATCH /perturbacoes/{id}`, `POST /perturbacoes/{id}/encerrar`); o 409 mostra a frase do Core.
- O elemento do âmbito escolhe-se numa lista: linhas, paragens ativas ou viagens ativas agrupadas por linha (um `GET /gestao/viagens` por linha, só com o âmbito viagem). As paragens não servidas são só as do âmbito.
- Alterar envia só os campos que mudaram (`utils/perturbacaoFormulario.js`); `null` limpa o fim previsto, o atraso (ao deixar de ser atraso) e o elemento (âmbito período). Datas em hora de Lisboa.
- Encerrar pede confirmação na própria página.
- Duas listas: "Ativas e planeadas" (RF-12) e "Por encerrar (fim previsto já passou)". A segunda tira as não encerradas do histórico (RF-14), percorrendo todas as páginas (100 por pedido), porque o Core não tem um filtro para elas: com um histórico grande, são vários pedidos. As desta lista só se encerram (não há "Alterar").

## Testes ponta a ponta (#89, RNF-19)

Playwright (`@playwright/test`, versão exata) em `e2e/`, com dois projetos: **telemovel**
(360×640, o ecrã do RNF-19) e **computador** (1280×800). Cada página passa pela mesma
verificação (`e2e/apoio.js`): o título `h1` visível, sem deslocamento horizontal
(`scrollWidth <= innerWidth`) e o menu a abrir e a fechar (botão "Fechar" e Esc). Sem trace,
vídeo nem capturas, para a password nunca ir parar a um relatório.

| Conjunto | Ficheiros | Onde corre | Comando |
| --- | --- | --- | --- |
| `publico` (sem login) | `e2e/publico.spec.js` | CI (job "Testes ponta a ponta em dev", depois do deploy, só na `main` e no serviço web) e no portátil | `npm run e2e:publico` |
| `sessao` (com login) | `e2e/sessao-passageiro.spec.js`, `e2e/sessao-staff.spec.js` | só no portátil | `npm run e2e:sessao` |

- **`publico`:** início, linhas, uma linha (paragens e horários), uma paragem, uma viagem,
  perturbações e tipos de bilhete. Navega pelos links, sem IDs fixos. No CI corre num contentor
  da imagem oficial do Playwright (`mcr.microsoft.com/playwright:v1.65.2-noble`, a mesma versão
  do `package.json`), com `--network host`, sem o socket do Docker, contra
  `E2E_URL=http://localhost:8003` (a Web App da metro-dev). No portátil, o `E2E_URL` por omissão
  é `http://localhost:5173` (`npm run dev` com o Core a correr).
- **`sessao`:** passageiro (comprar um bilhete Simples, os meus bilhetes e o detalhe com o QR,
  subscrever e remover, preferências, notificações) e staff (atividade de validação, gestão da
  rede, ocupação de uma viagem). **Não corre no CI** porque o login exige HTTPS ou `localhost`
  (Web Crypto do PKCE) e a metro-dev é HTTP por IP. Corre contra o `npm run dev` e o Keycloak
  local, com os serviços locais (Core, Bilhetes e Notificações) e dois utilizadores de teste
  (um com o papel `passageiro`, outro com `staff`).
  Escreve dados: compra um bilhete, cria uma subscrição (e remove-a) e **cria uma paragem de
  teste** com um ID aleatório (nada se apaga na rede, A-15): só em bases locais.

Variáveis do conjunto `sessao` (nunca no repositório; só no terminal de quem corre):

| Variável | O quê |
| --- | --- |
| `E2E_PASSAGEIRO_USER`, `E2E_PASSAGEIRO_PASSWORD` | conta de teste com o papel `passageiro` |
| `E2E_STAFF_USER`, `E2E_STAFF_PASSWORD` | conta de teste com o papel `staff` |
| `E2E_URL` | opcional: endereço da Web App (por omissão `http://localhost:5173`) |

Primeira vez no portátil: `npm ci` e `npx playwright install chromium`. Depois, com o
`npm run dev` a correr (e, no `sessao`, o Keycloak local):

```bash
npm run e2e:publico
E2E_PASSAGEIRO_USER=... E2E_PASSAGEIRO_PASSWORD=... E2E_STAFF_USER=... E2E_STAFF_PASSWORD=... npm run e2e:sessao
```

(Em PowerShell, `$env:E2E_STAFF_USER = '...'`; para a password, `read -s` ou `Read-Host
-AsSecureString`, nunca na linha de comandos.) Sem uma variável, o teste falha a dizer qual
falta. O Vitest ignora a pasta `e2e/`. Acrescentar uma página: um teste novo no ficheiro do
conjunto, com `verificarPagina`.

## Estrutura

```
src/
  main.jsx                cria a sessão do Keycloak e liga-a ao cliente da API; importa os estilos
  App.jsx, rotas.jsx      sessão, router (react-router) e a lista de rotas: uma página nova entra em rotas.jsx
  navegacao.js            entradas do menu lateral, por grupo e por papel (#70)
  estilos/                tema.css (as variáveis, o único sítio com cores) e app.css (#70)
  api/cliente.js          o único sítio que chama o fetch (pedirJson e enviarJson): erros, tempo limite,
                          X-Correlation-ID, Authorization
  api/core.js             consultas ao Core; os IDs entram no caminho só por segmento()
  api/bilhetes.js         tipos, compra (Idempotency-Key), os meus bilhetes e um bilhete (#61)
  autenticacao/           login (RF-50): /config.json, sessão do Keycloak (o único sítio com o
                          keycloak-js), ProvedorSessao/useSessao e RotaProtegida
  utils/caminhos.js       links das páginas (IDs com encodeURIComponent)
  utils/horas.js          datas e horas em hora de Lisboa (sem converter para o fuso do browser)
  utils/bilhetes.js       preços em euros (sem float), viagens e validade dos bilhetes
  utils/qr.js             módulos do QR do código (qrcode-generator)
  hooks/usePedido.js      faz um pedido, cancela-o quando a página muda e dá "tentar de novo"
  componentes/            Layout (cabeçalho e Conta), MenuLateral, Estados (a carregar, vazio, erro),
                          etiquetas de estado, ResumoBilhete e CodigoQR
  paginas/                uma página por rota, cada uma com o seu teste
  testes/                 API e sessão simuladas (sem rede), render numa rota e dados de exemplo
public/silent-check-sso.* fim do check-sso silencioso (iframe), sem scripts inline
```

### Acrescentar uma página

1. Criar `src/paginas/<Pagina>.jsx` e o teste `<Pagina>.test.jsx` (caminho feliz, vazio, erro e
   404/422, com `simularApi` e `renderNaRota`).
2. Acrescentar a rota em `src/rotas.jsx` e o caminho em `src/utils/caminhos.js`. Se a página for
   para o menu, acrescentá-la também ao grupo certo de `src/navegacao.js` (com `papel`, se só
   for para um papel; sem parâmetros no caminho).
3. Fazer os pedidos com `usePedido` e mostrá-los com `ResultadoPedido`, que trata do "a
   carregar", do vazio e dos erros.
4. Usar as classes e as variáveis que já existem (`.cartao`, `.botao`, `var(--…)`); uma cor nova
   entra primeiro em `src/estilos/tema.css`.

### Chamar outro serviço (p. ex. Notificações)

Como o Bilhetes (#61):

1. Criar `src/api/<serviço>.js` com `pedirJson('/api/<serviço>/...')` (GET) ou
   `enviarJson(...)` (POST, devolve `{estado, dados}`). Com sessão, o `Authorization` já vai
   sozinho (não se passa no parâmetro `cabecalhos`). As páginas que precisam dele ficam dentro
   de uma `RotaProtegida`.
2. Acrescentar o proxy de `/api/<serviço>/` no `vite.config.js` (com uma variável
   `<SERVIÇO>_URL`) e no `nginx.conf` (um `map` e um `location` com o destino numa variável),
   como os do Core e do Bilhetes. Na produção, o nginx da frente já encaminha os três.

### Regras

- Texto que vem das APIs (p. ex. a descrição de uma perturbação) entra sempre como texto no
  JSX. Nunca `dangerouslySetInnerHTML` nem `innerHTML`.
- IDs nos caminhos só por `segmento()` / `caminhos`. Nada de dados sensíveis na query string.
- Os erros nunca mostram detalhes técnicos (código HTTP, corpo de um 5xx, ID de correlação).
- O estado nunca depende só da cor: as etiquetas têm sempre texto.
