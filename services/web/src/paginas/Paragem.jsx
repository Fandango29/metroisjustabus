// RF-03 e RF-05 (com o RF-08): uma paragem, as linhas que a servem e as próximas passagens.
import { useCallback } from 'react'
import { Link, useParams } from 'react-router'
import { obterParagem, obterProximasPassagens } from '../api/core.js'
import { Erro, ResultadoPedido, Vazio } from '../componentes/Estados.jsx'
import BotaoSubscrever from '../componentes/BotaoSubscrever.jsx'
import { EstadoViagem, ParagemNaoServida } from '../componentes/Etiquetas.jsx'
import { HoraDeInstante } from '../componentes/Hora.jsx'
import { usePedido } from '../hooks/usePedido.js'
import { caminhos } from '../utils/caminhos.js'

const NAO_ENCONTRADA = 'Esta paragem não existe.'
const VOLTAR = { para: caminhos.linhas(), texto: 'Ver as linhas e as suas paragens' }

export default function Paragem() {
  const { paragemId } = useParams()
  const carregarParagem = useCallback((sinal) => obterParagem(paragemId, { sinal }), [paragemId])
  const carregarPassagens = useCallback(
    (sinal) => obterProximasPassagens(paragemId, { sinal }),
    [paragemId],
  )
  const paragem = usePedido(carregarParagem)
  const passagens = usePedido(carregarPassagens)

  if (paragem.erro?.tipo === 'nao_encontrado') {
    return (
      <>
        <title>Paragem não encontrada · MetroIsJustABus</title>
        <h1>Paragem {paragemId}</h1>
        <Erro erro={paragem.erro} naoEncontrado={NAO_ENCONTRADA} voltar={VOLTAR} />
      </>
    )
  }

  const titulo = paragem.dados?.nome ?? `Paragem ${paragemId}`
  const nomesDasLinhas = Object.fromEntries(
    (paragem.dados?.linhas ?? []).map((linha) => [linha.id, linha.nome]),
  )

  return (
    <>
      <title>{`${titulo} · MetroIsJustABus`}</title>
      <h1>{titulo}</h1>
      <p>
        <Link to={caminhos.perturbacoes({ paragem: paragemId })}>Perturbações nesta paragem</Link>
      </p>

      <BotaoSubscrever tipo="paragem" alvoId={paragemId} />

      <section aria-labelledby="titulo-linhas">
        <h2 id="titulo-linhas">Linhas que servem esta paragem</h2>
        <ResultadoPedido pedido={paragem} naoEncontrado={NAO_ENCONTRADA}>
          {(dados) =>
            dados.linhas.length === 0 ? (
              <Vazio>Nenhuma linha ativa serve esta paragem.</Vazio>
            ) : (
              <ul className="lista-ligacoes">
                {dados.linhas.map((linha) => (
                  <li key={linha.id}>
                    <Link to={caminhos.linha(linha.id)}>
                      <span className="id-linha">{linha.id}</span> {linha.nome}
                    </Link>
                  </li>
                ))}
              </ul>
            )
          }
        </ResultadoPedido>
      </section>

      <section aria-labelledby="titulo-passagens">
        <h2 id="titulo-passagens">Próximas passagens</h2>
        <ResultadoPedido
          pedido={passagens}
          vazio="Não há mais passagens nesta paragem hoje."
          naoEncontrado={NAO_ENCONTRADA}
        >
          {(lista) => (
            <ol className="lista-viagens">
              {lista.map((passagem) => (
                <li
                  key={`${passagem.viagem_id}-${passagem.data_servico}`}
                  className={`viagem viagem-${passagem.estado}`}
                >
                  <div className="viagem-resumo">
                    <HoraDeInstante
                      instante={passagem.hora_prevista}
                      dataServico={passagem.data_servico}
                    />
                    <span>
                      <span className="id-linha">{passagem.linha_id}</span>{' '}
                      {nomesDasLinhas[passagem.linha_id] ?? ''}
                    </span>
                    <EstadoViagem estado={passagem.estado} atrasoMinutos={passagem.atraso_minutos} />
                    {passagem.servida === false && <ParagemNaoServida />}
                    <Link
                      to={caminhos.viagem(passagem.viagem_id, passagem.data_servico)}
                      aria-label={`Ver viagem ${passagem.viagem_id}`}
                    >
                      Ver viagem
                    </Link>
                  </div>
                </li>
              ))}
            </ol>
          )}
        </ResultadoPedido>
      </section>
    </>
  )
}
