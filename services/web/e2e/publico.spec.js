// Conjunto "publico" (#89, RNF-19): as páginas sem login, a 360 px e a 1280 px. Navega pelos
// links, sem depender de IDs fixos: precisa só de dados na rede (a metro-dev tem-nos).
import { expect, test } from '@playwright/test'
import { verificarPagina } from './apoio.js'

async function abrirPrimeiraLinha(page) {
  await page.goto('/linhas')
  const link = page.locator('main a[href^="/linhas/"]').first()
  await expect(link, 'Nenhuma linha na lista').toBeVisible()
  await link.click()
  await expect(page).toHaveURL(/\/linhas\/[^/?]+/)
  // A página pede as paragens e o horário em separado: esperar que ambos acabem de carregar
  await expect(page.getByRole('heading', { name: 'Paragens' })).toBeVisible()
  await expect(page.locator('.estado-a-carregar')).toHaveCount(0)
}

test('início', async ({ page }) => {
  await page.goto('/')
  await verificarPagina(page, { titulo: 'MetroIsJustABus' })
})

test('linhas', async ({ page }) => {
  await page.goto('/linhas')
  await verificarPagina(page, { titulo: 'Linhas' })
})

test('uma linha, com as paragens e os horários', async ({ page }) => {
  await abrirPrimeiraLinha(page)
  await expect(page.getByRole('heading', { name: 'Paragens' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Horário' })).toBeVisible()
  await verificarPagina(page)
})

test('uma paragem', async ({ page }) => {
  await abrirPrimeiraLinha(page)
  // Só a lista de paragens da linha: o horário também tem links /paragens/, mas dentro de
  // <details> fechados (invisíveis) e a aparecer noutro momento
  const paragem = page.locator('.lista-paragens a[href^="/paragens/"]').first()
  await expect(paragem, 'Nenhuma paragem na linha').toBeVisible()
  await paragem.click()
  await expect(page).toHaveURL(/\/paragens\/[^/?]+/)
  await verificarPagina(page)
})

test('uma viagem', async ({ page }) => {
  await abrirPrimeiraLinha(page)
  const viagem = page.locator('.lista-viagens a[href^="/viagens/"]').first()
  await expect(viagem, 'Nenhuma viagem no horário de hoje').toBeVisible()
  await viagem.click()
  await expect(page).toHaveURL(/\/viagens\/[^/?]+/)
  await verificarPagina(page)
})

test('perturbações', async ({ page }) => {
  await page.goto('/perturbacoes')
  await verificarPagina(page, { titulo: 'Perturbações' })
})

test('tipos de bilhete', async ({ page }) => {
  await page.goto('/bilhetes')
  await verificarPagina(page, { titulo: 'Bilhetes' })
})
