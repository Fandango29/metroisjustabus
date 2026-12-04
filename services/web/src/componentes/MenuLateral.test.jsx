// #70: menu lateral. No jsdom, o <dialog> usa o substituto de setupTests.js (abre, fecha e
// dispara os eventos); o foco preso e a página inerte são do browser e verificam-se à mão.
import { afterEach, describe, expect, it, vi } from 'vitest'
import { screen, waitFor, within } from '@testing-library/react'
import { ok, simularApi } from '../testes/api.js'
import { renderNaRota } from '../testes/render.jsx'
import { passageiro, soStaff, staff } from '../testes/sessao.js'

afterEach(() => {
  vi.restoreAllMocks()
})

const botaoMenu = () => screen.getByRole('button', { name: 'Menu' })
const painel = () => document.getElementById('menu-lateral')
const navegacao = () => screen.getByRole('navigation', { name: 'Navegação principal' })

async function abrirMenu(utilizador) {
  await utilizador.click(botaoMenu())
  return navegacao()
}

async function esperarFechado() {
  await waitFor(() => expect(painel()).not.toHaveAttribute('open'))
  expect(botaoMenu()).toHaveAttribute('aria-expanded', 'false')
  expect(botaoMenu()).toHaveFocus()
  expect(screen.queryByRole('navigation', { name: 'Navegação principal' })).not.toBeInTheDocument()
}

describe('#70: abrir e fechar o menu lateral', () => {
  it('o botão "Menu" diz se está aberto e que painel controla; fechado, o painel está vazio', () => {
    renderNaRota('/')

    expect(botaoMenu()).toHaveAttribute('aria-expanded', 'false')
    expect(botaoMenu()).toHaveAttribute('aria-controls', 'menu-lateral')
    expect(painel().tagName).toBe('DIALOG')
    expect(painel()).not.toHaveAttribute('open')
    expect(painel()).toBeEmptyDOMElement()
  })

  it('abre como modal (showModal) e mostra a navegação', async () => {
    const showModal = vi.spyOn(HTMLDialogElement.prototype, 'showModal')
    const { utilizador } = renderNaRota('/')

    const nav = await abrirMenu(utilizador)

    expect(showModal).toHaveBeenCalledOnce()
    expect(painel()).toHaveAttribute('open')
    expect(botaoMenu()).toHaveAttribute('aria-expanded', 'true')
    expect(within(painel()).getByRole('button', { name: 'Fechar' })).toBeVisible()
    expect(painel()).toContainElement(nav)
  })

  it('fecha com "Fechar", e o foco volta ao botão "Menu"', async () => {
    const { utilizador } = renderNaRota('/')
    await abrirMenu(utilizador)

    await utilizador.click(within(painel()).getByRole('button', { name: 'Fechar' }))

    await esperarFechado()
  })

  it('fecha com o Esc', async () => {
    const { utilizador } = renderNaRota('/')
    await abrirMenu(utilizador)

    await utilizador.keyboard('{Escape}')

    await esperarFechado()
  })

  it('fecha com um clique no fundo, mas não com um clique dentro do painel', async () => {
    const { utilizador } = renderNaRota('/')
    await abrirMenu(utilizador)

    await utilizador.click(within(painel()).getByRole('heading', { name: 'Viajar' }))
    expect(painel()).toHaveAttribute('open')

    // Um clique no fundo chega ao próprio <dialog>
    await utilizador.click(painel())

    await esperarFechado()
  })

  it('fecha ao escolher uma página, que abre', async () => {
    simularApi({ '/api/core/linhas': ok([]) })
    const { utilizador } = renderNaRota('/')
    const nav = await abrirMenu(utilizador)

    await utilizador.click(within(nav).getByRole('link', { name: 'Linhas, paragens e horários' }))

    expect(await screen.findByRole('heading', { level: 1, name: 'Linhas' })).toBeVisible()
    await esperarFechado()
    await screen.findByText('Ainda não há linhas na rede.')
  })

  it('fecha quando a página muda por outro caminho', async () => {
    simularApi({ '/api/core/linhas': ok([]), '/api/core/perturbacoes': ok([]) })
    const { utilizador } = renderNaRota('/')
    await abrirMenu(utilizador)

    // No browser o resto da página fica inerte; aqui simula um "Recuar"/"Avançar"
    await utilizador.click(screen.getByRole('link', { name: 'Perturbações ativas e planeadas' }))

    expect(await screen.findByRole('heading', { level: 1, name: 'Perturbações' })).toBeVisible()
    await esperarFechado()
    await screen.findByText(/Não há perturbações/)
  })

  it('volta a abrir depois de fechado', async () => {
    const { utilizador } = renderNaRota('/')
    await abrirMenu(utilizador)
    await utilizador.keyboard('{Escape}')
    await esperarFechado()

    await abrirMenu(utilizador)

    expect(painel()).toHaveAttribute('open')
    expect(botaoMenu()).toHaveAttribute('aria-expanded', 'true')
  })
})

