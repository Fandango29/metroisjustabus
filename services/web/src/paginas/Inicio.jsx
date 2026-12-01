// Página inicial: apresentação e entradas para as consultas públicas (A-22). Sem pedidos.
import { Link } from 'react-router'
import { caminhos } from '../utils/caminhos.js'

export default function Inicio() {
  return (
    <section className="ecra-inicial">
      <title>MetroIsJustABus</title>
      <h1>MetroIsJustABus</h1>
      <p>A rede urbana de autocarros: linhas, horários, perturbações e bilhetes.</p>
      <ul className="lista-ligacoes">
        <li>
          <Link to={caminhos.linhas()}>Linhas, paragens e horários</Link>
        </li>
        <li>
          <Link to={caminhos.perturbacoes()}>Perturbações ativas e planeadas</Link>
        </li>
        <li>
          <Link to={caminhos.tiposBilhete()}>Bilhetes e preços</Link>
        </li>
      </ul>
    </section>
  )
}
