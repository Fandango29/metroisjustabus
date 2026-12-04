// Conjunto "sessao", passageiro (#89, RNF-19): só no portátil, com o Keycloak local.
// Credenciais em E2E_PASSAGEIRO_USER e E2E_PASSAGEIRO_PASSWORD.
import { expect, test } from '@playwright/test'
import { entrarEIrPara, verificarPagina } from './apoio.js'

const PERFIL = 'PASSAGEIRO'

test('comprar um bilhete Simples, os meus bilhetes e o detalhe com o QR', async ({ page }) => {
  await entrarEIrPara(page, '/bilhetes/comprar', PERFIL)
  await verificarPagina(page, { titulo: 'Comprar bilhete' })

  // A página abre com o tipo (?tipo=) já escolhido: o check() falha se o estado não mudar
  const simples = page.getByRole('radio', { name: /Simples/i })
  await simples.click()
  await expect(simples).toBeChecked()
  await page.locator('form[aria-label="Comprar bilhete"] button[type="submit"]').click()
  await expect(
    page.getByRole('heading', { name: /Bilhete comprado|Esta compra já tinha sido feita/ }),
  ).toBeVisible()
  await expect(page.locator('.estado-a-carregar')).toHaveCount(0)
  await verificarPagina(page, { titulo: 'Comprar bilhete' })

  await page.getByRole('link', { name: 'Ver o bilhete e o código' }).click()
  await expect(page).toHaveURL(/\/meus-bilhetes\/\d+$/)
  await expect(page.locator('svg[role="img"]')).toBeVisible()
  await expect(page.locator('code.codigo-bilhete')).toBeVisible()
  await verificarPagina(page)

  await page.getByRole('link', { name: 'Os meus bilhetes' }).first().click()
  await expect(page).toHaveURL(/\/meus-bilhetes$/)
  await expect(page.locator('main article.cartao').first()).toBeVisible()
  await verificarPagina(page, { titulo: 'Os meus bilhetes' })
})

test('subscrever uma linha e remover a subscrição', async ({ page }) => {
  await entrarEIrPara(page, '/linhas', PERFIL)
  await page.locator('main a[href^="/linhas/"]').first().click()
  await expect(page.getByRole('button', { name: 'Subscrever' })).toBeVisible()
  await verificarPagina(page)
  await page.getByRole('button', { name: 'Subscrever' }).click()
  await expect(page.getByText('Subscrita', { exact: true })).toBeVisible()

  await page.getByRole('button', { name: 'Menu', exact: true }).click()
  await page.getByRole('link', { name: 'As minhas subscrições' }).click()
  await expect(page).toHaveURL(/\/subscricoes$/)
  await verificarPagina(page, { titulo: 'As minhas subscrições' })

  const remover = page.getByRole('button', { name: /^Remover a subscrição/ })
  const antes = await remover.count()
  expect(antes).toBeGreaterThan(0)
  await remover.first().click()
  await expect(remover).toHaveCount(antes - 1)
})

test('preferências', async ({ page }) => {
  await entrarEIrPara(page, '/subscricoes', PERFIL)
  await verificarPagina(page, { titulo: 'As minhas subscrições' })
  await page.locator('form.formulario-preferencias button[type="submit"]').click()
  await expect(page.getByText('Preferências guardadas.')).toBeVisible()
  await verificarPagina(page, { titulo: 'As minhas subscrições' })
})

test('notificações', async ({ page }) => {
  await entrarEIrPara(page, '/notificacoes', PERFIL)
  await verificarPagina(page, { titulo: 'Notificações' })
})
