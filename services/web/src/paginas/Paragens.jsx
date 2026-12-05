// RF-07: lista das paragens ativas da rede, com pesquisa por nome (?q=).
import { useCallback } from 'react'
import { Link } from 'react-router'
import { obterParagens } from '../api/core.js'
import CaixaPesquisa from '../componentes/CaixaPesquisa.jsx'
import { ResultadoPedido } from '../componentes/Estados.jsx'
import { usePedido } from '../hooks/usePedido.js'
import { usePesquisa } from '../hooks/usePesquisa.js'
import { caminhos } from '../utils/caminhos.js'

export default function Paragens() {
  const [q] = usePesquisa()
  const carregar = useCallback((sinal) => obterParagens({ sinal, q }), [q])
  const pedido = usePedido(carregar)

  return (
    <>
      <title>Paragens · MetroIsJustABus</title>
      <h1>Paragens</h1>
      <CaixaPesquisa rotulo="Pesquisar paragens por nome" id="pesquisa-paragens" />
      <ResultadoPedido
        pedido={pedido}
        vazio={q ? 'Nenhuma paragem com este nome.' : 'Ainda não há paragens na rede.'}
      >
        {(paragens) => (
          <ul className="lista-ligacoes">
            {paragens.map((paragem) => (
              <li key={paragem.id}>
                <Link to={caminhos.paragem(paragem.id)}>{paragem.nome}</Link>
              </li>
            ))}
          </ul>
        )}
      </ResultadoPedido>
    </>
  )
}
