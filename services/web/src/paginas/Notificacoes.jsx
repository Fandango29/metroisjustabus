// RF-61 (#94): a caixa de entrada do passageiro, das mais recentes para as mais antigas. Só
// dentro de uma RotaProtegida papel="passageiro". O texto vem das Notificações e mostra-se
// sempre como texto. A página fica no URL (?pagina=N).
import { useCallback } from 'react'
import { useSearchParams } from 'react-router'
import { obterNotificacoes } from '../api/notificacoes.js'
import { ResultadoPedido } from '../componentes/Estados.jsx'
import { usePedido } from '../hooks/usePedido.js'
import { dataHoraDeInstante } from '../utils/horas.js'

const LIMITE = 20
const TIPOS = { perturbacao: 'Perturbação', horario: 'Horário', rede: 'Rede' }
const lerPagina = (texto) => (/^[1-9]\d{0,5}$/.test(texto ?? '') ? Number(texto) : 1)

export default function Notificacoes() {
  const [params, setParams] = useSearchParams()
  const pagina = lerPagina(params.get('pagina'))
  const carregar = useCallback(
    (sinal) => obterNotificacoes({ limite: LIMITE, pagina }, { sinal }),
    [pagina],
  )
  const pedido = usePedido(carregar)

  const irParaPagina = (nova) => setParams(nova > 1 ? { pagina: String(nova) } : {})

  return (
    <>
      <title>Notificações · MetroIsJustABus</title>
      <h1>Notificações</h1>
      <ResultadoPedido pedido={pedido} textoACarregar="A carregar as notificações…">
        {(resposta) =>
          resposta.notificacoes.length === 0 && pagina === 1 ? (
            <p className="estado estado-vazio">Ainda não tem notificações.</p>
          ) : (
            <>
              <ul className="lista-cartoes">
                {resposta.notificacoes.map((n) => (
                  <li key={n.id}>
                    <article className="cartao" aria-labelledby={`notificacao-${n.id}`}>
                      <h2 id={`notificacao-${n.id}`}>{TIPOS[n.tipo_evento] ?? n.tipo_evento}</h2>
                      <p>{n.texto}</p>
                      <p className="ajuda">{dataHoraDeInstante(n.criada_em)}</p>
                    </article>
                  </li>
                ))}
              </ul>
              <nav className="paginacao" aria-label="Páginas de notificações">
                <button
                  type="button"
                  className="botao"
                  disabled={pagina <= 1}
                  onClick={() => irParaPagina(pagina - 1)}
                >
                  Mais recentes
                </button>
                <span>Página {resposta.pagina}</span>
                <button
                  type="button"
                  className="botao"
                  disabled={!resposta.tem_seguinte}
                  onClick={() => irParaPagina(pagina + 1)}
                >
                  Mais antigas
                </button>
              </nav>
            </>
          )
        }
      </ResultadoPedido>
    </>
  )
}
