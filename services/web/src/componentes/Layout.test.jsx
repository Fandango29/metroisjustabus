import { describe, expect, it } from 'vitest'
import { screen, within } from '@testing-library/react'
import { falha, ok, simularApi } from '../testes/api.js'
import { renderNaRota } from '../testes/render.jsx'
import { passageiro, sessaoFalsa, soStaff, staff } from '../testes/sessao.js'

const conta = () => screen.getByRole('group', { name: 'Conta' })

describe('layout comum', () => {
  it('tem a ligação para saltar a navegação, a navegação principal, o conteúdo e o rodapé', () => {
    renderNaRota('/')

    const saltar = screen.getByRole('link', { name: 'Saltar para o conteúdo' })
    expect(saltar).toHaveAttribute('href', '#conteudo')
    expect(screen.getByRole('main')).toHaveAttribute('id', 'conteudo')
    const navegacao = screen.getByRole('navigation', { name: 'Navegação principal' })
    expect(within(navegacao).getByRole('link', { name: 'Linhas' })).toHaveAttribute(
      'href',
      '/linhas',
    )
    expect(within(navegacao).getByRole('link', { name: 'Perturbações' })).toHaveAttribute(
      'href',
      '/perturbacoes',
    )
    expect(screen.getByRole('contentinfo')).toHaveTextContent('hora de Lisboa')
  })

  it('marca a página atual na navegação', async () => {
    simularApi({ '/api/core/linhas': ok([]) })
    renderNaRota('/linhas')

    const navegacao = screen.getByRole('navigation', { name: 'Navegação principal' })
    expect(within(navegacao).getByRole('link', { name: 'Linhas' })).toHaveAttribute(
      'aria-current',
      'page',
    )
    expect(within(navegacao).getByRole('link', { name: 'Perturbações' })).not.toHaveAttribute(
      'aria-current',
    )
    await screen.findByText('Ainda não há linhas na rede.')
  })

  it('a navegação leva às páginas', async () => {
    simularApi({ '/api/core/linhas': ok([]) })
    const { utilizador } = renderNaRota('/')

    await utilizador.click(screen.getByRole('link', { name: 'Linhas' }))

    expect(await screen.findByRole('heading', { level: 1, name: 'Linhas' })).toBeVisible()
    await screen.findByText('Ainda não há linhas na rede.')
  })
})

describe('#61: ligações dos bilhetes no menu, coerentes com a sessão', () => {
  const navegacao = () => screen.getByRole('navigation', { name: 'Navegação principal' })

  it('visitante: "Bilhetes", sem "Os meus bilhetes"', () => {
    renderNaRota('/')

    expect(within(navegacao()).getByRole('link', { name: 'Bilhetes' })).toHaveAttribute(
      'href',
      '/bilhetes',
    )
    expect(
      within(navegacao()).queryByRole('link', { name: 'Os meus bilhetes' }),
    ).not.toBeInTheDocument()
  })

  it.each([
    ['passageiro', passageiro],
    ['staff que também é passageiro', staff],
  ])('%s: "Bilhetes" e "Os meus bilhetes"', (_nome, sessao) => {
    renderNaRota('/', { sessao: sessao() })

    expect(within(navegacao()).getByRole('link', { name: 'Bilhetes' })).toBeVisible()
    expect(within(navegacao()).getByRole('link', { name: 'Os meus bilhetes' })).toHaveAttribute(
      'href',
      '/meus-bilhetes',
    )
  })

  it('só staff: sem "Os meus bilhetes"', () => {
    renderNaRota('/', { sessao: soStaff() })

    expect(within(navegacao()).getByRole('link', { name: 'Bilhetes' })).toBeVisible()
    expect(
      within(navegacao()).queryByRole('link', { name: 'Os meus bilhetes' }),
    ).not.toBeInTheDocument()
  })

  it('quando a sessão acaba, "Os meus bilhetes" sai do menu', () => {
    const { sessao } = renderNaRota('/', { sessao: passageiro() })

    sessao.mudar({ estado: 'visitante' })

    expect(
      within(navegacao()).queryByRole('link', { name: 'Os meus bilhetes' }),
    ).not.toBeInTheDocument()
  })

  it('a página inicial liga aos bilhetes', () => {
    renderNaRota('/')

    expect(screen.getByRole('link', { name: 'Bilhetes e preços' })).toHaveAttribute(
      'href',
      '/bilhetes',
    )
  })
})

describe('página inicial e endereços desconhecidos', () => {
  it('a página inicial liga às consultas e não faz pedidos', () => {
    const api = simularApi({})
    renderNaRota('/')

    expect(screen.getByRole('heading', { level: 1, name: 'MetroIsJustABus' })).toBeVisible()
    expect(screen.getByRole('link', { name: 'Linhas, paragens e horários' })).toHaveAttribute(
      'href',
      '/linhas',
    )
    expect(api.fetch).not.toHaveBeenCalled()
  })

  it('um endereço desconhecido mostra "Página não encontrada"', () => {
    renderNaRota('/nao/existe')

    expect(screen.getByRole('heading', { level: 1, name: 'Página não encontrada' })).toBeVisible()
    expect(screen.getByRole('link', { name: 'Voltar à página inicial' })).toHaveAttribute(
      'href',
      '/',
    )
  })
})

