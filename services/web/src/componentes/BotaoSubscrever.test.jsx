import { describe, expect, it } from 'vitest'
import { screen, waitFor } from '@testing-library/react'
import { ok, simularApi } from '../testes/api.js'
import { HORARIO_L1 } from '../testes/dados.js'
import { renderNaRota } from '../testes/render.jsx'
import { passageiro, sessaoFalsa, soStaff } from '../testes/sessao.js'

const SUBS = '/api/notificacoes/subscricoes'
const LINHA = '/api/core/linhas/L1/paragens'

function respostas(subs) {
  return {
    [SUBS]: ok(subs),
    [LINHA]: ok([]),
    '/api/core/linhas': ok([{ id: 'L1', nome: 'Linha 1' }]),
    '/api/core/linhas/L1/horario': ok({ ...HORARIO_L1, viagens: [] }),
  }
}

describe('RF-52: botão Subscrever nas páginas', () => {
  it('o passageiro subscreve a linha e o botão passa a "Subscrita"', async () => {
    const api = simularApi(respostas([]))
    const original = api.fetch.getMockImplementation()
    api.fetch.mockImplementation(async (url, opcoes = {}) =>
      opcoes.method === 'POST'
        ? (api.pedidos.push({ url, metodo: 'POST', corpo: JSON.parse(opcoes.body) }),
          new Response('{}', { status: 201 }))
        : original(url, opcoes),
    )
    const { utilizador } = renderNaRota('/linhas/L1', { sessao: passageiro() })
    await utilizador.click(await screen.findByRole('button', { name: 'Subscrever' }))
    expect(await screen.findByText('Subscrita')).toBeVisible()
    expect(api.pedidos.find((p) => p.metodo === 'POST').corpo).toEqual({ tipo: 'linha', alvo_id: 'L1' })
  })

  it('mostra "Subscrita" quando a subscrição já existe', async () => {
    simularApi(respostas([{ id: 1, tipo: 'linha', alvo_id: 'L1', ativa: true, criada_em: '2026-12-01T10:00:00+00:00' }]))
    renderNaRota('/linhas/L1', { sessao: passageiro() })
    expect(await screen.findByText('Subscrita')).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Subscrever' })).toBeNull()
  })

  it('não aparece a visitantes nem ao staff sem passageiro, e não pede subscrições', async () => {
    const api = simularApi(respostas([]))
    renderNaRota('/linhas/L1', { sessao: sessaoFalsa() })
    await screen.findByText('Linha L1: Linha 1')
    expect(screen.queryByRole('button', { name: 'Subscrever' })).toBeNull()
    expect(api.urls()).not.toContain(SUBS)
  })

  it('não aparece ao staff', async () => {
    const api = simularApi(respostas([]))
    renderNaRota('/linhas/L1', { sessao: soStaff() })
    await screen.findByText('Linha L1: Linha 1')
    expect(screen.queryByRole('button', { name: 'Subscrever' })).toBeNull()
    await waitFor(() => expect(api.urls()).not.toContain(SUBS))
  })
})
