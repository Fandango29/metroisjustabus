import { describe, expect, it } from 'vitest'
import { act, screen, waitFor } from '@testing-library/react'
import { falha, fixarAgora, ok, semRede, simularApi } from '../testes/api.js'
import { HORARIO_L1 } from '../testes/dados.js'
import { renderNaRota } from '../testes/render.jsx'
import { sessaoFalsa } from '../testes/sessao.js'

const { id, partida, estado, passagens } = HORARIO_L1.viagens[0]
const VIAGEM = { id, linha_id: 'L1', partida, estado, passagens, data: '2026-12-04' }
const LOTACAO = '/api/core/viagens/L1-U-0700/lotacao'
const SUBS = '/api/notificacoes/subscricoes'

function abrir(respostaLotacao) {
  fixarAgora('2026-12-04T10:00:00Z')
  const api = simularApi({
    '/api/core/viagens/L1-U-0700': ok(VIAGEM),
    [SUBS]: ok([]),
    [LOTACAO]: respostaLotacao,
  })
  const { unmount } = renderNaRota('/viagens/L1-U-0700?data=2026-12-04', {
    sessao: sessaoFalsa(),
  })
  return { api, unmount }
}

// Espera que o pedido da lotação tenha sido feito e respondido, para que "não mostra nada" não
// passe só por a resposta ainda não ter chegado
async function esperarPeloPedido(api) {
  await waitFor(() => expect(api.urls().some((u) => u.startsWith(LOTACAO))).toBe(true))
  await act(async () => {})
}

describe('RF-43: nível de lotação na página da viagem', () => {
  it.each([
    ['baixa', 'Baixa'],
    ['media', 'Média'],
    ['alta', 'Alta'],
  ])('mostra o nível %s em texto, sem login', async (nivel, texto) => {
    const { api } = abrir(ok({ viagem: id, data: '2026-12-04', nivel }))

    const linha = await screen.findByText(/Lotação estimada:/)
    expect(linha).toBeVisible()
    expect(linha).toHaveTextContent(new RegExp(`^Lotação estimada: [○◐●] ${texto}$`))
    expect(api.urls()).toContain(`${LOTACAO}?data=2026-12-04`)
  })

  it('se o pedido falhar, não mostra nada e a página continua inteira', async () => {
    for (const resposta of [falha(503, { detail: 'Lotação indisponível' }), falha(404), semRede()]) {
      const { api, unmount } = abrir(resposta)
      expect(await screen.findByText('Normal')).toBeVisible()
      await esperarPeloPedido(api)
      expect(screen.getByRole('region', { name: 'Passagens nas paragens' })).toBeVisible()
      expect(screen.queryByText(/Lotação estimada/)).toBeNull()
      unmount()
    }
  })

  it('um nível desconhecido não mostra nada', async () => {
    const { api } = abrir(ok({ viagem: id, data: '2026-12-04', nivel: 'cheia' }))
    expect(await screen.findByText('Normal')).toBeVisible()
    await esperarPeloPedido(api)
    expect(screen.queryByText(/Lotação estimada/)).toBeNull()
  })
})
