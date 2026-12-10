// Escritas do staff no Core (#94, sessão 2: RF-15 a RF-17; RF-10 e RF-11). Os IDs entram no caminho só por
// segmento(). Com sessão, o Authorization vai sozinho (cliente.js); o Core valida o papel staff.
import { alterarJson, enviarJson, pedirJson, segmento, substituirJson } from './cliente.js'

const BASE = '/api/core'
// O Core explica o 409 (ID repetido, linha com viagens...): a página mostra a frase
const FRASE = { fraseNoConflito: true }

/** RF-15: todas as paragens, ativas e inativas: [{id, nome, ativa}] */
export const obterParagensGestao = ({ sinal } = {}) => pedirJson(`${BASE}/gestao/paragens`, { sinal })

/** RF-17: {tipos_dia: [{id, nome}], excecoes: [{data, tipo_dia_id, descricao}]} */
export const obterTiposDiaGestao = ({ sinal } = {}) => pedirJson(`${BASE}/gestao/tipos-dia`, { sinal })

/** RF-17, RF-40: todas as viagens da linha: [{id, linha_id, tipo_dia_id, capacidade, ativa, horas}] */
export const obterViagensGestao = (linhaId, { sinal } = {}) =>
  pedirJson(`${BASE}/gestao/viagens`, { parametros: { linha_id: linhaId }, sinal })

/** RF-15: {id, nome} → paragem {id, nome, ativa} (201; 409 se o ID já existe) */
export const criarParagem = (id, nome) => enviarJson(`${BASE}/paragens`, { id, nome }, FRASE)

export const alterarParagem = (id, nome) =>
  alterarJson(`${BASE}/paragens/${segmento(id)}`, { nome }, FRASE)

/** 409 se a paragem está numa linha ativa */
export const desativarParagem = (id) => enviarJson(`${BASE}/paragens/${segmento(id)}/desativar`, undefined, FRASE)

/** RF-16: paragens é a lista ordenada dos IDs */
export const criarLinha = (id, nome, paragens) =>
  enviarJson(`${BASE}/linhas`, { id, nome, paragens }, FRASE)

export const alterarLinha = (id, nome) => alterarJson(`${BASE}/linhas/${segmento(id)}`, { nome }, FRASE)

export const desativarLinha = (id) => enviarJson(`${BASE}/linhas/${segmento(id)}/desativar`, undefined, FRASE)

/** 409 se a linha já tem viagens (um percurso novo é uma linha nova) */
export const substituirSequencia = (id, paragens) =>
  substituirJson(`${BASE}/linhas/${segmento(id)}/paragens`, { paragens }, FRASE)

/** RF-17 */
export const criarTipoDia = (id, nome) => enviarJson(`${BASE}/tipos-dia`, { id, nome }, FRASE)

export const alterarTipoDia = (id, nome) =>
  alterarJson(`${BASE}/tipos-dia/${segmento(id)}`, { nome }, FRASE)

/** RF-17: cria ou substitui a exceção da data (AAAA-MM-DD) */
export const definirExcecao = (data, tipoDiaId, descricao) =>
  substituirJson(
    `${BASE}/calendario-excecoes/${segmento(data)}`,
    { tipo_dia_id: tipoDiaId, descricao },
    FRASE,
  )

/** RF-17, RF-40: viagem = {id, linha_id, tipo_dia_id, horas: ["HH:MM", ...], capacidade?} */
export const criarViagem = (viagem) => enviarJson(`${BASE}/viagens`, viagem, FRASE)

/** alteracoes: pelo menos um de {tipo_dia_id, horas, capacidade} */
export const alterarViagem = (id, alteracoes) =>
  alterarJson(`${BASE}/viagens/${segmento(id)}`, alteracoes, FRASE)

export const desativarViagem = (id) => enviarJson(`${BASE}/viagens/${segmento(id)}/desativar`, undefined, FRASE)

/** RF-10: {tipo, ambito, elemento_id?, descricao, inicio, fim_previsto?, atraso_minutos?,
 * paragens_nao_servidas?} */
export const criarPerturbacao = (perturbacao) =>
  enviarJson(`${BASE}/perturbacoes`, perturbacao, FRASE)

/** RF-11: só os campos a mudar; null limpa um campo opcional. 409 se já está encerrada */
export const alterarPerturbacao = (id, alteracoes) =>
  alterarJson(`${BASE}/perturbacoes/${segmento(id)}`, alteracoes, FRASE)

/** RF-11: encerra agora; repetir não dá erro */
export const encerrarPerturbacao = (id) =>
  enviarJson(`${BASE}/perturbacoes/${segmento(id)}/encerrar`, undefined, FRASE)
