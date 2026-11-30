import { describe, expect, it } from 'vitest'
import {
  LIMITE_PROXIMAS_PASSAGENS,
  obterHorario,
  obterLinhas,
  obterParagem,
  obterParagensDaLinha,
  obterPerturbacoes,
  obterProximasPassagens,
  obterViagem,
} from './core.js'
import { ok, simularApi } from '../testes/api.js'

function simularTudo() {
  // Qualquer caminho do Core responde 200 com uma lista vazia
  const api = simularApi({})
  api.fetch.mockImplementation(async (url) => {
    api.pedidos.push({ url })
    return new Response('[]', { status: 200 })
  })
  return api
}

describe('consultas do Core: caminhos dos pedidos', () => {
  it('cada consulta pede o caminho do Core em /api/core', async () => {
    const api = simularTudo()

    await obterLinhas()
    await obterParagensDaLinha('L1')
    await obterHorario('L1', '2026-12-02')
    await obterViagem('L1-U-0700', '2026-12-04')
    await obterParagem('P02')
    await obterProximasPassagens('P02')
    await obterPerturbacoes({ linha: 'L1', paragem: 'P02' })
    await obterPerturbacoes()

    expect(api.urls()).toEqual([
      '/api/core/linhas',
      '/api/core/linhas/L1/paragens',
      '/api/core/linhas/L1/horario?data=2026-12-02',
      '/api/core/viagens/L1-U-0700?data=2026-12-04',
      '/api/core/paragens/P02',
      `/api/core/paragens/P02/proximas-passagens?limite=${LIMITE_PROXIMAS_PASSAGENS}`,
      '/api/core/perturbacoes?linha=L1&paragem=P02',
      '/api/core/perturbacoes',
    ])
  })

  it('IDs com caracteres especiais vão codificados e não mudam o caminho nem a query', async () => {
    const api = simularTudo()

    await obterParagensDaLinha('../x')
    await obterHorario('L1?a=b', '2026-12-02')
    await obterViagem('../../admin', '2026-12-02')
    await obterParagem('P1#x')
    await obterProximasPassagens('..')

    expect(api.urls()).toEqual([
      '/api/core/linhas/..%2Fx/paragens',
      '/api/core/linhas/L1%3Fa%3Db/horario?data=2026-12-02',
      '/api/core/viagens/..%2F..%2Fadmin?data=2026-12-02',
      '/api/core/paragens/P1%23x',
      `/api/core/paragens/%2E%2E/proximas-passagens?limite=${LIMITE_PROXIMAS_PASSAGENS}`,
    ])
  })

  it('os filtros das perturbações vão codificados na query', async () => {
    const api = simularTudo()

    await obterPerturbacoes({ linha: 'L1&paragem=P9', paragem: 'P 2' })

    expect(api.urls()).toEqual(['/api/core/perturbacoes?linha=L1%26paragem%3DP9&paragem=P+2'])
  })

  it('devolve o corpo da resposta', async () => {
    simularApi({ '/api/core/linhas': ok([{ id: 'L1', nome: 'Circular' }]) })

    expect(await obterLinhas()).toEqual([{ id: 'L1', nome: 'Circular' }])
  })
})
