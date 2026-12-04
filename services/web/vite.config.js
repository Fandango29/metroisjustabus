import { env } from 'node:process'
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Core para onde o npm run dev encaminha /api/core/ (o Core local, por omissão)
const CORE_URL = env.CORE_URL ?? 'http://localhost:8000'
// Bilhetes para onde o npm run dev encaminha /api/bilhetes/ (o Bilhetes local, por omissão)
const BILHETES_URL = env.BILHETES_URL ?? 'http://localhost:8001'
// Notificações para onde o npm run dev encaminha /api/notificacoes/ (o local, por omissão)
const NOTIFICACOES_URL = env.NOTIFICACOES_URL ?? 'http://localhost:8002'
// Keycloak do login (RF-50) em npm run dev: o local, por omissão
const KEYCLOAK_URL = env.KEYCLOAK_URL ?? 'http://localhost:8080'

// Em npm run dev (e vite preview), o /config.json que no contentor vem do nginx.conf. Não é um
// ficheiro de public/, para não ir parar ao dist/ e esconder o do nginx.
function configuracaoDoLogin() {
  const servir = (servidor) => {
    servidor.middlewares.use('/config.json', (_pedido, resposta) => {
      resposta.setHeader('Content-Type', 'application/json')
      resposta.setHeader('Cache-Control', 'no-store')
      resposta.end(
        JSON.stringify({ keycloak: { url: KEYCLOAK_URL, realm: 'metroisjustabus', cliente: 'web' } }),
      )
    })
  }
  return { name: 'configuracao-do-login', configureServer: servir, configurePreviewServer: servir }
}

export default defineConfig({
  plugins: [react(), configuracaoDoLogin()],
  // Em npm run dev, a Web App chama /api/<serviço>/... no próprio endereço (sem CORS) e o
  // Vite encaminha para o serviço sem o prefixo: /api/core/linhas chega ao Core como /linhas e
  // /api/bilhetes/tipos-bilhete chega ao Bilhetes como /tipos-bilhete. Na metro-dev faz o
  // mesmo o nginx do contentor, e na produção o nginx da frente.
  server: {
    proxy: {
      '/api/core/': {
        target: CORE_URL,
        changeOrigin: true,
        rewrite: (caminho) => caminho.replace(/^\/api\/core/, ''),
      },
      '/api/bilhetes/': {
        target: BILHETES_URL,
        changeOrigin: true,
        rewrite: (caminho) => caminho.replace(/^\/api\/bilhetes/, ''),
      },
      '/api/notificacoes/': {
        target: NOTIFICACOES_URL,
        changeOrigin: true,
        rewrite: (caminho) => caminho.replace(/^\/api\/notificacoes/, ''),
      },
    },
  },
  test: {
    // Os testes ponta a ponta (Playwright, #89) correm com o playwright test, não com o Vitest
    exclude: ['**/node_modules/**', 'e2e/**'],
    // Os testes de componentes correm num DOM simulado (jsdom), sem browser
    environment: 'jsdom',
    setupFiles: ['./src/setupTests.js'],
    // Cobertura (RNF-18): conta todo o src/, mesmo os ficheiros que nenhum teste importa
    coverage: {
      provider: 'v8',
      include: ['src/**/*.{js,jsx}'],
      reporter: ['text'],
      thresholds: { statements: 70, branches: 70, functions: 70, lines: 70 },
    },
  },
})
