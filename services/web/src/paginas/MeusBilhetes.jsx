// RF-24, RF-25: os bilhetes do passageiro, do mais recente para o mais antigo (a ordem do
// Bilhetes). Só dentro de uma RotaProtegida papel="passageiro".
//
// A lista não mostra o código (RF-26): só o detalhe, aberto pelo ID do bilhete.
import { useCallback } from 'react'
import { Link } from 'react-router'
import { obterMeusBilhetes } from '../api/bilhetes.js'
import { ResultadoPedido } from '../componentes/Estados.jsx'
import ResumoBilhete from '../componentes/ResumoBilhete.jsx'
import { usePedido } from '../hooks/usePedido.js'
import { caminhos } from '../utils/caminhos.js'

export default function MeusBilhetes() {
  const carregar = useCallback((sinal) => obterMeusBilhetes({ sinal }), [])
  const bilhetes = usePedido(carregar)

  return (
    <>
      <title>Os meus bilhetes · MetroIsJustABus</title>
      <h1>Os meus bilhetes</h1>
      <p>
        <Link to={caminhos.tiposBilhete()}>Comprar um bilhete</Link>
      </p>

      <ResultadoPedido
        pedido={bilhetes}
        vazio="Ainda não tem bilhetes."
        textoACarregar="A carregar os seus bilhetes…"
      >
        {(lista) => (
          <ul className="lista-cartoes">
            {lista.map((bilhete) => (
              <li key={bilhete.id}>
                <article className="cartao" aria-labelledby={`bilhete-${bilhete.id}`}>
                  <h2 id={`bilhete-${bilhete.id}`}>{bilhete.tipo_nome}</h2>
                  <ResumoBilhete bilhete={bilhete} />
                  <p>
                    <Link
                      to={caminhos.bilhete(bilhete.id)}
                      aria-label={`Ver o bilhete e o código: ${bilhete.tipo_nome}`}
                    >
                      Ver o bilhete e o código
                    </Link>
                  </p>
                </article>
              </li>
            ))}
          </ul>
        )}
      </ResultadoPedido>
    </>
  )
}
