// Cliente HTTP da Web App: o único sítio que chama fetch. As páginas usam as funções de
// api/core.js e api/bilhetes.js, nunca o fetch diretamente.
//
// - Caminhos sempre relativos (/api/<serviço>/...): sem CORS. Quem os encaminha para o
//   serviço é o proxy do Vite (npm run dev), o nginx do contentor (metro-dev) ou o nginx da
//   frente (produção). Ver o README.md.
// - Cada pedido leva um X-Correlation-ID novo (RNF-12) e acaba ao fim de TEMPO_LIMITE_MS.
// - Os erros saem como ErroApi, com um tipo que as páginas sabem mostrar. Nunca se mostra o
//   corpo de um 5xx nem detalhes técnicos.
// - Com sessão (RF-50), junta o Authorization: Bearer, mas só nos pedidos às APIs do próprio
//   site (/api/...): o token nunca vai para outro endereço. Ver definirAutenticacao().

export const TEMPO_LIMITE_MS = 10_000
export const CABECALHO_CORRELACAO = 'X-Correlation-ID'

// Só se aproveita o "detail" do serviço quando é uma frase (os 404 e 422 do Core são frases
// em português); o 422 de validação do FastAPI traz uma lista técnica, que nunca se mostra.
const TAMANHO_MAXIMO_DETALHE = 300

export class ErroApi extends Error {
  /**
   * @param {'nao_encontrado' | 'invalido' | 'nao_autenticado' | 'sem_permissao' |
   *   'pagamento_recusado' | 'conflito' | 'rede' | 'tempo' | 'servidor'} tipo
   *   (pagamento_recusado é o 402 e conflito o 409; os outros 4xx, como o 400, dão servidor)
   * @param {string | null} mensagem frase do serviço que se pode mostrar (404 e 422; o 409 só se o pedido a pedir)
   */
  constructor(tipo, mensagem = null) {
    super(`Erro no pedido à API: ${tipo}`)
    this.name = 'ErroApi'
    this.tipo = tipo
    this.mensagem = mensagem
  }
}

// Quem dá o token (a sessão do Keycloak, registada no arranque em main.jsx); null sem login
let autenticacao = null

/**
 * Liga o cliente à sessão (RF-50). Os serviços continuam a validar o token e o papel: isto só
 * o junta aos pedidos.
 *
 * @param {{obterToken: () => Promise<string | null>, renovar: () => Promise<string | null>}
 *   | null} fornecedor obterToken dá o token atual (renovado se estiver quase a expirar) ou
 *   null sem sessão; renovar força uma renovação depois de um 401 e dá o token novo, ou null
 *   se a sessão acabou (e nesse caso a sessão volta ao estado de visitante). Nunca rejeitam.
 */
export function definirAutenticacao(fornecedor) {
  autenticacao = fornecedor ?? null
}

/**
 * Se o pedido é para as APIs do próprio site: mesma origem da página e caminho em /api/.
 * "//outro/api", "http://outro/api" ou "/api/../config.json" não são.
 */
export function eApiDoSite(caminho) {
  try {
    const url = new URL(caminho, window.location.origin)
    return url.origin === window.location.origin && url.pathname.startsWith('/api/')
  } catch {
    return false
  }
}

