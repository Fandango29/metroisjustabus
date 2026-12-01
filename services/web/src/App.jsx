// Raiz da Web App: a sessão (RF-50), o router do browser e as rotas (rotas.jsx). Os testes das
// páginas usam as mesmas rotas dentro de um MemoryRouter, com uma sessão simulada.
import { BrowserRouter } from 'react-router'
import ProvedorSessao from './autenticacao/ProvedorSessao.jsx'
import RotasApp from './rotas.jsx'

/** @param {{sessao?: object}} props a sessão do Keycloak (main.jsx); sem ela, não há login */
export default function App({ sessao }) {
  return (
    <ProvedorSessao sessao={sessao}>
      <BrowserRouter>
        <RotasApp />
      </BrowserRouter>
    </ProvedorSessao>
  )
}
