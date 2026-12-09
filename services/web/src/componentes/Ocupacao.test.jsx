import { describe, expect, it } from 'vitest'
import { screen } from '@testing-library/react'
import { fixarAgora, ok, simularApi } from '../testes/api.js'
import { HORARIO_L1 } from '../testes/dados.js'
import { renderNaRota } from '../testes/render.jsx'
import { passageiro, sessaoFalsa, staff } from '../testes/sessao.js'

const { id, partida, estado, passagens } = HORARIO_L1.viagens[0]
const VIAGEM = { id, linha_id: 'L1', partida, estado, passagens, data: '2026-12-04' }
const OCUPACAO = '/api/core/viagens/L1-U-0700/ocupacao'
const LOTACAO = '/api/core/viagens/L1-U-0700/lotacao'
const SUBS = '/api/notificacoes/subscricoes'

describe('RF-42: ocupação na página da viagem', () => {
  it('o staff vê a capacidade, a ocupação, o disponível e a percentagem em texto', async () => {
    fixarAgora('2026-12-04T10:00:00Z')
    const api = simularApi({
      '/api/core/viagens/L1-U-0700': ok(VIAGEM),
      [SUBS]: ok([]),
      [LOTACAO]: ok({ viagem: id, data: '2026-12-04', nivel: 'baixa' }),
      [OCUPACAO]: ok({ viagem_id: id, data: '2026-12-04', capacidade: 80, ocupacao: 20, disponivel: 60, percentagem: 25 }),
    })
    renderNaRota('/viagens/L1-U-0700?data=2026-12-04', { sessao: staff() })

    expect(await screen.findByRole('heading', { name: 'Ocupação' })).toBeVisible()
    expect(await screen.findByText('Ocupação: 25 % (estimada a partir das validações)')).toBeVisible()
    expect(screen.getByRole('img', { name: 'Ocupação: 25 %' })).toBeVisible()
    expect(api.urls()).toContain(`${OCUPACAO}?data=2026-12-04`)
  })

  it('o passageiro e o visitante não veem a secção nem fazem o pedido', async () => {
    for (const sessao of [passageiro(), sessaoFalsa()]) {
      const api = simularApi({
        '/api/core/viagens/L1-U-0700': ok(VIAGEM),
        [SUBS]: ok([]),
        [LOTACAO]: ok({ viagem: id, data: '2026-12-04', nivel: 'baixa' }),
      })
      const { unmount } = renderNaRota('/viagens/L1-U-0700?data=2026-12-04', { sessao })
      await screen.findByText('Normal')
      expect(screen.queryByRole('heading', { name: 'Ocupação' })).toBeNull()
      expect(api.urls().some((u) => u.includes('ocupacao'))).toBe(false)
      unmount()
    }
  })
})
