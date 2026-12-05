import { describe, expect, it } from 'vitest'
import { screen, within } from '@testing-library/react'
import { ok, simularApi } from '../testes/api.js'
import { renderNaRota } from '../testes/render.jsx'
import { passageiro, soStaff } from '../testes/sessao.js'
import { LINHAS } from '../testes/dados.js'

const URL = '/api/core/gestao/perturbacoes/historico'
const ROTA = '/gestao/perturbacoes/historico'

const passada = (id, extra = {}) => ({
  id,
  tipo: 'atraso',
  ambito: 'linha',
  elemento_id: 'L1',
  descricao: `Perturbação ${id}`,
  inicio: '2026-11-01T08:00:00+00:00',
  fim_previsto: null,
  encerrada_em: '2026-11-02T09:30:00+00:00',
  atraso_minutos: 5,
  paragens_nao_servidas: [],
  ...extra,
})
const resposta = (itens, extra = {}) =>
  ok({ itens, pagina: 1, limite: 20, tem_seguinte: false, ...extra })

describe('RF-14: histórico de perturbações (staff)', () => {
  it('mostra as perturbações passadas com o encerramento, com o token do staff', async () => {
    const api = simularApi({
      [URL + '?limite=20&pagina=1']: resposta([
        passada(2, { descricao: '<b>obras</b>' }),
        passada(1, { encerrada_em: null, fim_previsto: '2026-10-05T10:00:00+01:00' }),
      ]),
      '/api/core/linhas': ok(LINHAS),
    })
    renderNaRota(ROTA, { sessao: soStaff() })

    const artigos = await screen.findAllByRole('article')
    expect(artigos).toHaveLength(2)
    // Texto livre do staff: como texto, nunca como HTML
    expect(within(artigos[0]).getByText('<b>obras</b>')).toBeVisible()
    expect(within(artigos[0]).getByText('02/11/2026, 09:30')).toBeVisible()
    expect(within(artigos[1]).getByText('Não: terminou no fim previsto')).toBeVisible()
    expect(within(artigos[0]).getByRole('link', { name: /Linha L1/ })).toHaveAttribute(
      'href',
      '/linhas/L1',
    )
    expect(api.pedidos[0].cabecalhos.Authorization).toBe('Bearer token-da-sara')
  })

  it('o filtro por linha vai para o URL e para o pedido, e volta à primeira página', async () => {
    const api = simularApi({
      [URL + '?limite=20&pagina=2']: resposta([passada(9)], { pagina: 2 }),
      [URL + '?linha_id=L2&limite=20&pagina=1']: resposta([]),
      '/api/core/linhas': ok(LINHAS),
    })
    const { utilizador } = renderNaRota(`${ROTA}?pagina=2`, { sessao: soStaff() })
    await screen.findByText('Perturbação 9')
    await screen.findByRole('option', { name: /^L2 / })

    await utilizador.selectOptions(screen.getByLabelText('Linha'), 'L2')

    expect(await screen.findByText('Sem perturbações passadas nesta linha.')).toBeVisible()
    expect(api.urls()).toContain(URL + '?linha_id=L2&limite=20&pagina=1')
  })

  it('paginação: "Mais antigas" pede a página seguinte e só fica ativa com tem_seguinte', async () => {
    const api = simularApi({
      [URL + '?limite=20&pagina=1']: resposta([passada(3)], { tem_seguinte: true }),
      [URL + '?limite=20&pagina=2']: resposta([passada(1)], { pagina: 2 }),
      '/api/core/linhas': ok(LINHAS),
    })
    const { utilizador } = renderNaRota(ROTA, { sessao: soStaff() })
    await screen.findByText('Perturbação 3')
    expect(screen.getByRole('button', { name: 'Mais recentes' })).toBeDisabled()

    await utilizador.click(screen.getByRole('button', { name: 'Mais antigas' }))

    expect(await screen.findByText('Perturbação 1')).toBeVisible()
    expect(screen.getByText('Página 2')).toBeVisible()
    expect(screen.getByRole('button', { name: 'Mais antigas' })).toBeDisabled()
    expect(api.urls()).toContain(URL + '?limite=20&pagina=2')
  })

  it('sem perturbações passadas mostra uma mensagem', async () => {
    simularApi({ [URL + '?limite=20&pagina=1']: resposta([]), '/api/core/linhas': ok(LINHAS) })
    renderNaRota(ROTA, { sessao: soStaff() })

    expect(await screen.findByText('Sem perturbações passadas.')).toBeVisible()
  })

  it('o passageiro: "Sem permissão", sem pedidos', () => {
    const api = simularApi({})
    renderNaRota(ROTA, { sessao: passageiro() })

    expect(screen.getByRole('heading', { level: 1, name: 'Sem permissão' })).toBeVisible()
    expect(api.fetch).not.toHaveBeenCalled()
  })
})
