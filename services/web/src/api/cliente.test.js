import { afterEach, describe, expect, it, vi } from 'vitest'
import {
  CABECALHO_CORRELACAO,
  ErroApi,
  TEMPO_LIMITE_MS,
  gerarIdCorrelacao,
  pedirJson,
  segmento,
} from './cliente.js'
import { falha, ok, semRede, simularApi } from '../testes/api.js'

const UUID_V4 = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/

async function erroDe(promessa) {
  try {
    await promessa
  } catch (erro) {
    return erro
  }
  throw new Error('a promessa devia ter falhado')
}

afterEach(() => {
  vi.useRealTimers()
})

describe('cliente da API: pedidos', () => {
  it('pede o caminho relativo, com a query string, e devolve o JSON', async () => {
    const api = simularApi({ '/api/core/linhas': ok([{ id: 'L1', nome: 'Circular' }]) })

    const corpo = await pedirJson('/api/core/linhas', { parametros: { data: '2026-12-02' } })

    expect(corpo).toEqual([{ id: 'L1', nome: 'Circular' }])
    expect(api.urls()).toEqual(['/api/core/linhas?data=2026-12-02'])
  })

  it('não põe na query os parâmetros vazios', async () => {
    const api = simularApi({ '/api/core/perturbacoes': ok([]) })

    await pedirJson('/api/core/perturbacoes', {
      parametros: { linha: '', paragem: undefined, outro: null },
    })

    expect(api.urls()).toEqual(['/api/core/perturbacoes'])
  })

  it('RNF-12: gera um X-Correlation-ID UUID v4 novo em cada pedido', async () => {
    const api = simularApi({ '/api/core/linhas': ok([]) })

    await pedirJson('/api/core/linhas')
    await pedirJson('/api/core/linhas')

    const ids = api.pedidos.map(({ cabecalhos }) => cabecalhos[CABECALHO_CORRELACAO])
    expect(ids[0]).toMatch(UUID_V4)
    expect(ids[1]).toMatch(UUID_V4)
    expect(ids[0]).not.toBe(ids[1])
  })

  it('aceita cabeçalhos extra, mas não deixa substituir o X-Correlation-ID', async () => {
    const api = simularApi({ '/api/core/linhas': ok([]) })

    await pedirJson('/api/core/linhas', {
      cabecalhos: { Authorization: 'Bearer exemplo', [CABECALHO_CORRELACAO]: 'fixo' },
    })

    const [{ cabecalhos }] = api.pedidos
    expect(cabecalhos.Authorization).toBe('Bearer exemplo')
    expect(cabecalhos.Accept).toBe('application/json')
    expect(cabecalhos[CABECALHO_CORRELACAO]).toMatch(UUID_V4)
  })

  it('gera UUIDs v4 sem o crypto.randomUUID (que não existe em HTTP)', () => {
    const ids = new Set(Array.from({ length: 50 }, gerarIdCorrelacao))
    expect(ids.size).toBe(50)
    for (const id of ids) expect(id).toMatch(UUID_V4)
  })
})