describe('RF-50: conta no cabeçalho', () => {
  it('visitante: "Entrar" e "Criar conta", e as páginas públicas funcionam sem sessão (A-22)', async () => {
    const api = simularApi({ '/api/core/linhas': ok([{ id: 'L1', nome: 'Circular' }]) })
    const { sessao } = renderNaRota('/linhas')

    expect(within(conta()).getByRole('button', { name: 'Entrar' })).toBeVisible()
    expect(within(conta()).getByRole('button', { name: 'Criar conta' })).toBeVisible()
    expect(within(conta()).queryByRole('button', { name: 'Sair' })).not.toBeInTheDocument()
    expect(await screen.findByRole('link', { name: 'L1 Circular' })).toBeVisible()
    expect(sessao.iniciar).toHaveBeenCalled()
    expect(api.pedidos[0].cabecalhos).not.toHaveProperty('Authorization')
  })

  it('"Entrar" leva ao login do Keycloak (de volta a esta página)', async () => {
    const { utilizador, sessao } = renderNaRota('/')

    await utilizador.click(screen.getByRole('button', { name: 'Entrar' }))

    expect(sessao.entrar).toHaveBeenCalledOnce()
    // Sem destino: a sessão usa o endereço atual (e não o evento do clique)
    expect(sessao.entrar).toHaveBeenCalledWith(undefined)
    expect(sessao.criarConta).not.toHaveBeenCalled()
  })

  it('"Criar conta" leva ao registo do Keycloak', async () => {
    const { utilizador, sessao } = renderNaRota('/')

    await utilizador.click(screen.getByRole('button', { name: 'Criar conta' }))

    expect(sessao.criarConta).toHaveBeenCalledOnce()
    expect(sessao.entrar).not.toHaveBeenCalled()
  })

  it('com sessão: o nome e "Sair", sem "Entrar"', () => {
    renderNaRota('/', { sessao: passageiro('Ana Passageira') })

    expect(conta()).toHaveTextContent('Sessão iniciada como Ana Passageira')
    expect(within(conta()).getByRole('button', { name: 'Sair' })).toBeVisible()
    expect(within(conta()).queryByRole('button', { name: 'Entrar' })).not.toBeInTheDocument()
    expect(within(conta()).queryByRole('button', { name: 'Criar conta' })).not.toBeInTheDocument()
  })

  it('o nome do token entra como texto, nunca como HTML', () => {
    renderNaRota('/', { sessao: passageiro('<img src=x onerror=alert(1)>') })

    expect(conta()).toHaveTextContent('<img src=x onerror=alert(1)>')
    expect(conta().querySelector('img')).toBeNull()
  })

  it('"Sair" termina a sessão', async () => {
    const { utilizador, sessao } = renderNaRota('/', { sessao: passageiro() })

    await utilizador.click(screen.getByRole('button', { name: 'Sair' }))

    expect(sessao.sair).toHaveBeenCalledOnce()
  })

  it('com sessão, as páginas mandam o token aos serviços do site', async () => {
    const api = simularApi({ '/api/core/linhas': ok([]) })
    renderNaRota('/linhas', { sessao: passageiro() })

    await screen.findByText('Ainda não há linhas na rede.')

    expect(api.pedidos[0].cabecalhos.Authorization).toBe('Bearer token-da-ana')
  })

  it('quando a sessão acaba, volta ao estado de visitante sem erro', () => {
    const { sessao } = renderNaRota('/', { sessao: passageiro() })

    sessao.mudar({ estado: 'visitante' })

    expect(within(conta()).getByRole('button', { name: 'Entrar' })).toBeVisible()
    expect(conta()).not.toHaveTextContent('Ana Passageira')
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it.each([
    [{ estado: 'a_verificar' }, 'A verificar a sessão…'],
    [{ estado: 'a_sair' }, 'A sair…'],
    [{ estado: 'indisponivel', motivo: 'https' }, 'Entrar indisponível (é preciso HTTPS)'],
    [{ estado: 'indisponivel', motivo: 'servico' }, 'Entrar indisponível'],
  ])('%o: mostra "%s", sem botões', (estado, aviso) => {
    renderNaRota('/', { sessao: sessaoFalsa(estado) })

    expect(conta()).toHaveTextContent(aviso)
    expect(within(conta()).queryByRole('button')).not.toBeInTheDocument()
  })

  it('sem login disponível, as páginas públicas continuam a funcionar (A-22)', async () => {
    simularApi({ '/api/core/linhas': ok([]), '/api/core/perturbacoes': ok([]) })
    renderNaRota('/perturbacoes', { sessao: sessaoFalsa({ estado: 'indisponivel', motivo: 'https' }) })

    expect(await screen.findByRole('heading', { level: 1, name: 'Perturbações' })).toBeVisible()
    expect(await screen.findByText(/Não há perturbações/)).toBeVisible()
  })

  it('um 401 numa página pública com a sessão terminada mostra a mensagem, sem detalhes', async () => {
    simularApi({ '/api/core/linhas': falha(401) })
    renderNaRota('/linhas', { sessao: passageiro() })

    expect(await screen.findByRole('alert')).toHaveTextContent('A sessão terminou')
  })
})
