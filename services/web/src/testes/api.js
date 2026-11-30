// Utilitários dos testes: API simulada (sem rede) e relógio fixo.
import { vi } from 'vitest'

/** Resposta 200 com o corpo em JSON. */
export const ok = (corpo) => ({ estado: 200, corpo })

/** Resposta de erro do serviço (p. ex. falha(404, {detail: 'Linha não encontrada'})). */
export const falha = (estado, corpo = {}) => ({ estado, corpo })

/** Falha de rede (o fetch rejeita, como quando o servidor não responde). */
export const semRede = () => ({ semRede: true })

/** Respostas diferentes em pedidos seguidos ao mesmo caminho; a última repete-se. */
export const emSequencia = (...respostas) => ({ sequencia: respostas })

// Pedidos sem resposta prevista no teste atual; o setupTests.js falha o teste se houver
let inesperados = []

/** Devolve os pedidos inesperados do teste que acabou e começa uma lista nova. */
export function retirarPedidosInesperados() {
  const lista = inesperados
  inesperados = []
  return lista
}

/**
 * Substitui o fetch por um simulado. `respostas` liga cada pedido à sua resposta; a chave
 * é o URL com a query ou só o caminho (o URL completo tem prioridade).
 * Os pedidos sem resposta prevista falham como falha de rede e fazem o teste falhar.
 */
export function simularApi(respostas) {
  const pedidos = []
  const fetch = vi.fn(async (url, opcoes = {}) => {
    pedidos.push({ url, cabecalhos: opcoes.headers })
    const caminho = url.split('?')[0]
    const chave = Object.hasOwn(respostas, url) ? url : caminho
    if (!Object.hasOwn(respostas, chave)) {
      inesperados.push(url)
      throw new TypeError('Failed to fetch')
    }
    let resposta = respostas[chave]
    if (resposta.sequencia) {
      resposta =
        resposta.sequencia.length > 1 ? resposta.sequencia.shift() : resposta.sequencia[0]
    }
    if (resposta.semRede) throw new TypeError('Failed to fetch')
    return new Response(JSON.stringify(resposta.corpo), {
      status: resposta.estado,
      headers: { 'Content-Type': 'application/json' },
    })
  })
  vi.stubGlobal('fetch', fetch)
  return {
    fetch,
    pedidos,
    urls: () => pedidos.map(({ url }) => url),
  }
}

/** Fixa o relógio (só o Date, para o waitFor do Testing Library continuar a funcionar). */
export function fixarAgora(instante) {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date(instante))
}