describe('cliente da API: erros', () => {
  it('404 dá nao_encontrado com a frase do serviço', async () => {
    simularApi({ '/api/core/linhas/X/paragens': falha(404, { detail: 'Linha não encontrada' }) })

    const erro = await erroDe(pedirJson('/api/core/linhas/X/paragens'))

    expect(erro).toBeInstanceOf(ErroApi)
    expect(erro.tipo).toBe('nao_encontrado')
    expect(erro.mensagem).toBe('Linha não encontrada')
  })

  it('422 dá invalido com a frase do serviço', async () => {
    simularApi({
      '/api/core/linhas/L1/horario': falha(422, {
        detail: 'Data inválida: usar o formato AAAA-MM-DD',
      }),
    })

    const erro = await erroDe(pedirJson('/api/core/linhas/L1/horario'))

    expect(erro.tipo).toBe('invalido')
    expect(erro.mensagem).toBe('Data inválida: usar o formato AAAA-MM-DD')
  })

  it('o 422 técnico do FastAPI (detail em lista) não traz mensagem', async () => {
    simularApi({
      '/api/core/x': falha(422, {
        detail: [{ loc: ['query', 'data'], msg: 'field required', type: 'missing' }],
      }),
    })

    const erro = await erroDe(pedirJson('/api/core/x'))

    expect(erro.tipo).toBe('invalido')
    expect(erro.mensagem).toBeNull()
  })

  it('um detail demasiado longo não é mostrado', async () => {
    simularApi({ '/api/core/x': falha(404, { detail: 'x'.repeat(301) }) })

    expect((await erroDe(pedirJson('/api/core/x'))).mensagem).toBeNull()
  })

  it('5xx dá servidor, sem a mensagem do corpo', async () => {
    simularApi({ '/api/core/linhas': falha(500, { detail: 'Traceback: psycopg.OperationalError' }) })

    const erro = await erroDe(pedirJson('/api/core/linhas'))

    expect(erro.tipo).toBe('servidor')
    expect(erro.mensagem).toBeNull()
  })

  it('502 do nginx com corpo HTML dá servidor', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => new Response('<html>502 Bad Gateway</html>', { status: 502 })),
    )

    expect((await erroDe(pedirJson('/api/core/linhas'))).tipo).toBe('servidor')
  })

  it('200 com um corpo que não é JSON dá servidor', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response('<html></html>', { status: 200 })))

    expect((await erroDe(pedirJson('/api/core/linhas'))).tipo).toBe('servidor')
  })

  it('falha de rede dá rede', async () => {
    simularApi({ '/api/core/linhas': semRede() })

    expect((await erroDe(pedirJson('/api/core/linhas'))).tipo).toBe('rede')
  })

  it('sem resposta ao fim do tempo limite dá tempo e cancela o pedido', async () => {
    vi.useFakeTimers()
    let sinalDoPedido
    vi.stubGlobal(
      'fetch',
      vi.fn(
        (_url, { signal }) =>
          new Promise((_resolver, rejeitar) => {
            sinalDoPedido = signal
            signal.addEventListener('abort', () =>
              rejeitar(new DOMException('cancelado', 'AbortError')),
            )
          }),
      ),
    )

    const promessa = erroDe(pedirJson('/api/core/linhas'))
    await vi.advanceTimersByTimeAsync(TEMPO_LIMITE_MS - 1)
    expect(sinalDoPedido.aborted).toBe(false)
    await vi.advanceTimersByTimeAsync(1)

    expect((await promessa).tipo).toBe('tempo')
    expect(sinalDoPedido.aborted).toBe(true)
  })

  it('o cancelamento por quem pediu não é um ErroApi', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(
        (_url, { signal }) =>
          new Promise((_resolver, rejeitar) => {
            signal.addEventListener('abort', () =>
              rejeitar(new DOMException('cancelado', 'AbortError')),
            )
          }),
      ),
    )
    const controlo = new AbortController()

    const promessa = erroDe(pedirJson('/api/core/linhas', { sinal: controlo.signal }))
    controlo.abort()

    const erro = await promessa
    expect(erro).not.toBeInstanceOf(ErroApi)
    expect(erro.name).toBe('AbortError')
  })

  it('um sinal já cancelado cancela o pedido logo', async () => {
    const fetch = vi.fn(async (_url, { signal }) => {
      if (signal.aborted) throw new DOMException('cancelado', 'AbortError')
      return new Response('[]')
    })
    vi.stubGlobal('fetch', fetch)

    const erro = await erroDe(pedirJson('/api/core/linhas', { sinal: AbortSignal.abort() }))

    expect(erro).not.toBeInstanceOf(ErroApi)
  })
})

describe('segmento: IDs no caminho', () => {
  it.each([
    ['L1', 'L1'],
    ['../x', '..%2Fx'],
    ['L1?a=b', 'L1%3Fa%3Db'],
    ['a/b#c', 'a%2Fb%23c'],
    ['..', '%2E%2E'],
    ['.', '%2E'],
    ['Paragem Sé', 'Paragem%20S%C3%A9'],
  ])('%s fica %s', (id, esperado) => {
    expect(segmento(id)).toBe(esperado)
  })
})
