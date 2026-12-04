// Validação e leitura dos campos dos formulários da gestão da rede (#94). A API valida sempre
// outra vez; isto só poupa um pedido e dá a frase certa no campo.

export const FORMATO_ID_REDE = /^[A-Za-z0-9_-]{1,10}$/
export const FORMATO_ID_HORARIO = /^[A-Za-z0-9_-]{1,20}$/
export const MAX_NOME = 100
export const MAX_DESCRICAO = 200
export const CAPACIDADE_MAXIMA = 2000

/** "HH:MM" de 00:00 a 47:59 (A-17: depois da meia-noite continua o dia de serviço) */
export function horaValida(texto) {
  const partes = /^(\d{2}):(\d{2})$/.exec(texto)
  return partes !== null && Number(partes[1]) <= 47 && Number(partes[2]) <= 59
}

/** As horas pela ordem das paragens, sem diminuir; null (e a frase) se alguma não serve */
export function lerHoras(textos) {
  const horas = textos.map((t) => t.trim())
  if (!horas.every(horaValida)) {
    return { erro: 'Indique cada hora como HH:MM, de 00:00 a 47:59.' }
  }
  const minutos = horas.map((h) => Number(h.slice(0, 2)) * 60 + Number(h.slice(3)))
  if (minutos.some((m, i) => i > 0 && m < minutos[i - 1])) {
    return { erro: 'As horas não podem diminuir ao longo da sequência das paragens.' }
  }
  return { horas }
}

/** Inteiro de 1 a 2000 em texto, ou null */
export function lerCapacidade(texto) {
  if (!/^\d{1,4}$/.test(texto.trim())) return null
  const n = Number(texto.trim())
  return n >= 1 && n <= CAPACIDADE_MAXIMA ? n : null
}
