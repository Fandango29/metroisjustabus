// RF-42 (#94): capacidade, ocupação e lugares disponíveis de uma viagem num dia de serviço.
// Só para o staff; a percentagem é uma estimativa a partir das validações e pode passar de 100.
import { useCallback, useState } from 'react'
import { obterOcupacao } from '../api/core.js'
import { useSessao } from '../autenticacao/contexto.js'
import { usePedido } from '../hooks/usePedido.js'
import { dataValida, hojeEmLisboa } from '../utils/horas.js'
import { ResultadoPedido } from './Estados.jsx'

export default function Ocupacao({ viagemId }) {
  const sessao = useSessao()
  if (sessao.estado !== 'autenticado' || !sessao.temPapel('staff')) return null
  return <SecaoOcupacao viagemId={viagemId} />
}

const formatarPercentagem = (valor) =>
  `${new Intl.NumberFormat('pt-PT', { maximumFractionDigits: 1 }).format(valor)} %`

function SecaoOcupacao({ viagemId }) {
  const [data, setData] = useState(hojeEmLisboa())
  const carregar = useCallback((sinal) => obterOcupacao(viagemId, data, { sinal }), [viagemId, data])
  const pedido = usePedido(carregar)

  return (
    <section aria-labelledby="titulo-ocupacao">
      <h2 id="titulo-ocupacao">Ocupação</h2>
      <form className="formulario" onSubmit={(e) => e.preventDefault()}>
        <label htmlFor="data-ocupacao">Data</label>
        <input
          id="data-ocupacao"
          type="date"
          value={dataValida(data) ? data : ''}
          onChange={(e) => {
            if (dataValida(e.target.value)) setData(e.target.value)
          }}
        />
      </form>
      <ResultadoPedido
        pedido={pedido}
        naoEncontrado="Não foi possível consultar a ocupação desta viagem."
        textoACarregar="A carregar a ocupação…"
      >
        {(o) => (
          <>
            <dl className="detalhes">
              <dt>Capacidade</dt>
              <dd>{o.capacidade}</dd>
              <dt>Ocupação</dt>
              <dd>{o.ocupacao}</dd>
              <dt>Disponível</dt>
              <dd>{o.disponivel}</dd>
            </dl>
            <div
              className="barra"
              role="img"
              aria-label={`Ocupação: ${formatarPercentagem(o.percentagem)}`}
            >
              <div className="barra-preenchimento" style={{ width: `${Math.min(100, o.percentagem)}%` }} />
            </div>
            <p>Ocupação: {formatarPercentagem(o.percentagem)} (estimada a partir das validações)</p>
          </>
        )}
      </ResultadoPedido>
    </section>
  )
}