// Espera pela promessa, mas desiste quando o sinal for cancelado (tempo limite ou quem pediu)
function ateCancelar(promessa, sinal) {
  return new Promise((resolver, rejeitar) => {
    if (sinal.aborted) {
      rejeitar(sinal.reason)
      return
    }
    sinal.addEventListener('abort', () => rejeitar(sinal.reason), { once: true })
    promessa.then(resolver, rejeitar)
  })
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

function erroDaResposta(estado, corpo, fraseNoConflito = false) {
  const detalhe =
    typeof corpo?.detail === 'string' && corpo.detail.length <= TAMANHO_MAXIMO_DETALHE
      ? corpo.detail
      : null
  if (estado === 404) return new ErroApi('nao_encontrado', detalhe)
  if (estado === 422) return new ErroApi('invalido', detalhe)
  if (estado === 401) return new ErroApi('nao_autenticado')
  if (estado === 403) return new ErroApi('sem_permissao')
  // #61: a compra de um bilhete (A-10, RF-21, RF-23); a página decide o que mostrar
  if (estado === 402) return new ErroApi('pagamento_recusado')
  // #94: na gestão da rede, o pedido pede a frase do Core no 409 (p. ex. "a linha tem viagens")
  if (estado === 409) return new ErroApi('conflito', fraseNoConflito ? detalhe : null)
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
 * @param {Record<string, string>} [opcoes.cabecalhos] cabeçalhos extra. Não substituem o
 *   X-Correlation-ID nem, com sessão, o Authorization.
 *
 * Com sessão, um pedido a /api/... leva o Authorization. Um 401 com token renova o token e
 * repete o pedido uma vez; se a sessão acabou, dá nao_autenticado (e a sessão volta a
 * visitante). Sem sessão, um 401 dá nao_autenticado e um 403 dá sem_permissao.
 */
export async function pedirJson(caminho, { parametros, sinal, cabecalhos } = {}) {
  const { dados } = await pedir(caminho, { metodo: 'GET', parametros, sinal, cabecalhos })
  return dados
}

/**
 * POST de um JSON (#61: a compra de um bilhete). Igual ao pedirJson nos erros, no tempo
 * limite, no X-Correlation-ID e no Authorization, mas devolve também o código de estado, para
 * quem pede distinguir um 201 (criado) de um 200 (pedido repetido, RF-23).
 *
 * A repetição depois de um 401 leva os mesmos cabeçalhos extra (p. ex. o mesmo
 * Idempotency-Key): só é segura para pedidos idempotentes como a compra.
 *
 * @param {string} caminho caminho relativo, já com os IDs passados por segmento()
 * @param {object} corpo enviado em JSON
 * @param {object} [opcoes] {sinal, cabecalhos}, como no pedirJson
 * @returns {Promise<{estado: number, dados: any}>}
 */
export function enviarJson(caminho, corpo, { sinal, cabecalhos, fraseNoConflito } = {}) {
  return pedir(caminho, { metodo: 'POST', corpo, sinal, cabecalhos, fraseNoConflito })
}

/** PUT de um JSON (#94: as preferências). Igual ao enviarJson, mas substitui o recurso. */
export function substituirJson(caminho, corpo, { sinal, fraseNoConflito } = {}) {
  return pedir(caminho, { metodo: 'PUT', corpo, sinal, fraseNoConflito })
}

/** PATCH de um JSON (#94: a gestão da rede). Igual ao enviarJson, mas altera parte do recurso. */
export function alterarJson(caminho, corpo, { sinal, fraseNoConflito } = {}) {
  return pedir(caminho, { metodo: 'PATCH', corpo, sinal, fraseNoConflito })
}

/** DELETE (#94: remover uma subscrição). A resposta 204 não tem corpo: dados fica null. */
export function apagar(caminho, { sinal } = {}) {
  return pedir(caminho, { metodo: 'DELETE', sinal })
}

async function pedir(caminho, { metodo, corpo, parametros, sinal, cabecalhos, fraseNoConflito }) {
  const controlo = new AbortController()
  let esgotado = false
  const temporizador = setTimeout(() => {
    esgotado = true
    controlo.abort()
  }, TEMPO_LIMITE_MS)
  const cancelar = () => controlo.abort()
  if (sinal?.aborted) controlo.abort()
  sinal?.addEventListener('abort', cancelar)

  const enviar = (token) =>
    fetch(comQuery(caminho, parametros), {
      method: metodo,
      headers: {
        Accept: 'application/json',
        ...(corpo !== undefined ? { 'Content-Type': 'application/json' } : {}),
        ...cabecalhos,
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        [CABECALHO_CORRELACAO]: gerarIdCorrelacao(),
      },
      ...(corpo !== undefined ? { body: JSON.stringify(corpo) } : {}),
      // Com sessão, as respostas são do utilizador (p. ex. o código de um bilhete, #61): não
      // ficam na cache HTTP do browser
      ...(token ? { cache: 'no-store' } : {}),
      signal: controlo.signal,
    })

  try {
    const sessao = eApiDoSite(caminho) ? autenticacao : null
    const token = sessao ? await ateCancelar(sessao.obterToken(), controlo.signal) : null
    let resposta = await enviar(token)
    if (resposta.status === 401 && token) {
      // O serviço recusou o token: renova-se e tenta-se uma vez; sem sessão, fica o 401
      const novo = await ateCancelar(sessao.renovar(), controlo.signal)
      if (novo) resposta = await enviar(novo)
    }
    if (resposta.status === 204) return { estado: 204, dados: null }
    const dados = await lerJson(resposta)
    if (!resposta.ok) throw erroDaResposta(resposta.status, dados, fraseNoConflito)
    if (dados === undefined) throw new ErroApi('servidor')
    return { estado: resposta.status, dados }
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
