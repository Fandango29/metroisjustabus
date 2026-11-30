import { describe, expect, it } from 'vitest'
import { screen, within } from '@testing-library/react'
import { ok, simularApi } from '../testes/api.js'
import { renderNaRota } from '../testes/render.jsx'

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
