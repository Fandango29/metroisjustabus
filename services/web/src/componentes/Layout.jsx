// Estrutura comum a todas as páginas: ligação para saltar a navegação, cabeçalho com a
// navegação principal e a conta (entrar, criar conta, sair), conteúdo (<main>) e rodapé. As
// páginas entram no <Outlet />.
import { Link, NavLink, Outlet } from 'react-router'
import Conta from './Conta.jsx'
import { useSessao } from '../autenticacao/contexto.js'
import { caminhos } from '../utils/caminhos.js'

// Navegação principal: as páginas novas que devam aparecer no menu entram aqui. Com `papel`,
// a ligação só aparece a quem o tem (esconder não é segurança: os serviços validam o token).
const NAVEGACAO = [
  { para: caminhos.linhas(), texto: 'Linhas' },
  { para: caminhos.perturbacoes(), texto: 'Perturbações' },
  { para: caminhos.tiposBilhete(), texto: 'Bilhetes' },
  { para: caminhos.meusBilhetes(), texto: 'Os meus bilhetes', papel: 'passageiro' },
]

export default function Layout() {
  const sessao = useSessao()
  const ligacoes = NAVEGACAO.filter(
    ({ papel }) => !papel || (sessao.estado === 'autenticado' && sessao.temPapel(papel)),
  )
  return (
    <>
      <a className="saltar" href="#conteudo">
        Saltar para o conteúdo
      </a>
      <header className="cabecalho">
        <div className="cabecalho-interior">
          <Link to={caminhos.inicio()} className="marca">
            MetroIsJustABus
          </Link>
          <nav aria-label="Navegação principal">
            <ul className="navegacao">
              {ligacoes.map(({ para, texto }) => (
                <li key={para}>
                  <NavLink to={para}>{texto}</NavLink>
                </li>
              ))}
            </ul>
          </nav>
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
