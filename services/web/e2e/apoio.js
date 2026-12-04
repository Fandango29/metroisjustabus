// Auxiliares dos testes ponta a ponta (#89, RNF-19).
import { env } from 'node:process'
import { expect } from '@playwright/test'

/** O menu abre e fecha, com o botão "Fechar" e com o Esc. */
export async function verificarMenu(page) {
  const botao = page.getByRole('button', { name: 'Menu', exact: true })
  const painel = page.locator('dialog.menu-lateral')
  await botao.click()
  await expect(painel).toBeVisible()
  await page.getByRole('button', { name: 'Fechar', exact: true }).click()
  await expect(painel).toBeHidden()
  await botao.click()
  await expect(painel).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(painel).toBeHidden()
}

/** Sem deslocamento horizontal: o conteúdo cabe na largura do ecrã. */
export async function verificarSemDeslocamento(page) {
  const medidas = await page.evaluate(() => ({
    conteudo: document.documentElement.scrollWidth,
    ecra: window.innerWidth,
  }))
  expect(medidas.conteudo, 'largura do conteúdo').toBeLessThanOrEqual(medidas.ecra)
}

/** Verificação comum a todas as páginas: título, sem deslocamento horizontal e menu. */
export async function verificarPagina(page, { titulo } = {}) {
  const h1 = page.locator('main h1').first()
  await expect(h1).toBeVisible()
  if (titulo) await expect(h1).toHaveText(titulo)
  // Esperar que os pedidos acabem: o deslocamento mede-se com o conteúdo já desenhado
  await expect(page.locator('.estado-a-carregar')).toHaveCount(0)
  await verificarSemDeslocamento(page)
  await verificarMenu(page)
}

function variavel(nome) {
  const valor = env[nome]
  if (!valor) throw new Error(`Falta a variável de ambiente ${nome} (ver o README da Web App)`)
  return valor
}

// Página protegida de cada papel: abri-la obriga a passar pelo Keycloak, mesmo quando o
// caminho pedido depois é público (a página de uma linha, de uma viagem).
const PAGINA_DE_ENTRADA = {
  PASSAGEIRO: '/subscricoes',
  STAFF: '/gestao/rede',
}

/**
 * Faz o login no Keycloak e só depois vai para o caminho pedido (que pode ser público). As
 * credenciais vêm das variáveis de ambiente e nunca são escritas em lado nenhum.
 */
export async function entrarEIrPara(page, caminho, perfil) {
  const utilizador = variavel(`E2E_${perfil}_USER`)
  const password = variavel(`E2E_${perfil}_PASSWORD`)
  const entrada = PAGINA_DE_ENTRADA[perfil]
  if (!entrada) throw new Error(`Perfil desconhecido: ${perfil}`)

  await page.goto(entrada)
  await page.locator('#username').fill(utilizador)
  await page.locator('#password').fill(password)
  await page.locator('#kc-login').click()
  // Regresso com sessão: a página protegida desenha-se (a RotaProtegida deixa de redirecionar)
  await page.waitForURL((url) => url.pathname === entrada)
  await expect(page.locator('main h1').first()).toBeVisible()

  // O Keycloak já tem a sessão: o check-sso silencioso da página seguinte recupera-a
  if (caminho.split('?')[0] !== entrada) await page.goto(caminho)
}
