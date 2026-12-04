// Configuração comum dos dois conjuntos de testes ponta a ponta (#89, RNF-19). Os dois
// projetos correm os mesmos testes: "telemovel" (360 px) e "computador" (1280 px).
// Sem trace, vídeo nem capturas: o login escreve a password na página do Keycloak e nada disso
// pode ir parar aos relatórios.
import { env } from 'node:process'
import { defineConfig } from '@playwright/test'

export function configurar({ testMatch, urlPorOmissao }) {
  return defineConfig({
    testDir: './e2e',
    testMatch,
    fullyParallel: false,
    workers: 1,
    retries: 0,
    reporter: [['list']],
    timeout: 30_000,
    expect: { timeout: 10_000 },
    use: {
      baseURL: env.E2E_URL ?? urlPorOmissao,
      locale: 'pt-PT',
      timezoneId: 'Europe/Lisbon',
      trace: 'off',
      video: 'off',
      screenshot: 'off',
    },
    projects: [
      { name: 'telemovel', use: { viewport: { width: 360, height: 640 }, hasTouch: true } },
      { name: 'computador', use: { viewport: { width: 1280, height: 800 } } },
    ],
  })
}
