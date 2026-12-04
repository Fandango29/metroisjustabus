import { describe, expect, it } from 'vitest'
import { screen, waitFor } from '@testing-library/react'
import { ok, simularApi } from '../testes/api.js'
import { renderNaRota } from '../testes/render.jsx'
import { passageiro, sessaoFalsa, soStaff } from '../testes/sessao.js'

const URL1 = '/api/notificacoes/notificacoes?limite=20&pagina=1'
const URL2 = '/api/notificacoes/notificacoes?limite=20&pagina=2'
const pagina = (n, tem_seguinte, notificacoes) => ({ notificacoes, pagina: n, limite: 20, tem_seguinte })

describe('RF-61: caixa de notificações', () => {
  it('um visitante vai para o login, sem pedidos', async () => {
    const api = simularApi({})
    const visitante = sessaoFalsa()
    renderNaRota('/notificacoes', { sessao: visitante })
    await waitFor(() => expect(visitante.entrar).toHaveBeenCalled())
    expect(api.pedidos).toEqual([])
  })

  it('sem o papel passageiro mostra "Sem permissão"', () => {
    const api = simularApi({})
    renderNaRota('/notificacoes', { sessao: soStaff() })
    expect(screen.getByRole('heading', { name: 'Sem permissão' })).toBeVisible()
    expect(api.pedidos).toEqual([])
  })

  it('mostra o texto sempre como texto e pagina com "Mais antigas"', async () => {
    simularApi({
      [URL1]: ok(
        pagina(1, true, [
          { id: 2, tipo_evento: 'perturbacao', texto: '<b>Atraso</b> na L1', criada_em: '2026-12-04T10:00:00+00:00' },
        ]),
      ),
      [URL2]: ok(
        pagina(2, false, [
          { id: 1, tipo_evento: 'rede', texto: 'Paragem nova', criada_em: '2026-12-03T10:00:00+00:00' },
        ]),
      ),
    })
    const { utilizador } = renderNaRota('/notificacoes', { sessao: passageiro() })

    expect(await screen.findByText('<b>Atraso</b> na L1')).toBeVisible()
    expect(document.querySelector('article b')).toBeNull()
    expect(screen.getByRole('button', { name: 'Mais recentes' })).toBeDisabled()

    await utilizador.click(screen.getByRole('button', { name: 'Mais antigas' }))
    expect(await screen.findByText('Paragem nova')).toBeVisible()
    expect(screen.getByRole('button', { name: 'Mais antigas' })).toBeDisabled()
  })

  it('mostra o estado vazio', async () => {
    simularApi({ [URL1]: ok(pagina(1, false, [])) })
    renderNaRota('/notificacoes', { sessao: passageiro() })
    expect(await screen.findByText('Ainda não tem notificações.')).toBeVisible()
  })
})
