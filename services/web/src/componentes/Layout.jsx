// Estrutura comum a todas as páginas: ligação para saltar a navegação, cabeçalho com o botão
// do menu lateral (#70), a marca e a conta (entrar, criar conta, sair), conteúdo (<main>) e
// rodapé. As páginas entram no <Outlet />; as entradas do menu vêm de navegacao.js.
import { Link, Outlet } from 'react-router'
import Conta from './Conta.jsx'
import MenuLateral from './MenuLateral.jsx'
import { caminhos } from '../utils/caminhos.js'

export default function Layout() {
  return (
    <>
      <a className="saltar" href="#conteudo">
        Saltar para o conteúdo
      </a>
      <header className="cabecalho">
        <div className="cabecalho-interior">
          <MenuLateral />
          <Link to={caminhos.inicio()} className="marca">
            MetroIsJustABus
          </Link>
          <Conta />
        </div>
      </header>
      <main id="conteudo" className="conteudo" tabIndex={-1}>
        <Outlet />
      </main>
      <footer className="rodape">
        <p>Horas em hora de Lisboa. Depois da meia-noite, (+1) indica o dia seguinte.</p>
      </footer>
    </>
  )
}
