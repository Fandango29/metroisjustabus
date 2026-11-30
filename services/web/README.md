# Web App

SPA em React (Vite) com as páginas públicas da rede (#55): linhas, paragens, horários,
próximas passagens, viagens e perturbações. Não tem lógica de negócio: só chama as APIs dos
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

3. Abrir `http://localhost:5173`.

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

## Estrutura

```
src/
  App.jsx, rotas.jsx      router (react-router) e a lista de rotas: uma página nova entra em rotas.jsx
  api/cliente.js          o único sítio que chama o fetch: erros, tempo limite, X-Correlation-ID
  api/core.js             consultas ao Core; os IDs entram no caminho só por segmento()
  utils/caminhos.js       links das páginas (IDs com encodeURIComponent)
  utils/horas.js          datas e horas em hora de Lisboa (sem converter para o fuso do browser)
  hooks/usePedido.js      faz um pedido, cancela-o quando a página muda e dá "tentar de novo"
  componentes/            Layout (navegação), Estados (a carregar, vazio, erro), etiquetas de estado
  paginas/                uma página por rota, cada uma com o seu teste
  testes/                 API simulada (sem rede), render numa rota e dados de exemplo
```

### Acrescentar uma página

1. Criar `src/paginas/<Pagina>.jsx` e o teste `<Pagina>.test.jsx` (caminho feliz, vazio, erro e
   404/422, com `simularApi` e `renderNaRota`).
2. Acrescentar a rota em `src/rotas.jsx` e o caminho em `src/utils/caminhos.js`. Se a página for
   para o menu, acrescentá-la também à `NAVEGACAO` de `src/componentes/Layout.jsx`.
3. Fazer os pedidos com `usePedido` e mostrá-los com `ResultadoPedido`, que trata do "a
   carregar", do vazio e dos erros.

### Chamar outro serviço (p. ex. Bilhetes)

1. Criar `src/api/bilhetes.js` com `pedirJson('/api/bilhetes/...')`. Os cabeçalhos extra (o
   `Authorization`, quando houver login) passam no parâmetro `cabecalhos`.
2. Acrescentar o proxy de `/api/bilhetes/` no `vite.config.js` e no `nginx.conf`, como o do
   Core. Na produção, o nginx da frente já o encaminha.

### Regras

- Texto que vem das APIs (p. ex. a descrição de uma perturbação) entra sempre como texto no
  JSX. Nunca `dangerouslySetInnerHTML` nem `innerHTML`.
- IDs nos caminhos só por `segmento()` / `caminhos`. Nada de dados sensíveis na query string.
- Os erros nunca mostram detalhes técnicos (código HTTP, corpo de um 5xx, ID de correlação).
- O estado nunca depende só da cor: as etiquetas têm sempre texto.
