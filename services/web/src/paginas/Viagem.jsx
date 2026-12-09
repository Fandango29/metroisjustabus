// RF-06 (com o RF-08): uma viagem num dia de serviço, com as horas previstas em cada paragem
// e o estado. A data fica na query string (?data=AAAA-MM-DD); por omissão, hoje em Lisboa.
import { useCallback } from 'react'
import { Link, useParams, useSearchParams } from 'react-router'
import { obterViagem } from '../api/core.js'
import { ResultadoPedido } from '../componentes/Estados.jsx'
import BotaoSubscrever from '../componentes/BotaoSubscrever.jsx'
import { EstadoViagem } from '../componentes/Etiquetas.jsx'
import { HoraDeServico } from '../componentes/Hora.jsx'
import NivelLotacao from '../componentes/NivelLotacao.jsx'
import Ocupacao from '../componentes/Ocupacao.jsx'
import Passagens from '../componentes/Passagens.jsx'
import { usePedido } from '../hooks/usePedido.js'
import { caminhos } from '../utils/caminhos.js'
import { dataLegivel, hojeEmLisboa } from '../utils/horas.js'

export default function Viagem() {
  const { viagemId } = useParams()
  const [query] = useSearchParams()
  const data = query.get('data') ?? hojeEmLisboa()
  const carregar = useCallback(
    (sinal) => obterViagem(viagemId, data, { sinal }),
    [viagemId, data],
  )
  const pedido = usePedido(carregar)

  return (
    <>
      <title>{`Viagem ${viagemId} · MetroIsJustABus`}</title>
      <h1>Viagem {viagemId}</h1>
      <ResultadoPedido
        pedido={pedido}
        naoEncontrado="Esta viagem não foi encontrada nesta data."
        mostrarDetalhe
        voltar={{ para: caminhos.linhas(), texto: 'Ver as linhas e os horários' }}
      >
        {(viagem) => (
          <>
            <dl className="detalhes">
              <dt>Linha</dt>
              <dd>
                <Link to={caminhos.linha(viagem.linha_id, viagem.data)}>{viagem.linha_id}</Link>
              </dd>
              <dt>Dia de serviço</dt>
              <dd>{dataLegivel(viagem.data)}</dd>
              <dt>Partida</dt>
              <dd className={`viagem-${viagem.estado}`}>
                <HoraDeServico hora={viagem.partida} />
              </dd>
              <dt>Estado</dt>
              <dd>
                <EstadoViagem estado={viagem.estado} atrasoMinutos={viagem.atraso_minutos} />
              </dd>
            </dl>
            <NivelLotacao viagemId={viagemId} data={viagem.data} />
            <BotaoSubscrever tipo="viagem" alvoId={viagemId} />
            <section aria-labelledby="titulo-passagens" className={`viagem-${viagem.estado}`}>
              <h2 id="titulo-passagens">Passagens nas paragens</h2>
              {viagem.atraso_minutos > 0 && <p>As horas já incluem o atraso.</p>}
              <Passagens passagens={viagem.passagens} />
            </section>
          </>
        )}
      </ResultadoPedido>
      <Ocupacao viagemId={viagemId} />
    </>
  )
}
