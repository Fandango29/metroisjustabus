// RF-01: lista das linhas da rede. RF-07: pesquisa por nome (?q=).
import { useCallback } from 'react'
import { Link } from 'react-router'
import { obterLinhas } from '../api/core.js'
import CaixaPesquisa from '../componentes/CaixaPesquisa.jsx'
import { ResultadoPedido } from '../componentes/Estados.jsx'
import { usePedido } from '../hooks/usePedido.js'
import { usePesquisa } from '../hooks/usePesquisa.js'
import { caminhos } from '../utils/caminhos.js'

export default function Linhas() {
  const [q] = usePesquisa()
  const carregar = useCallback((sinal) => obterLinhas({ sinal, q }), [q])
  const pedido = usePedido(carregar)

  return (
    <>
      <title>Linhas · MetroIsJustABus</title>
      <h1>Linhas</h1>
      <CaixaPesquisa rotulo="Pesquisar linhas por nome" id="pesquisa-linhas" />
      <ResultadoPedido
        pedido={pedido}
        vazio={q ? 'Nenhuma linha com este nome.' : 'Ainda não há linhas na rede.'}
      >
        {(linhas) => (
          <ul className="lista-ligacoes">
            {linhas.map((linha) => (
              <li key={linha.id}>
                <Link to={caminhos.linha(linha.id)}>
                  <span className="id-linha">{linha.id}</span> {linha.nome}
                </Link>
              </li>
            ))}
          </ul>
        )}
      </ResultadoPedido>
    </>
  )
}
