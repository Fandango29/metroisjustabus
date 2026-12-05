// RF-14: histórico das perturbações passadas (encerradas ou com o fim previsto já passado),
// para o staff. Só dentro de uma RotaProtegida papel="staff". O filtro por linha e a página
// ficam no URL (?linha_id=L1&pagina=2). A descrição é texto livre do staff: entra sempre como
// texto (o React escapa-o), nunca como HTML.
import { useCallback } from 'react'
import { useSearchParams } from 'react-router'
import { obterHistoricoPerturbacoes, obterLinhas } from '../api/core.js'
import AmbitoPerturbacao from '../componentes/AmbitoPerturbacao.jsx'
import { ResultadoPedido, Vazio } from '../componentes/Estados.jsx'
import { usePedido } from '../hooks/usePedido.js'
import { dataHoraDeInstante } from '../utils/horas.js'
import { TIPOS_PERTURBACAO } from '../utils/perturbacoes.js'

const LIMITE = 20

const lerPagina = (texto) => (/^[1-9]\d{0,5}$/.test(texto ?? '') ? Number(texto) : 1)

export default function HistoricoPerturbacoes() {
  const [params, setParams] = useSearchParams()
  const linha = params.get('linha_id') ?? ''
  const pagina = lerPagina(params.get('pagina'))

  const carregar = useCallback(
    (sinal) => obterHistoricoPerturbacoes({ linha_id: linha, limite: LIMITE, pagina }, { sinal }),
    [linha, pagina],
  )
  const carregarLinhas = useCallback((sinal) => obterLinhas({ sinal }), [])
  const historico = usePedido(carregar)
  const linhas = usePedido(carregarLinhas)
  const nomesDasLinhas = Object.fromEntries(
    (linhas.dados ?? []).map(({ id, nome }) => [id, nome]),
  )

  function irPara({ linha_id = linha, pagina: nova = 1 }) {
    const novos = {}
    if (linha_id) novos.linha_id = linha_id
    if (nova > 1) novos.pagina = String(nova)
    setParams(novos)
  }

  return (
    <>
      <title>Histórico de perturbações · MetroIsJustABus</title>
      <h1>Histórico de perturbações</h1>
      <p>Perturbações encerradas ou já terminadas, da mais recente para a mais antiga.</p>

      <form
        className="formulario filtros"
        aria-label="Filtrar o histórico"
        onSubmit={(evento) => evento.preventDefault()}
      >
        <div className="campo">
          <label htmlFor="historico-linha">Linha</label>
          <select
            id="historico-linha"
            value={linha}
            onChange={(evento) => irPara({ linha_id: evento.target.value })}
          >
            <option value="">Todas as linhas</option>
            {linha && !nomesDasLinhas[linha] && <option value={linha}>{linha}</option>}
            {(linhas.dados ?? []).map(({ id, nome }) => (
              <option key={id} value={id}>
                {id} {nome}
              </option>
            ))}
          </select>
        </div>
      </form>

      <ResultadoPedido pedido={historico} textoACarregar="A carregar o histórico…">
        {(resposta) =>
          resposta.itens.length === 0 ? (
            <Vazio>
              {linha ? 'Sem perturbações passadas nesta linha.' : 'Sem perturbações passadas.'}
            </Vazio>
          ) : (
            <>
              <ul className="lista-perturbacoes">
                {resposta.itens.map((perturbacao) => (
                  <li key={perturbacao.id}>
                    <Passada perturbacao={perturbacao} nomesDasLinhas={nomesDasLinhas} />
                  </li>
                ))}
              </ul>
              <nav className="paginacao" aria-label="Páginas de resultados">
                <button
                  type="button"
                  className="botao"
                  disabled={pagina <= 1}
                  onClick={() => irPara({ pagina: pagina - 1 })}
                >
                  Mais recentes
                </button>
                <span>Página {resposta.pagina}</span>
                <button
                  type="button"
                  className="botao"
                  disabled={!resposta.tem_seguinte}
                  onClick={() => irPara({ pagina: pagina + 1 })}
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

function Passada({ perturbacao, nomesDasLinhas }) {
  return (
    <article className="perturbacao">
      <h2>{TIPOS_PERTURBACAO[perturbacao.tipo] ?? 'Perturbação'}</h2>
      <p className="descricao">{perturbacao.descricao}</p>
      <dl className="detalhes">
        <dt>Afeta</dt>
        <dd>
          <AmbitoPerturbacao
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
        <dt>Encerrada</dt>
        <dd>
          {perturbacao.encerrada_em
            ? dataHoraDeInstante(perturbacao.encerrada_em)
            : 'Não: terminou no fim previsto'}
        </dd>
        {perturbacao.atraso_minutos > 0 && (
          <>
            <dt>Atraso</dt>
            <dd>{perturbacao.atraso_minutos} min</dd>
          </>
        )}
      </dl>
    </article>
  )
}
