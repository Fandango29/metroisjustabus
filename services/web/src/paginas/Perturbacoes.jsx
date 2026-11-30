// RF-12: perturbações ativas e planeadas, com filtros por linha e paragem na query string
// (?linha=L1&paragem=P02). A descrição é texto livre do staff: entra sempre como texto (o
// React escapa-o), nunca como HTML.
import { useCallback } from 'react'
import { Link, useSearchParams } from 'react-router'
import {
  obterLinhas,
  obterParagem,
  obterParagensDaLinha,
  obterPerturbacoes,
} from '../api/core.js'
import { ResultadoPedido } from '../componentes/Estados.jsx'
import { EstadoPerturbacao } from '../componentes/Etiquetas.jsx'
import { usePedido } from '../hooks/usePedido.js'
import { caminhos } from '../utils/caminhos.js'
import { dataHoraDeInstante } from '../utils/horas.js'

const TIPOS = {
  atraso: 'Atraso',
  cancelamento: 'Cancelamento',
  desvio: 'Desvio',
  outro: 'Outra perturbação',
}

export default function Perturbacoes() {
  const [query, setQuery] = useSearchParams()
  const linha = query.get('linha') ?? ''
  const paragem = query.get('paragem') ?? ''

  const carregarPerturbacoes = useCallback(
    (sinal) => obterPerturbacoes({ linha, paragem }, { sinal }),
    [linha, paragem],
  )
  // As opções dos filtros: as linhas, e as paragens da linha escolhida (o Core não tem uma
  // lista de todas as paragens). Uma paragem vinda do endereço sem linha mostra o seu nome.
  const carregarOpcoes = useCallback(
    async (sinal) => {
      const [linhas, paragens, escolhida] = await Promise.all([
        obterLinhas({ sinal }),
        linha ? obterParagensDaLinha(linha, { sinal }).catch(() => []) : [],
        paragem ? obterParagem(paragem, { sinal }).catch(() => null) : null,
      ])
      const opcoesParagem = paragens.map(({ id, nome }) => ({ id, nome }))
      if (paragem && !opcoesParagem.some(({ id }) => id === paragem)) {
        opcoesParagem.unshift({ id: paragem, nome: escolhida?.nome ?? paragem })
      }
      return { linhas, paragens: opcoesParagem }
    },
    [linha, paragem],
  )
  const perturbacoes = usePedido(carregarPerturbacoes)
  const opcoes = usePedido(carregarOpcoes)
  const nomesDasLinhas = Object.fromEntries(
    (opcoes.dados?.linhas ?? []).map(({ id, nome }) => [id, nome]),
  )

  const filtrar = (novos) => {
    const filtros = { linha, paragem, ...novos }
    setQuery(Object.fromEntries(Object.entries(filtros).filter(([, valor]) => valor)))
  }

  return (
    <>
      <title>Perturbações · MetroIsJustABus</title>
      <h1>Perturbações</h1>
      <p>Perturbações ativas e planeadas na rede. As já encerradas não aparecem.</p>

      <form
        className="formulario filtros"
        aria-label="Filtrar perturbações"
        onSubmit={(evento) => evento.preventDefault()}
      >
        <div className="campo">
          <label htmlFor="filtro-linha">Linha</label>
          <select
            id="filtro-linha"
            value={linha}
            // Mudar de linha tira a paragem, que pode não ser dessa linha
            onChange={(evento) => filtrar({ linha: evento.target.value, paragem: '' })}
          >
            <option value="">Todas as linhas</option>
            {linha && !nomesDasLinhas[linha] && <option value={linha}>{linha}</option>}
            {(opcoes.dados?.linhas ?? []).map(({ id, nome }) => (
              <option key={id} value={id}>
                {id} {nome}
              </option>
            ))}
          </select>
        </div>
        <div className="campo">
          <label htmlFor="filtro-paragem">Paragem</label>
          <select
            id="filtro-paragem"
            value={paragem}
            disabled={!linha && !paragem}
            aria-describedby="ajuda-paragem"
            onChange={(evento) => filtrar({ paragem: evento.target.value })}
          >
            <option value="">Todas as paragens</option>
            {(opcoes.dados?.paragens ?? []).map(({ id, nome }) => (
              <option key={id} value={id}>
                {nome}
              </option>
            ))}
          </select>
          <p id="ajuda-paragem" className="ajuda">
            Escolha primeiro a linha para ver as suas paragens.
          </p>
        </div>
        {(linha || paragem) && (
          <button type="button" className="botao" onClick={() => setQuery({})}>
            Limpar filtros
          </button>
        )}
      </form>

      <ResultadoPedido
        pedido={perturbacoes}
        vazio={
          linha || paragem
            ? 'Não há perturbações ativas nem planeadas com estes filtros.'
            : 'Não há perturbações ativas nem planeadas.'
        }
      >
        {(lista) => (
          <ul className="lista-perturbacoes">
            {lista.map((perturbacao) => (
              <li key={perturbacao.id}>
                <Perturbacao perturbacao={perturbacao} nomesDasLinhas={nomesDasLinhas} />
              </li>
            ))}
          </ul>
        )}
      </ResultadoPedido>
    </>
  )
}

function Ambito({ ambito, elementoId, nomesDasLinhas }) {
  if (ambito === 'periodo' || !elementoId) return 'Toda a rede'
  if (ambito === 'linha') {
    const nome = nomesDasLinhas[elementoId]
    return (
      <Link to={caminhos.linha(elementoId)}>
        Linha {elementoId}
        {nome ? `: ${nome}` : ''}
      </Link>
    )
  }
  if (ambito === 'paragem') {
    return <Link to={caminhos.paragem(elementoId)}>Paragem {elementoId}</Link>
  }
  return `Viagem ${elementoId}`
}

function Perturbacao({ perturbacao, nomesDasLinhas }) {
  const naoServidas = perturbacao.paragens_nao_servidas ?? []
  return (
    <article className={`perturbacao perturbacao-${perturbacao.estado}`}>
      <h2>{TIPOS[perturbacao.tipo] ?? 'Perturbação'}</h2>
      <p>
        <EstadoPerturbacao estado={perturbacao.estado} />
      </p>
      <p className="descricao">{perturbacao.descricao}</p>
      <dl className="detalhes">
        <dt>Afeta</dt>
        <dd>
          <Ambito
            ambito={perturbacao.ambito}
            elementoId={perturbacao.elemento_id}
            nomesDasLinhas={nomesDasLinhas}
          />
        </dd>
        <dt>Início</dt>
        <dd>{dataHoraDeInstante(perturbacao.inicio)}</dd>
        <dt>Fim previsto</dt>
        <dd>
          {perturbacao.fim_previsto
            ? dataHoraDeInstante(perturbacao.fim_previsto)
            : 'Sem fim previsto'}
        </dd>
        {perturbacao.atraso_minutos > 0 && (
          <>
            <dt>Atraso</dt>
            <dd>{perturbacao.atraso_minutos} min</dd>
          </>
        )}
        {naoServidas.length > 0 && (
          <>
            <dt>Paragens não servidas</dt>
            <dd>
              <ul className="lista-simples">
                {naoServidas.map((id) => (
                  <li key={id}>
                    <Link to={caminhos.paragem(id)}>Paragem {id}</Link>
                  </li>
                ))}
              </ul>
            </dd>
          </>
        )}
      </dl>
    </article>
  )
}
