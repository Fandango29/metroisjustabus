// Menu lateral (#70): o botão "Menu" do cabeçalho abre um painel com todas as páginas da
// aplicação (navegacao.js) e as ações da conta. É um <dialog> nativo aberto com showModal():
// o browser prende o foco no painel, torna o resto da página inerte e fecha-o com o Esc.
//
// Fecha com "Fechar", com o Esc, com um clique no fundo e ao escolher uma página ou uma ação; ao
// fechar, o foco volta ao botão "Menu". O conteúdo só existe enquanto o painel está aberto, para
// as ações da conta não ficarem duplicadas (o cabeçalho também as tem).
import { useEffect, useRef, useState } from 'react'
import { NavLink, useLocation } from 'react-router'
import { useSessao } from '../autenticacao/contexto.js'
import { gruposVisiveis } from '../navegacao.js'

const ID_PAINEL = 'menu-lateral'

export default function MenuLateral() {
  const sessao = useSessao()
  const [aberto, setAberto] = useState(false)
  const botao = useRef(null)
  const painel = useRef(null)
  const { pathname, search } = useLocation()

  // Abre depois de o conteúdo estar no DOM, para o browser pôr o foco na primeira ação ("Fechar")
  useEffect(() => {
    if (aberto && !painel.current.open) painel.current.showModal()
  }, [aberto])

  // Uma mudança de página por outro caminho (p. ex. o "Recuar" do browser) também fecha o menu
  useEffect(() => {
    if (painel.current?.open) painel.current.close()
  }, [pathname, search])

  // O dialog avisa com o evento close, venha o fecho de onde vier (incluindo o Esc)
  const fechar = () => {
    if (painel.current?.open) painel.current.close()
  }

  const aoFechar = () => {
    setAberto(false)
    botao.current?.focus()
  }

  // Um clique fora do painel chega ao próprio <dialog> (o fundo é dele); dentro, chega ao conteúdo
  const aoClicar = (evento) => {
    if (evento.target === evento.currentTarget) fechar()
  }

  const grupos = aberto ? gruposVisiveis(sessao) : []
  // Um grupo pode misturar páginas e ações (Conta): cada entrada vai para o seu bloco
  const so = (campo) =>
    grupos
      .map((grupo) => ({ ...grupo, entradas: grupo.entradas.filter((e) => e[campo]) }))
      .filter(({ entradas }) => entradas.length > 0)
  const paginas = so('para')
  const acoes = so('acao')

  return (
    <>
      <button
        ref={botao}
        type="button"
        className="botao botao-menu"
        aria-expanded={aberto}
        aria-controls={ID_PAINEL}
        aria-haspopup="dialog"
        onClick={() => setAberto(true)}
      >
        <span className="icone-menu" aria-hidden="true">
          ☰
        </span>
        Menu
      </button>
      <dialog
        ref={painel}
        id={ID_PAINEL}
        className="menu-lateral"
        aria-label="Menu"
        onClose={aoFechar}
        onClick={aoClicar}
      >
        {aberto && (
          <div className="menu-lateral-conteudo">
            <div className="menu-lateral-topo">
              <p className="menu-lateral-titulo" aria-hidden="true">
                Menu
              </p>
              <button type="button" className="botao botao-secundario" onClick={fechar}>
                Fechar
              </button>
            </div>

            <nav aria-label="Navegação principal">
              {paginas.map(({ id, titulo, entradas }) => (
                <section key={id} className="menu-grupo" aria-labelledby={`menu-grupo-${id}`}>
                  <h2 id={`menu-grupo-${id}`}>{titulo}</h2>
                  <ul className="menu-lista">
                    {entradas.map(({ para, texto }) => (
                      <li key={para}>
                        <NavLink to={para} onClick={fechar}>
                          {texto}
                        </NavLink>
                      </li>
                    ))}
                  </ul>
                </section>
              ))}
            </nav>

            {acoes.map(({ id, titulo, entradas }) => (
              <section key={id} className="menu-grupo" aria-labelledby={`menu-acoes-${id}`}>
                <h2 id={`menu-acoes-${id}`}>{titulo}</h2>
                <ul className="menu-lista">
                  {entradas.map(({ acao, texto }) => (
                    <li key={acao}>
                      <button
                        type="button"
                        onClick={() => {
                          fechar()
                          sessao[acao]()
                        }}
                      >
                        {texto}
                      </button>
                    </li>
                  ))}
                </ul>
              </section>
            ))}
          </div>
        )}
      </dialog>
    </>
  )
}
