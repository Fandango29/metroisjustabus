import { env } from 'node:process'
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Core para onde o npm run dev encaminha /api/core/ (o Core local, por omissão)
const CORE_URL = env.CORE_URL ?? 'http://localhost:8000'

export default defineConfig({
  plugins: [react()],
  // Em npm run dev, a Web App chama /api/core/... no próprio endereço (sem CORS) e o Vite
  // encaminha para o Core sem o prefixo: /api/core/linhas chega como /linhas. Na metro-dev
  // faz o mesmo o nginx do contentor, e na produção o nginx da frente.
  server: {
    proxy: {
      '/api/core/': {
        target: CORE_URL,
        changeOrigin: true,
        rewrite: (caminho) => caminho.replace(/^\/api\/core/, ''),
      },
    },
  },
  test: {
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
