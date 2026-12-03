// Pedidos ao Bilhetes (#61). Os IDs entram no caminho só por segmento(). Com sessão, o
// Authorization vai sozinho (cliente.js); as rotas do passageiro validam sempre o token.
//
// O código de um bilhete (RF-26) só vem no corpo das respostas: nunca num caminho, numa query,
// num log nem no storage do browser.
import { enviarJson, pedirJson, segmento } from './cliente.js'

const BASE = '/api/bilhetes'

export const CABECALHO_IDEMPOTENCIA = 'Idempotency-Key'

/** RF-20 (público): os tipos à venda, [{id, nome, preco_centimos, validade_tipo, ...}] */
export function obterTiposBilhete({ sinal } = {}) {
  return pedirJson(`${BASE}/tipos-bilhete`, { sinal })
}

/**
 * RF-22, RF-23: compra um bilhete do tipo dado. A mesma chave devolve o mesmo bilhete (200)
 * em vez de criar outro (201). O corpo leva só o tipo_id: a falha simulada do pagamento (A-10)
 * nunca é pedida pela Web App.
 *
 * @returns {Promise<{estado: number, dados: object}>}
 */
export function comprarBilhete(tipoId, chave, { sinal } = {}) {
  return enviarJson(
    `${BASE}/bilhetes`,
    { tipo_id: tipoId },
    { cabecalhos: { [CABECALHO_IDEMPOTENCIA]: chave }, sinal },
  )
}

/** RF-24: os bilhetes do passageiro com sessão, do mais recente para o mais antigo */
export function obterMeusBilhetes({ sinal } = {}) {
  return pedirJson(`${BASE}/bilhetes/meus`, { sinal })
}

/** RF-24 a RF-26: um bilhete do passageiro, com o código */
export function obterBilhete(bilheteId, { sinal } = {}) {
  return pedirJson(`${BASE}/bilhetes/${segmento(bilheteId)}`, { sinal })
}

/**
 * RF-23: chave de idempotência de uma tentativa de compra (um UUID, que o Bilhetes aceita).
 * A compra só existe com sessão, e a sessão só existe em contexto seguro (HTTPS ou localhost),
 * onde o crypto.randomUUID existe.
 */
export function gerarChaveIdempotencia() {
  return crypto.randomUUID()
}

// Erros em que o pedido de compra pode ter chegado ao Bilhetes sem a resposta chegar à Web App
const ERROS_SEM_RESPOSTA_CERTA = new Set(['rede', 'tempo', 'servidor'])

/**
 * RF-23: se a tentativa de compra continua depois deste erro, com a mesma chave. Depois de
 * uma falha de rede, do tempo limite ou de um erro do servidor, a compra pode ter sido feita:
 * repetir com a mesma chave devolve esse bilhete (200) em vez de comprar outro. Depois de uma
 * resposta certa do Bilhetes (402, 404, 409, ...), a tentativa acabou e a próxima usa uma
 * chave nova.
 */
export function chaveContinuaDepoisDe(erro) {
  return ERROS_SEM_RESPOSTA_CERTA.has(erro?.tipo)
}

/**
 * RF-35 (só staff): a atividade de validação, filtrada e paginada. `filtros` são os
 * parâmetros da query (bilhete_id, linha_id, viagem_id, desde, ate, limite, pagina); o código
 * do bilhete nunca vem na resposta nem se pede. Dá {validacoes, pagina, limite, tem_seguinte}.
 */
export function obterValidacoes(filtros, { sinal } = {}) {
  return pedirJson(`${BASE}/validacoes`, { parametros: filtros, sinal })
}
