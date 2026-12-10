// RF-10, RF-11 (#161): o formulário das perturbações. Os nomes são os do Core. A API valida
// sempre outra vez; aqui só se evita um pedido que se sabe que falha.
import { instanteDeLisboa } from './horas.js'

export const AMBITOS = {
  linha: 'Uma linha',
  paragem: 'Uma paragem',
  viagem: 'Uma viagem',
  periodo: 'Toda a rede (período)',
}
export const MAX_DESCRICAO_PERTURBACAO = 1000
export const MAX_ATRASO_MIN = 1440

export const FORMULARIO_VAZIO = Object.freeze({
  tipo: '',
  ambito: '',
  elemento: '',
  descricao: '',
  inicio: '',
  fim: '',
  atraso: '',
  paragens: [],
})

// "2026-12-10T08:00:00+00:00" já está em hora de Lisboa: os campos datetime-local leem o texto
const paraCampo = (instante) => (instante ?? '').slice(0, 16)

/** O formulário preenchido com uma perturbação devolvida pelo Core */
export function formularioDe(perturbacao) {
  return {
    tipo: perturbacao.tipo,
    ambito: perturbacao.ambito,
    elemento: perturbacao.elemento_id ?? '',
    descricao: perturbacao.descricao,
    inicio: paraCampo(perturbacao.inicio),
    fim: paraCampo(perturbacao.fim_previsto),
    atraso: perturbacao.atraso_minutos == null ? '' : String(perturbacao.atraso_minutos),
    paragens: perturbacao.paragens_nao_servidas ?? [],
  }
}

/** A frase do primeiro problema do formulário, ou null */
export function problemaDoFormulario(f) {
  if (!f.tipo || !f.ambito) return 'Escolha o tipo e o âmbito.'
  if (f.ambito !== 'periodo' && !f.elemento) return 'Escolha o elemento afetado.'
  if (!f.descricao.trim()) return 'Escreva a descrição.'
  if (!f.inicio) return 'Indique o início.'
  if (f.tipo === 'atraso') {
    const minutos = Number(f.atraso)
    if (!/^\d{1,4}$/.test(f.atraso.trim()) || minutos < 1 || minutos > MAX_ATRASO_MIN) {
      return `Indique o atraso: um número inteiro de minutos, de 1 a ${MAX_ATRASO_MIN}.`
    }
  }
  return null
}

// Os valores que o formulário representa, com as datas ainda como nos campos. Os campos que
// não se aplicam ao tipo ou ao âmbito ficam vazios (é o que limpa os antigos num PATCH).
function valores(f) {
  return {
    tipo: f.tipo,
    ambito: f.ambito,
    elemento_id: f.ambito === 'periodo' ? null : f.elemento,
    descricao: f.descricao.trim(),
    inicio: f.inicio,
    fim_previsto: f.fim || null,
    atraso_minutos: f.tipo === 'atraso' ? Number(f.atraso) : null,
    paragens_nao_servidas: f.tipo === 'desvio' ? [...f.paragens].sort() : [],
  }
}

function comDatasDeLisboa(corpo) {
  for (const campo of ['inicio', 'fim_previsto']) {
    if (corpo[campo]) corpo[campo] = instanteDeLisboa(corpo[campo])
  }
  return corpo
}

/** Corpo do POST: só os campos com valor */
export function corpoDeRegisto(f) {
  const cheios = Object.entries(valores(f)).filter(
    ([, v]) => v !== null && !(Array.isArray(v) && v.length === 0),
  )
  return comDatasDeLisboa(Object.fromEntries(cheios))
}

/** Corpo do PATCH: só os campos que mudaram (null limpa); {} sem mudanças */
export function corpoDeAlteracao(f, perturbacao) {
  const antes = valores(formularioDe(perturbacao))
  const mudados = Object.entries(valores(f)).filter(
    ([campo, v]) => JSON.stringify(v) !== JSON.stringify(antes[campo]),
  )
  return comDatasDeLisboa(Object.fromEntries(mudados))
}
