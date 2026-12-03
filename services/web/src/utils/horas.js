// Datas e horas da rede (A-17: fuso Europe/Lisbon; depois da meia-noite, o dia de serviço
// continua: 24:40). O Core já devolve as horas em hora de Lisboa, por isso aqui só se lê o
// texto: nunca se converte para o fuso do browser.

const FUSO_DA_REDE = 'Europe/Lisbon'

const DATA_EM_LISBOA = new Intl.DateTimeFormat('en-GB', {
  timeZone: FUSO_DA_REDE,
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
})

const FORMATO_DATA = /^(\d{4})-(\d{2})-(\d{2})$/
const FORMATO_HORA = /^(\d{2,}):(\d{2})$/
const FORMATO_INSTANTE = /^(\d{4}-\d{2}-\d{2})T(\d{2}):(\d{2})/

/** Data de hoje (AAAA-MM-DD) em Lisboa, seja qual for o fuso do browser. */
export function hojeEmLisboa(agora = new Date()) {
  const partes = Object.fromEntries(
    DATA_EM_LISBOA.formatToParts(agora).map(({ type, value }) => [type, value]),
  )
  return `${partes.year}-${partes.month}-${partes.day}`
}

/** "AAAA-MM-DD" → "DD/MM/AAAA"; outro texto fica como está. */
export function dataLegivel(data) {
  const partes = FORMATO_DATA.exec(data ?? '')
  return partes ? `${partes[3]}/${partes[2]}/${partes[1]}` : (data ?? '')
}

function diasEntre(dataInicial, dataFinal) {
  const dia = (texto) => {
    const [, ano, mes, d] = FORMATO_DATA.exec(texto).map(Number)
    return Date.UTC(ano, mes - 1, d)
  }
  return Math.round((dia(dataFinal) - dia(dataInicial)) / 86_400_000)
}

/**
 * Hora do dia de serviço ("HH:MM", até acima de 24:00) → {texto: "HH:MM", diasDepois}.
 * "24:40" dá {texto: "00:40", diasDepois: 1}.
 */
export function horaDeServico(hora) {
  const partes = FORMATO_HORA.exec(hora ?? '')
  if (!partes) return { texto: hora ?? '', diasDepois: 0 }
  const horas = Number(partes[1])
  return {
    texto: `${String(horas % 24).padStart(2, '0')}:${partes[2]}`,
    diasDepois: Math.floor(horas / 24),
  }
}

/**
 * Instante ISO com fuso, já em hora de Lisboa ("2026-12-05T00:40:00+00:00") → {texto:
 * "00:40", diasDepois}, em que diasDepois conta a partir do dia de serviço.
 */
export function horaDeInstante(instante, dataServico) {
  const partes = FORMATO_INSTANTE.exec(instante ?? '')
  if (!partes) return { texto: instante ?? '', diasDepois: 0 }
  const diasDepois =
    dataServico && FORMATO_DATA.test(dataServico) ? diasEntre(dataServico, partes[1]) : 0
  return { texto: `${partes[2]}:${partes[3]}`, diasDepois: Math.max(diasDepois, 0) }
}

/** Instante ISO em hora de Lisboa → "DD/MM/AAAA, HH:MM" (sem conversão de fuso). */
export function dataHoraDeInstante(instante) {
  const partes = FORMATO_INSTANTE.exec(instante ?? '')
  if (!partes) return instante ?? ''
  return `${dataLegivel(partes[1])}, ${partes[2]}:${partes[3]}`
}

/** A data tem o formato AAAA-MM-DD (o que o Core aceita). */
export function dataValida(data) {
  return FORMATO_DATA.test(data ?? '')
}

const HORA_EM_LISBOA = new Intl.DateTimeFormat('en-GB', {
  timeZone: FUSO_DA_REDE,
  hourCycle: 'h23',
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
  hour: '2-digit',
  minute: '2-digit',
  second: '2-digit',
})

const FORMATO_LOCAL = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})$/

// Desfasamento de Lisboa em relação a UTC (ms) num instante
function desfasamentoDeLisboa(instanteMs) {
  const p = Object.fromEntries(
    HORA_EM_LISBOA.formatToParts(new Date(instanteMs)).map(({ type, value }) => [type, value]),
  )
  const parede = Date.UTC(p.year, p.month - 1, p.day, p.hour, p.minute, p.second)
  return parede - Math.floor(instanteMs / 1000) * 1000
}

/**
 * Valor de um campo datetime-local ("AAAA-MM-DDTHH:MM", hora de Lisboa) → ISO 8601 com
 * segundos e o desfasamento de Lisboa ("2026-07-01T08:05:00+01:00"), seja qual for o fuso do
 * browser. Texto fora do formato dá null.
 */
export function instanteDeLisboa(local) {
  const partes = FORMATO_LOCAL.exec(local ?? '')
  if (!partes) return null
  const [, ano, mes, dia, hora, minuto] = partes
  const naiveMs = Date.UTC(ano, mes - 1, dia, hora, minuto)
  if (new Date(naiveMs).getUTCMonth() !== Number(mes) - 1) return null
  const primeiro = desfasamentoDeLisboa(naiveMs)
  const desfasamento = desfasamentoDeLisboa(naiveMs - primeiro)
  const minutos = desfasamento / 60_000
  const sinal = minutos < 0 ? '-' : '+'
  const h = String(Math.floor(Math.abs(minutos) / 60)).padStart(2, '0')
  const m = String(Math.abs(minutos) % 60).padStart(2, '0')
  return `${ano}-${mes}-${dia}T${hora}:${minuto}:00${sinal}${h}:${m}`
}
