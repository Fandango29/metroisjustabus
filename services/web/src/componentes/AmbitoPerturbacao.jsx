// O que uma perturbação afeta, com ligação à linha ou à paragem (RF-12, RF-14).
import { Link } from 'react-router'
import { caminhos } from '../utils/caminhos.js'

export default function AmbitoPerturbacao({ ambito, elementoId, nomesDasLinhas }) {
  if (ambito === 'periodo' || !elementoId) return 'Toda a rede'
  if (ambito === 'linha') {
    const nome = nomesDasLinhas[elementoId]
    return (
      <Link to={caminhos.linha(elementoId)}>
        Linha {elementoId}
        {nome ? `: ${nome}` : ''}
      </Link>
    )
  }
  if (ambito === 'paragem') {
    return <Link to={caminhos.paragem(elementoId)}>Paragem {elementoId}</Link>
  }
  return `Viagem ${elementoId}`
}
