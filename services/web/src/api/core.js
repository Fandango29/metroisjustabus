// Consultas públicas do Core (A-22: sem conta). Os IDs entram no caminho só por segmento().
import { pedirJson, segmento } from './cliente.js'

const BASE = '/api/core'

// Quantas próximas passagens se pedem numa paragem (o Core aceita de 1 a 20)
export const LIMITE_PROXIMAS_PASSAGENS = 10

/** RF-01: [{id, nome}]; RF-07: com q, só as que têm q no nome */
export function obterLinhas({ sinal, q } = {}) {
  return pedirJson(`${BASE}/linhas`, { parametros: { q }, sinal })
}

/** RF-07: as paragens ativas [{id, nome}]; com q, só as que têm q no nome */
export function obterParagens({ sinal, q } = {}) {
  return pedirJson(`${BASE}/paragens`, { parametros: { q }, sinal })
}

/** RF-02: [{id, nome, ordem}] pela ordem do percurso */
export function obterParagensDaLinha(linhaId, { sinal } = {}) {
  return pedirJson(`${BASE}/linhas/${segmento(linhaId)}/paragens`, { sinal })
}

/** RF-04, RF-08: {linha_id, data, tipo_dia, viagens} para a data (AAAA-MM-DD) */
export function obterHorario(linhaId, data, { sinal } = {}) {
  return pedirJson(`${BASE}/linhas/${segmento(linhaId)}/horario`, {
    parametros: { data },
    sinal,
  })
}

/** RF-06, RF-08: detalhe da viagem no dia de serviço (AAAA-MM-DD) */
export function obterViagem(viagemId, data, { sinal } = {}) {
  return pedirJson(`${BASE}/viagens/${segmento(viagemId)}`, { parametros: { data }, sinal })
}

/** RF-03: {id, nome, linhas} */
export function obterParagem(paragemId, { sinal } = {}) {
  return pedirJson(`${BASE}/paragens/${segmento(paragemId)}`, { sinal })
}

/** RF-05, RF-08: próximas passagens a partir de agora (hora de Lisboa, no Core) */
export function obterProximasPassagens(paragemId, { sinal } = {}) {
  return pedirJson(`${BASE}/paragens/${segmento(paragemId)}/proximas-passagens`, {
    parametros: { limite: LIMITE_PROXIMAS_PASSAGENS },
    sinal,
  })
}

/** RF-12: perturbações ativas e planeadas, com filtros opcionais */
export function obterPerturbacoes({ linha, paragem } = {}, { sinal } = {}) {
  return pedirJson(`${BASE}/perturbacoes`, { parametros: { linha, paragem }, sinal })
}

/** RF-14 (só staff): {itens, pagina, limite, tem_seguinte}, das mais recentes */
export function obterHistoricoPerturbacoes({ linha_id, limite, pagina } = {}, { sinal } = {}) {
  return pedirJson(`${BASE}/gestao/perturbacoes/historico`, {
    parametros: { linha_id, limite, pagina },
    sinal,
  })
}

/** RF-43 (público): {viagem, data, nivel}, com nivel baixa, media ou alta */
export function obterLotacao(viagemId, data, { sinal } = {}) {
  return pedirJson(`${BASE}/viagens/${segmento(viagemId)}/lotacao`, {
    parametros: { data },
    sinal,
  })
}

/** RF-42 (só staff): {viagem_id, data, capacidade, ocupacao, disponivel, percentagem} */
export function obterOcupacao(viagemId, data, { sinal } = {}) {
  return pedirJson(`${BASE}/viagens/${segmento(viagemId)}/ocupacao`, {
    parametros: { data },
    sinal,
  })
}
