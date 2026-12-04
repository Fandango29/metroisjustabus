// Conjunto "sessao", staff (#89, RNF-19): só no portátil, com o Keycloak local.
// Credenciais em E2E_STAFF_USER e E2E_STAFF_PASSWORD. A única escrita é uma paragem de teste
// com um ID aleatório; nada se apaga na rede (A-15), por isso fica na base local.
import { randomBytes } from 'node:crypto'
import { expect, test } from '@playwright/test'
import { entrarEIrPara, verificarPagina } from './apoio.js'

const PERFIL = 'STAFF'

test('atividade de validação', async ({ page }) => {
  await entrarEIrPara(page, '/gestao/validacoes', PERFIL)
  await verificarPagina(page, { titulo: 'Atividade de validação' })
})

test('gestão da rede: abrir e criar uma paragem de teste', async ({ page }) => {
  await entrarEIrPara(page, '/gestao/rede', PERFIL)
  await verificarPagina(page, { titulo: 'Gestão da rede' })

  const id = `e${randomBytes(4).toString('hex')}`
  await page.getByLabel('ID da nova paragem').fill(id)
  await page.getByLabel('Nome da nova paragem').fill(`Paragem de teste ${id}`)
  await page.getByRole('button', { name: 'Criar paragem' }).click()
  await expect(page.getByLabel(`Nome da paragem ${id}`)).toBeVisible()
  await verificarPagina(page, { titulo: 'Gestão da rede' })
})

test('ocupação de uma viagem', async ({ page }) => {
  await entrarEIrPara(page, '/linhas', PERFIL)
  await page.locator('main a[href^="/linhas/"]').first().click()
  const viagem = page.locator('a[href^="/viagens/"]').first()
  await expect(viagem, 'Nenhuma viagem no horário de hoje').toBeVisible()
  await viagem.click()
  await expect(page.getByRole('heading', { name: 'Ocupação' })).toBeVisible()
  await verificarPagina(page)
})
