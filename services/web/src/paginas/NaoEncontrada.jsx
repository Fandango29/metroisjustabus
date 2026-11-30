// Endereço que não corresponde a nenhuma página da Web App.
import { Link } from 'react-router'
import { caminhos } from '../utils/caminhos.js'

export default function NaoEncontrada() {
  return (
    <>
      <title>Página não encontrada · MetroIsJustABus</title>
      <h1>Página não encontrada</h1>
      <p>O endereço não corresponde a nenhuma página.</p>
      <p>
        <Link to={caminhos.inicio()}>Voltar à página inicial</Link>
      </p>
    </>
  )
}
