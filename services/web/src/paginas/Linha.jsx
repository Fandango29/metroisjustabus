// RF-02 e RF-04 (com o RF-08): paragens de uma linha pela ordem do percurso e horário para
// uma data (por omissão, hoje em Lisboa). A data fica na query string (?data=AAAA-MM-DD).
import { useCallback } from 'react'
import { Link, useParams, useSearchParams } from 'react-router'
import { obterHorario, obterLinhas, obterParagensDaLinha } from '../api/core.js'
import { Erro, ResultadoPedido, Vazio } from '../componentes/Estados.jsx'
import BotaoSubscrever from '../componentes/BotaoSubscrever.jsx'
import { EstadoViagem } from '../componentes/Etiquetas.jsx'
import { HoraDeServico } from '../componentes/Hora.jsx'
import Passagens from '../componentes/Passagens.jsx'
import { usePedido } from '../hooks/usePedido.js'
import { caminhos } from '../utils/caminhos.js'
import { dataLegivel, dataValida, hojeEmLisboa } from '../utils/horas.js'

const NAO_ENCONTRADA = 'Esta linha não existe ou não está ativa.'
const VOLTAR = { para: caminhos.linhas(), texto: 'Ver todas as linhas' }

export default function Linha() {
  const { linhaId } = useParams()
  const [query, setQuery] = useSearchParams()
  const data = query.get('data') ?? hojeEmLisboa()

  const carregarLinha = useCallback(
    async (sinal) => {
      // O nome vem da lista de linhas; se essa falhar, a página mostra só o ID
      const [paragens, linhas] = await Promise.all([
        obterParagensDaLinha(linhaId, { sinal }),
        obterLinhas({ sinal }).catch(() => []),
      ])
      return { paragens, nome: linhas.find((linha) => linha.id === linhaId)?.nome ?? null }
    },
    [linhaId],
  )
  const carregarHorario = useCallback(
    (sinal) => obterHorario(linhaId, data, { sinal }),
    [linhaId, data],
  )
  const linha = usePedido(carregarLinha)
  const horario = usePedido(carregarHorario)

  const titulo = linha.dados?.nome ? `Linha ${linhaId}: ${linha.dados.nome}` : `Linha ${linhaId}`

  if (linha.erro?.tipo === 'nao_encontrado') {
    return (
      <>
        <title>Linha não encontrada · MetroIsJustABus</title>
        <h1>Linha {linhaId}</h1>
        <Erro erro={linha.erro} naoEncontrado={NAO_ENCONTRADA} voltar={VOLTAR} />
      </>
    )
  }

  return (
    <>
      <title>{`${titulo} · MetroIsJustABus`}</title>
      <h1>{titulo}</h1>
      <p>
        <Link to={caminhos.perturbacoes({ linha: linhaId })}>Perturbações desta linha</Link>
      </p>

      <BotaoSubscrever tipo="linha" alvoId={linhaId} />

      <section aria-labelledby="titulo-paragens">
        <h2 id="titulo-paragens">Paragens</h2>
        <ResultadoPedido pedido={linha} naoEncontrado={NAO_ENCONTRADA} voltar={VOLTAR}>
          {({ paragens }) =>
            paragens.length === 0 ? (
              <Vazio>Esta linha ainda não tem paragens.</Vazio>
            ) : (
              <ol className="lista-paragens">
                {paragens.map((paragem) => (
                  <li key={paragem.id}>
                    <Link to={caminhos.paragem(paragem.id)}>{paragem.nome}</Link>
                  </li>
                ))}
              </ol>
            )
          }
        </ResultadoPedido>
      </section>

      <section aria-labelledby="titulo-horario">
        <h2 id="titulo-horario">Horário</h2>
        <form className="formulario" onSubmit={(evento) => evento.preventDefault()}>
          <label htmlFor="data-horario">Data</label>
          <input
            id="data-horario"
            type="date"
            value={dataValida(data) ? data : ''}
            onChange={(evento) => {
              if (dataValida(evento.target.value)) setQuery({ data: evento.target.value })
            }}
          />
        </form>
        <ResultadoPedido pedido={horario} naoEncontrado={NAO_ENCONTRADA} voltar={VOLTAR}>
          {(dados) => <Horario horario={dados} />}
        </ResultadoPedido>
      </section>
    </>
  )
}

function Horario({ horario }) {
  return (
    <>
      <p>
        {dataLegivel(horario.data)}: {horario.tipo_dia.nome}
      </p>
      {horario.viagens.length === 0 ? (
        <Vazio>Não há viagens desta linha nesta data.</Vazio>
      ) : (
        <ol className="lista-viagens">
          {horario.viagens.map((viagem) => (
            <li key={viagem.id} className={`viagem viagem-${viagem.estado}`}>
              <div className="viagem-resumo">
                <span>
                  Partida <HoraDeServico hora={viagem.partida} />
                </span>
                <EstadoViagem estado={viagem.estado} atrasoMinutos={viagem.atraso_minutos} />
                <Link
                  to={caminhos.viagem(viagem.id, horario.data)}
                  aria-label={`Ver viagem ${viagem.id}`}
                >
                  Ver viagem
                </Link>
              </div>
              <details>
                <summary>Passagens nas paragens</summary>
                <Passagens passagens={viagem.passagens} />
              </details>
            </li>
          ))}
        </ol>
      )}
    </>
  )
}
