// Utilitário dos testes das páginas: mostra a Web App num caminho, com as rotas reais.
import { render } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import RotasApp from '../rotas.jsx'

/** Mostra a Web App no caminho dado, como se o visitante o tivesse aberto. */
export function renderNaRota(caminho) {
  const utilizador = userEvent.setup()
  const resultado = render(
    <MemoryRouter initialEntries={[caminho]}>
      <RotasApp />
    </MemoryRouter>,
  )
  return { utilizador, ...resultado }
}
