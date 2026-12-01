import { describe, expect, it } from 'vitest'
import { ErroApi } from './cliente.js'
import {
  CABECALHO_IDEMPOTENCIA,
  chaveContinuaDepoisDe,
  comprarBilhete,
  gerarChaveIdempotencia,
  obterBilhete,
  obterMeusBilhetes,
  obterTiposBilhete,
} from './bilhetes.js'
import { criado, ok, simularApi } from '../testes/api.js'

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/

describe('#61: pedidos ao Bilhetes', () => {
  it('consultas pelos caminhos relativos /api/bilhetes/..., com o ID num só segmento', async () => {
    const api = simularApi({
      '/api/bilhetes/tipos-bilhete': ok([]),
      '/api/bilhetes/bilhetes/meus': ok([]),
      '/api/bilhetes/bilhetes/7': ok({ id: 7 }),
      '/api/bilhetes/bilhetes/..%2Fmeus': ok({}),
    })

    await obterTiposBilhete()
    await obterMeusBilhetes()
    await obterBilhete(7)
    await obterBilhete('../meus')

    expect(api.urls()).toEqual([
      '/api/bilhetes/tipos-bilhete',
      '/api/bilhetes/bilhetes/meus',
      '/api/bilhetes/bilhetes/7',
      '/api/bilhetes/bilhetes/..%2Fmeus',
    ])
  })

  it('RF-22, RF-23: a compra leva só o tipo_id no corpo e a chave no Idempotency-Key', async () => {
    const api = simularApi({ '/api/bilhetes/bilhetes': criado({ id: 7 }) })

    const resposta = await comprarBilhete('SIMPLES', 'chave-1')

    expect(resposta).toEqual({ estado: 201, dados: { id: 7 } })
    const [pedido] = api.pedidos
    expect(pedido.metodo).toBe('POST')
    // A-10: a falha simulada do pagamento nunca é pedida pela Web App
    expect(pedido.corpo).toEqual({ tipo_id: 'SIMPLES' })
    expect(pedido.cabecalhos[CABECALHO_IDEMPOTENCIA]).toBe('chave-1')
    expect(pedido.url).not.toContain('chave-1')
  })

  it.each([
    ['rede', true],
    ['tempo', true],
    ['servidor', true],
    ['pagamento_recusado', false],
    ['conflito', false],
    ['nao_encontrado', false],
    ['invalido', false],
    ['nao_autenticado', false],
    ['sem_permissao', false],
  ])('RF-23: depois de um erro %s, a mesma chave continua: %s', (tipo, continua) => {
    expect(chaveContinuaDepoisDe(new ErroApi(tipo))).toBe(continua)
  })

  it('RF-23: um erro que não é da API não mantém a chave', () => {
    expect(chaveContinuaDepoisDe(new Error('outro'))).toBe(false)
    expect(chaveContinuaDepoisDe(undefined)).toBe(false)
  })

  it('RF-23: cada chave é um UUID novo, no formato que o Bilhetes aceita', () => {
    const chaves = new Set(Array.from({ length: 20 }, gerarChaveIdempotencia))
    expect(chaves.size).toBe(20)
    for (const chave of chaves) {
      expect(chave).toMatch(UUID)
      expect(chave).toMatch(/^[A-Za-z0-9_-]{1,100}$/)
    }
  })
})