describe('#70: entradas do menu', () => {
  it('grupos Viajar e Bilhetes com as páginas, sem Gestão', async () => {
    const { utilizador } = renderNaRota('/')
    const nav = await abrirMenu(utilizador)

    expect(within(nav).getByRole('heading', { name: 'Viajar' })).toBeVisible()
    expect(within(nav).getByRole('link', { name: 'Início' })).toHaveAttribute('href', '/')
    expect(within(nav).getByRole('link', { name: 'Perturbações' })).toHaveAttribute(
      'href',
      '/perturbacoes',
    )
    expect(within(nav).getByRole('heading', { name: 'Bilhetes' })).toBeVisible()
    expect(within(nav).queryByRole('heading', { name: 'Gestão' })).not.toBeInTheDocument()
  })

  it('marca a página atual na navegação', async () => {
    simularApi({ '/api/core/linhas': ok([]) })
    const { utilizador } = renderNaRota('/linhas')
    const nav = await abrirMenu(utilizador)

    expect(within(nav).getByRole('link', { name: 'Linhas, paragens e horários' })).toHaveAttribute(
      'aria-current',
      'page',
    )
    expect(within(nav).getByRole('link', { name: 'Perturbações' })).not.toHaveAttribute(
      'aria-current',
    )
    // O Início só fica marcado em "/", não em todas as páginas
    expect(within(nav).getByRole('link', { name: 'Início' })).not.toHaveAttribute('aria-current')
    await screen.findByText('Ainda não há linhas na rede.')
  })

  it('na página inicial, marca o Início', async () => {
    const { utilizador } = renderNaRota('/')
    const nav = await abrirMenu(utilizador)

    expect(within(nav).getByRole('link', { name: 'Início' })).toHaveAttribute('aria-current', 'page')
  })

  it('a navegação leva às páginas', async () => {
    simularApi({ '/api/core/linhas': ok([]) })
    const { utilizador } = renderNaRota('/')

    await utilizador.click(within(await abrirMenu(utilizador)).getByRole('link', { name: 'Linhas, paragens e horários' }))

    expect(await screen.findByRole('heading', { level: 1, name: 'Linhas' })).toBeVisible()
    await screen.findByText('Ainda não há linhas na rede.')
  })

  it('staff: o grupo Gestão com a atividade de validação', async () => {
    const { utilizador } = renderNaRota('/', { sessao: soStaff() })
    const nav = await abrirMenu(utilizador)

    expect(within(nav).getByRole('heading', { name: 'Gestão' })).toBeVisible()
    expect(within(nav).getByRole('link', { name: 'Atividade de validação' })).toHaveAttribute(
      'href',
      '/gestao/validacoes',
    )
  })
})

