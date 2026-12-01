// Textos dos bilhetes (RF-20, RF-24): preços, validade e viagens. Os preços vêm em cêntimos
// inteiros e nunca passam por um número decimal (float): o valor em euros monta-se em texto.
import { dataHoraDeInstante } from './horas.js'

const EUROS = new Intl.NumberFormat('pt-PT', { style: 'currency', currency: 'EUR' })

const MINUTOS_POR_HORA = 60
const MINUTOS_POR_DIA = 24 * MINUTOS_POR_HORA

const plural = (n, singular, plural) => `${n} ${n === 1 ? singular : plural}`

/**
 * Cêntimos inteiros → "1,50 €" (pt-PT). O Intl.NumberFormat aceita o decimal em texto
 * ("1.50") e formata-o sem arredondamentos. Um valor que não é um inteiro fica vazio.
 */
export function precoEmEuros(centimos) {
  if (!Number.isSafeInteger(centimos)) return ''
  const sinal = centimos < 0 ? '-' : ''
  const absoluto = Math.abs(centimos)
  const euros = Math.trunc(absoluto / 100)
  const resto = String(absoluto % 100).padStart(2, '0')
  return EUROS.format(`${sinal}${euros}.${resto}`)
}

/** RF-20: número de viagens de um tipo, ou as restantes de um bilhete (null = ilimitadas). */
export function textoViagens(viagens) {
  if (viagens === null || viagens === undefined) return 'Viagens ilimitadas'
  return plural(viagens, 'viagem', 'viagens')
}

function duracao(minutos) {
  if (minutos % MINUTOS_POR_DIA === 0) return plural(minutos / MINUTOS_POR_DIA, 'dia', 'dias')
  if (minutos % MINUTOS_POR_HORA === 0) {
    return plural(minutos / MINUTOS_POR_HORA, 'hora', 'horas')
  }
  return plural(minutos, 'minuto', 'minutos')
}

/**
 * RF-20, A-01: a validade de um tipo. Nos bilhetes com viagens contadas começa na compra; nos
 * passes (viagens ilimitadas), na 1.ª validação.
 */
export function textoValidade(tipo) {
  const inicio =
    tipo.viagens === null || tipo.viagens === undefined
      ? 'a contar da 1.ª validação'
      : 'a contar da compra'
  if (tipo.validade_tipo === 'mes_civil') return `Até ao fim do mês civil, ${inicio}`
  if (tipo.validade_tipo === 'minutos' && Number.isSafeInteger(tipo.validade_minutos)) {
    return `${duracao(tipo.validade_minutos)}, ${inicio}`
  }
  return 'Validade indicada nas condições'
}

/**
 * RF-24: a validade de um bilhete, em hora de Lisboa, tal como o Bilhetes a devolve (sem
 * converter para o fuso do browser). Um passe ainda não validado não tem início nem fim.
 */
export function validadeDoBilhete(bilhete) {
  if (!bilhete.inicio_validade || !bilhete.fim_validade) return 'A partir da 1.ª validação'
  return `De ${dataHoraDeInstante(bilhete.inicio_validade)} até ${dataHoraDeInstante(bilhete.fim_validade)}`
}
