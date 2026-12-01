// RF-24, RF-25: os dados de um bilhete do passageiro (sem o código), na lista e no detalhe.
// O estado e a validade vêm do Bilhetes já calculados e em hora de Lisboa: aqui só se mostram.
import { EstadoBilhete } from './Etiquetas.jsx'
import { precoEmEuros, textoViagens, validadeDoBilhete } from '../utils/bilhetes.js'

export default function ResumoBilhete({ bilhete }) {
  return (
    <dl className="detalhes">
      <dt>Estado</dt>
      <dd>
        <EstadoBilhete estado={bilhete.estado} />
      </dd>
      <dt>Viagens restantes</dt>
      <dd>{textoViagens(bilhete.viagens_restantes)}</dd>
      <dt>Validade</dt>
      <dd>{validadeDoBilhete(bilhete)}</dd>
      <dt>Preço pago</dt>
      <dd>{precoEmEuros(bilhete.preco_pago_centimos)}</dd>
    </dl>
  )
}
