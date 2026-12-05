import { describe, expect, it } from 'vitest'
import { screen, within } from '@testing-library/react'
import { emSequencia, falha, ok, semRede, simularApi } from '../testes/api.js'
import { renderNaRota } from '../testes/render.jsx'
import { LINHAS } from '../testes/dados.js'

const GENERICA = 'Não foi possível obter a informação. Tente de novo dentro de instantes.'
let api

describe('RF-01: lista de linhas', () => {
  it('mostra "a carregar" e depois as linhas, cada uma com ligação à sua página', async () => {
    api = simularApi({ '/api/core/linhas': ok(LINHAS) })
    renderNaRota('/linhas')

    expect(screen.getByRole('status')).toHaveTextContent('A carregar')
    const lista = await within(screen.getByRole('main')).findByRole('list')
    const ligacoes = within(lista).getAllByRole('link')
    expect(ligacoes.map((l) => l.textContent)).toEqual([
      'L1 Hospital - Universidade',
      'L2 Estação - Universidade',
    ])
    expect(ligacoes[0]).toHaveAttribute('href', '/linhas/L1')
    expect(api.urls()).toEqual(['/api/core/linhas'])
  })

  it('sem linhas mostra uma mensagem', async () => {
    api = simularApi({ '/api/core/linhas': ok([]) })
    renderNaRota('/linhas')

    expect(await screen.findByText('Ainda não há linhas na rede.')).toBeVisible()
  })

  it('erro do servidor: mensagem genérica, sem detalhes, e "Tentar de novo" volta a pedir', async () => {
    api = simularApi({
      '/api/core/linhas': emSequencia(
        falha(500, { detail: 'psycopg.OperationalError: ligação recusada' }),
        ok(LINHAS),
      ),
    })
    const { utilizador } = renderNaRota('/linhas')

    const alerta = await screen.findByRole('alert')
    expect(alerta).toHaveTextContent(GENERICA)
    expect(document.body).not.toHaveTextContent('psycopg')
    expect(document.body).not.toHaveTextContent('500')

    await utilizador.click(within(alerta).getByRole('button', { name: 'Tentar de novo' }))

    expect(await screen.findByRole('link', { name: 'L1 Hospital - Universidade' })).toBeVisible()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    expect(api.urls()).toEqual(['/api/core/linhas', '/api/core/linhas'])
  })

  it('falha de rede: mensagem genérica e "Tentar de novo"', async () => {
    api = simularApi({ '/api/core/linhas': semRede() })
    renderNaRota('/linhas')

    const alerta = await screen.findByRole('alert')
    expect(alerta).toHaveTextContent(GENERICA)
    expect(within(alerta).getByRole('button', { name: 'Tentar de novo' })).toBeVisible()
  })

  it('RF-07: pesquisar linhas por nome usa ?q= no URL e no pedido', async () => {
    const api = simularApi({
      '/api/core/linhas': ok(LINHAS),
      '/api/core/linhas?q=hospital': ok([LINHAS[0]]),
    })
    const { utilizador } = renderNaRota('/linhas')
    await screen.findByRole('link', { name: 'L2 Estação - Universidade' })

    await utilizador.type(screen.getByLabelText('Pesquisar linhas por nome'), 'hospital')
    await utilizador.click(screen.getByRole('button', { name: 'Pesquisar' }))

    expect(await screen.findByRole('button', { name: 'Limpar' })).toBeVisible()
    expect(screen.queryByRole('link', { name: 'L2 Estação - Universidade' })).not.toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'L1 Hospital - Universidade' })).toBeVisible()
    expect(api.urls()).toEqual(['/api/core/linhas', '/api/core/linhas?q=hospital'])
  })

  it('RF-07: pesquisa sem resultados mostra uma mensagem, não um erro', async () => {
    simularApi({ '/api/core/linhas?q=zzz': ok([]) })
    renderNaRota('/linhas?q=zzz')

    expect(await screen.findByText('Nenhuma linha com este nome.')).toBeVisible()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('o pedido leva o X-Correlation-ID', async () => {
    api = simularApi({ '/api/core/linhas': ok(LINHAS) })
    renderNaRota('/linhas')

    await screen.findByRole('link', { name: 'L1 Hospital - Universidade' })
    expect(api.pedidos[0].cabecalhos['X-Correlation-ID']).toMatch(/^[0-9a-f-]{36}$/)
  })
})
