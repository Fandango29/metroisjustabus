// Passagens de uma viagem pelas paragens, pela ordem (RF-04, RF-06), com as paragens não
// servidas de um desvio (RF-08).
import { Link } from 'react-router'
import { caminhos } from '../utils/caminhos.js'
import { ParagemNaoServida } from './Etiquetas.jsx'
import { HoraDeServico } from './Hora.jsx'

export default function Passagens({ passagens }) {
  return (
    <ol className="passagens">
      {passagens.map((passagem) => (
        <li
          key={passagem.paragem_id}
          className={passagem.servida === false ? 'passagem passagem-nao-servida' : 'passagem'}
        >
          <HoraDeServico hora={passagem.hora_prevista} />{' '}
          <Link to={caminhos.paragem(passagem.paragem_id)}>{passagem.nome}</Link>
          {passagem.servida === false && (
            <>
              {' '}
              <ParagemNaoServida />
            </>
          )}
        </li>
      ))}
    </ol>
  )
}
