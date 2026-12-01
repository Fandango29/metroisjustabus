// Rota que exige sessão (RF-50) e, opcionalmente, um papel (RF-51: "passageiro", "staff").
// Uso em rotas.jsx, à volta de uma página ou de um grupo de rotas:
//
//   <Route path="bilhetes" element={<RotaProtegida papel="passageiro"><Bilhetes /></RotaProtegida>} />
//   <Route element={<RotaProtegida papel="staff" />}> ...rotas do backoffice... </Route>
//
// Sem sessão, leva ao login do Keycloak e volta a esta página. Sem o papel, mostra "Sem
// permissão". Isto só decide o que a Web App mostra: os serviços validam sempre o token e o
// papel em cada pedido (RNF-09).
import { useEffect } from 'react'
import { Link, Outlet, useLocation } from 'react-router'
import { useSessao } from './contexto.js'
import { ACarregar } from '../componentes/Estados.jsx'
import { caminhos } from '../utils/caminhos.js'

export default function RotaProtegida({ papel, children }) {
  const sessao = useSessao()
  const local = useLocation()
  const { entrar } = sessao
  const visitante = sessao.estado === 'visitante'
  const destino = `${window.location.origin}${local.pathname}${local.search}${local.hash}`

  useEffect(() => {
    if (visitante) entrar(destino)
  }, [visitante, entrar, destino])

  if (sessao.estado === 'a_verificar') return <ACarregar texto="A verificar a sessão…" />
  if (sessao.estado === 'a_sair') return <ACarregar texto="A sair…" />
  if (visitante) return <ACarregar texto="A abrir a página de entrada…" />

  if (sessao.estado === 'indisponivel') {
    return (
      <>
        <title>Entrada indisponível · MetroIsJustABus</title>
        <h1>Entrada indisponível</h1>
        <p>Esta página precisa de sessão iniciada, mas de momento não é possível entrar.</p>
        {sessao.motivo === 'https' && <p>A entrada só funciona com ligação segura (HTTPS).</p>}
        <p>
          <Link to={caminhos.inicio()}>Voltar à página inicial</Link>
        </p>
      </>
    )
  }

  if (papel && !sessao.temPapel(papel)) {
    return (
      <>
        <title>Sem permissão · MetroIsJustABus</title>
        <h1>Sem permissão</h1>
        <p>A sua conta não tem acesso a esta página.</p>
        <p>
          <Link to={caminhos.inicio()}>Voltar à página inicial</Link>
        </p>
      </>
    )
  }

  return children ?? <Outlet />
}