describe('#61: ligações dos bilhetes no menu, coerentes com a sessão', () => {
  it('visitante: "Bilhetes", sem "Os meus bilhetes"', async () => {
    const { utilizador } = renderNaRota('/')
    const nav = await abrirMenu(utilizador)

    expect(within(nav).getByRole('link', { name: 'Bilhetes e preços' })).toHaveAttribute(
      'href',
      '/bilhetes',
    )
    expect(within(nav).queryByRole('link', { name: 'Os meus bilhetes' })).not.toBeInTheDocument()
  })

  it.each([
    ['passageiro', passageiro],
    ['staff que também é passageiro', staff],
  ])('%s: "Bilhetes" e "Os meus bilhetes"', async (_nome, sessao) => {
    const { utilizador } = renderNaRota('/', { sessao: sessao() })
    const nav = await abrirMenu(utilizador)

    expect(within(nav).getByRole('link', { name: 'Bilhetes e preços' })).toBeVisible()
    expect(within(nav).getByRole('link', { name: 'Os meus bilhetes' })).toHaveAttribute(
      'href',
      '/meus-bilhetes',
    )
  })

  it('só staff: sem "Os meus bilhetes"', async () => {
    const { utilizador } = renderNaRota('/', { sessao: soStaff() })
    const nav = await abrirMenu(utilizador)

    expect(within(nav).getByRole('link', { name: 'Bilhetes e preços' })).toBeVisible()
    expect(within(nav).queryByRole('link', { name: 'Os meus bilhetes' })).not.toBeInTheDocument()
  })

  it('quando a sessão acaba, "Os meus bilhetes" sai do menu', async () => {
    const { utilizador, sessao } = renderNaRota('/', { sessao: passageiro() })
    await abrirMenu(utilizador)

    sessao.mudar({ estado: 'visitante' })

    expect(within(navegacao()).queryByRole('link', { name: 'Os meus bilhetes' })).not.toBeInTheDocument()
    expect(within(painel()).getByRole('button', { name: 'Entrar' })).toBeVisible()
  })
})

describe('#70, RF-50: grupo Conta no menu', () => {
  // Com o papel passageiro há também um "Conta" de páginas, dentro da navegação (#94)
  const conta = () =>
    within(painel())
      .getAllByRole('region', { name: 'Conta' })
      .find((regiao) => !regiao.closest('nav'))

  it('visitante: "Entrar" leva ao login (de volta a esta página) e fecha o menu', async () => {
    const { utilizador, sessao } = renderNaRota('/')
    await abrirMenu(utilizador)

    expect(within(conta()).getByRole('button', { name: 'Criar conta' })).toBeVisible()
    expect(within(conta()).queryByRole('button', { name: 'Sair' })).not.toBeInTheDocument()
    await utilizador.click(within(conta()).getByRole('button', { name: 'Entrar' }))

    expect(sessao.entrar).toHaveBeenCalledOnce()
    // Sem destino: a sessão usa o endereço atual (e não o evento do clique)
    expect(sessao.entrar).toHaveBeenCalledWith(undefined)
    await esperarFechado()
  })

  it('visitante: "Criar conta" leva ao registo', async () => {
    const { utilizador, sessao } = renderNaRota('/')
    await abrirMenu(utilizador)

    await utilizador.click(within(conta()).getByRole('button', { name: 'Criar conta' }))

    expect(sessao.criarConta).toHaveBeenCalledOnce()
    expect(sessao.entrar).not.toHaveBeenCalled()
  })

  it('com sessão: só "Sair", que termina a sessão', async () => {
    const { utilizador, sessao } = renderNaRota('/', { sessao: passageiro() })
    await abrirMenu(utilizador)

    expect(within(conta()).queryByRole('button', { name: 'Entrar' })).not.toBeInTheDocument()
    await utilizador.click(within(conta()).getByRole('button', { name: 'Sair' }))

    expect(sessao.sair).toHaveBeenCalledOnce()
  })

  it('a conta fica fora da "Navegação principal" (são ações, não páginas)', async () => {
    const { utilizador } = renderNaRota('/')
    const nav = await abrirMenu(utilizador)

    expect(nav).not.toContainElement(conta())
  })
})

describe('#94: entradas de página dentro do grupo Conta', () => {
  it.each([
    ['As minhas subscrições'],
    ['Notificações'],
  ])('clicar em "%s" vai para a página e fecha o menu', async (texto) => {
    simularApi({
      '/api/notificacoes/subscricoes': ok([]),
      '/api/notificacoes/preferencias': ok({ canais: ['app'], tipos_evento: ['perturbacao'] }),
      '/api/notificacoes/notificacoes': ok({ notificacoes: [], pagina: 1, limite: 20, tem_seguinte: false }),
    })
    const { utilizador } = renderNaRota('/', { sessao: passageiro() })
    const nav = await abrirMenu(utilizador)

    await utilizador.click(within(nav).getByRole('link', { name: texto }))

    // MemoryRouter: a rota muda-se vendo a página nova (o título da página)
    expect(await screen.findByRole('heading', { level: 1, name: texto })).toBeVisible()
    await esperarFechado()
  })
})
