// Cliente HTTP da Web App: o único sítio que chama fetch. As páginas usam as funções de
// api/core.js (e, mais tarde, de outros serviços), nunca o fetch diretamente.
//
// - Caminhos sempre relativos (/api/<serviço>/...): sem CORS. Quem os encaminha para o
//   serviço é o proxy do Vite (npm run dev), o nginx do contentor (metro-dev) ou o nginx da
//   frente (produção). Ver o README.md.
// - Cada pedido leva um X-Correlation-ID novo (RNF-12) e acaba ao fim de TEMPO_LIMITE_MS.
// - Os erros saem como ErroApi, com um tipo que as páginas sabem mostrar. Nunca se mostra o
//   corpo de um 5xx nem detalhes técnicos.

export const TEMPO_LIMITE_MS = 10_000
export const CABECALHO_CORRELACAO = 'X-Correlation-ID'

// Só se aproveita o "detail" do serviço quando é uma frase (os 404 e 422 do Core são frases
// em português); o 422 de validação do FastAPI traz uma lista técnica, que nunca se mostra.
const TAMANHO_MAXIMO_DETALHE = 300

export class ErroApi extends Error {
  /**
   * @param {'nao_encontrado' | 'invalido' | 'rede' | 'tempo' | 'servidor'} tipo
   * @param {string | null} mensagem frase do serviço que se pode mostrar (só 404 e 422)
   */
  constructor(tipo, mensagem = null) {
    super(`Erro no pedido à API: ${tipo}`)
    this.name = 'ErroApi'
    this.tipo = tipo
    this.mensagem = mensagem
  }
}

/** Um ID da rede como segmento de caminho: nunca muda de rota nem acrescenta uma query. */
export function segmento(id) {
  const codificado = encodeURIComponent(String(id))
  // "." e ".." não são codificados pelo encodeURIComponent e o browser resolvê-los-ia
  return codificado === '.' || codificado === '..'
    ? codificado.replaceAll('.', '%2E')
    : codificado
}

/**
 * UUID v4 para o X-Correlation-ID. Usa o crypto.getRandomValues, e não o
 * crypto.randomUUID, porque este só existe em HTTPS ou localhost e a metro-dev e a
 * produção (por agora) servem em HTTP.
 */
export function gerarIdCorrelacao() {
  const bytes = crypto.getRandomValues(new Uint8Array(16))
  bytes[6] = (bytes[6] & 0x0f) | 0x40
  bytes[8] = (bytes[8] & 0x3f) | 0x80
  const hex = Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('')
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`
}

function comQuery(caminho, parametros) {
  const query = new URLSearchParams()
  for (const [nome, valor] of Object.entries(parametros ?? {})) {
    if (valor !== undefined && valor !== null && valor !== '') query.set(nome, String(valor))
  }
  const texto = query.toString()
  return texto ? `${caminho}?${texto}` : caminho
}

async function lerJson(resposta) {
  try {
    return await resposta.json()
  } catch (erro) {
    // Corpo vazio ou que não é JSON; um cancelamento a meio da leitura continua a ser erro
    if (erro instanceof SyntaxError) return undefined
    throw erro
  }
}

function erroDaResposta(estado, corpo) {
  const detalhe =
    typeof corpo?.detail === 'string' && corpo.detail.length <= TAMANHO_MAXIMO_DETALHE
      ? corpo.detail
      : null
  if (estado === 404) return new ErroApi('nao_encontrado', detalhe)
  if (estado === 422) return new ErroApi('invalido', detalhe)
  return new ErroApi('servidor')
}

/**
 * GET de um JSON.
 *
 * @param {string} caminho caminho relativo, já com os IDs passados por segmento()
 * @param {object} [opcoes]
 * @param {Record<string, string | number | null | undefined>} [opcoes.parametros] query string
 * @param {AbortSignal} [opcoes.sinal] cancela o pedido (p. ex. quando a página muda). Um
 *   pedido cancelado rejeita com o erro original do fetch, que não é um ErroApi.
 * @param {Record<string, string>} [opcoes.cabecalhos] cabeçalhos extra (p. ex. o
 *   Authorization, quando houver login). Não substituem o X-Correlation-ID.
 */
export async function pedirJson(caminho, { parametros, sinal, cabecalhos } = {}) {
  const controlo = new AbortController()
  let esgotado = false
  const temporizador = setTimeout(() => {
    esgotado = true
    controlo.abort()
  }, TEMPO_LIMITE_MS)
  const cancelar = () => controlo.abort()
  if (sinal?.aborted) controlo.abort()
  sinal?.addEventListener('abort', cancelar)

  try {
    const resposta = await fetch(comQuery(caminho, parametros), {
      headers: {
        Accept: 'application/json',
        ...cabecalhos,
        [CABECALHO_CORRELACAO]: gerarIdCorrelacao(),
      },
      signal: controlo.signal,
    })
    const corpo = await lerJson(resposta)
    if (!resposta.ok) throw erroDaResposta(resposta.status, corpo)
    if (corpo === undefined) throw new ErroApi('servidor')
    return corpo
  } catch (erro) {
    if (erro instanceof ErroApi) throw erro
    if (esgotado) throw new ErroApi('tempo')
    if (sinal?.aborted) throw erro
    throw new ErroApi('rede')
  } finally {
    clearTimeout(temporizador)
    sinal?.removeEventListener('abort', cancelar)
  }
}
