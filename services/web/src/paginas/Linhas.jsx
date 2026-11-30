// RF-01: lista das linhas da rede.
import { useCallback } from 'react'
import { Link } from 'react-router'
import { obterLinhas } from '../api/core.js'
import { ResultadoPedido } from '../componentes/Estados.jsx'
import { usePedido } from '../hooks/usePedido.js'
import { caminhos } from '../utils/caminhos.js'

export default function Linhas() {
  const carregar = useCallback((sinal) => obterLinhas({ sinal }), [])
  const pedido = usePedido(carregar)

  return (
    <>
      <title>Linhas · MetroIsJustABus</title>
      <h1>Linhas</h1>
      <ResultadoPedido pedido={pedido} vazio="Ainda não há linhas na rede.">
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
