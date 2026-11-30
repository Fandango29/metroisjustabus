// Raiz da Web App: o router do browser e as rotas (rotas.jsx). Os testes das páginas usam
// as mesmas rotas dentro de um MemoryRouter.
import { BrowserRouter } from 'react-router'
import RotasApp from './rotas.jsx'

export default function App() {
  return (
    <BrowserRouter>
      <RotasApp />
    </BrowserRouter>
  )
}
