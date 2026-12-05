import { describe, expect, it } from 'vitest'
import { screen, within } from '@testing-library/react'
import { ok, simularApi } from '../testes/api.js'
import { renderNaRota } from '../testes/render.jsx'

const URL = '/api/core/paragens'
const PARAGENS = [
  { id: 'P01', nome: 'Estação Central' },
  { id: 'P02', nome: 'Praça da República' },
]

describe('RF-07: lista e pesquisa de paragens', () => {
  it('sem pesquisa mostra todas as paragens, cada uma com ligação à sua página', async () => {
    const api = simularApi({ [URL]: ok(PARAGENS) })
    renderNaRota('/paragens')

    const lista = await within(screen.getByRole('main')).findByRole('list')
    const ligacoes = within(lista).getAllByRole('link')
    expect(ligacoes.map((l) => l.textContent)).toEqual(['Estação Central', 'Praça da República'])
    expect(ligacoes[1]).toHaveAttribute('href', '/paragens/P02')
    expect(api.urls()).toEqual([URL])
  })

  it('pesquisar põe o texto no URL e no pedido (codificado), e mostra o resultado', async () => {
    const api = simularApi({
      [URL]: ok(PARAGENS),
      [URL + '?q=pra%C3%A7a+%25']: ok([PARAGENS[1]]),
    })
    const { utilizador } = renderNaRota('/paragens')
    await screen.findByText('Estação Central')

    await utilizador.type(screen.getByLabelText('Pesquisar paragens por nome'), '  praça %  ')
    await utilizador.click(screen.getByRole('button', { name: 'Pesquisar' }))

    expect(await screen.findByRole('button', { name: 'Limpar' })).toBeVisible()
    expect(screen.queryByText('Estação Central')).not.toBeInTheDocument()
    expect(screen.getByText('Praça da República')).toBeVisible()
    expect(api.urls().at(-1)).toBe(URL + '?q=pra%C3%A7a+%25')
  })

  it('sem resultados mostra uma mensagem e "Limpar" volta à lista completa', async () => {
    simularApi({ [URL]: ok(PARAGENS), [URL + '?q=aeroporto']: ok([]) })
    const { utilizador } = renderNaRota('/paragens?q=aeroporto')

    expect(await screen.findByText('Nenhuma paragem com este nome.')).toBeVisible()
    expect(screen.getByLabelText('Pesquisar paragens por nome')).toHaveValue('aeroporto')

    await utilizador.click(screen.getByRole('button', { name: 'Limpar' }))

    expect(await screen.findByText('Estação Central')).toBeVisible()
    expect(screen.getByLabelText('Pesquisar paragens por nome')).toHaveValue('')
  })

  it('a caixa de pesquisa limita o texto a 60 caracteres', async () => {
    simularApi({ [URL]: ok(PARAGENS) })
    renderNaRota('/paragens')

    const caixa = await screen.findByRole('searchbox', { name: 'Pesquisar paragens por nome' })
    expect(caixa).toHaveAttribute('maxlength', '60')
  })
})
