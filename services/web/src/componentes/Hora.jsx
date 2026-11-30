// Horas em hora de Lisboa (A-17). Depois da meia-noite mostra "00:40 (+1)", e o leitor de
// ecrã ouve "00:40 do dia seguinte".
import { horaDeInstante, horaDeServico } from '../utils/horas.js'

function Hora({ texto, diasDepois }) {
  return (
    <span className="hora">
      {texto}
      {diasDepois > 0 && (
        <>
          <span aria-hidden="true">{` (+${diasDepois})`}</span>
          <span className="so-leitor">
            {diasDepois === 1 ? ' do dia seguinte' : ` ${diasDepois} dias depois`}
          </span>
        </>
      )}
    </span>
  )
}

/** Hora do dia de serviço, como o Core a devolve no horário e na viagem ("24:40"). */
export function HoraDeServico({ hora }) {
  return <Hora {...horaDeServico(hora)} />
}

/** Instante ISO das próximas passagens, contado a partir do dia de serviço da viagem. */
export function HoraDeInstante({ instante, dataServico }) {
  return <Hora {...horaDeInstante(instante, dataServico)} />
}
