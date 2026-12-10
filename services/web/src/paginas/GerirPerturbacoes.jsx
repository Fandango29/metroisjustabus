// RF-10, RF-11 (#161): o staff regista, altera e encerra perturbações. Só dentro de uma
// RotaProtegida papel="staff"; o Core valida sempre o token e o papel (RNF-09).
//
// As ativas e planeadas são a consulta do RF-12. As não encerradas com o fim previsto já
// passado não vêm aí: tiram-se do histórico (RF-14), percorrendo as páginas todas. A descrição
// é texto livre do staff: entra sempre como texto, nunca como HTML.
import { useRef, useState } from 'react'
import { ErroApi } from '../api/cliente.js'
import {
  obterHistoricoPerturbacoes,
  obterLinhas,
  obterParagens,
  obterPerturbacoes,
} from '../api/core.js'
import { alterarPerturbacao, criarPerturbacao, encerrarPerturbacao } from '../api/gestao.js'
import AmbitoPerturbacao from '../componentes/AmbitoPerturbacao.jsx'
import { Erro, ResultadoPedido } from '../componentes/Estados.jsx'
import { EstadoPerturbacao } from '../componentes/Etiquetas.jsx'
import { Mensagem } from '../componentes/gestao/Comuns.jsx'
import CamposPerturbacao from '../componentes/gestao/FormularioPerturbacao.jsx'
import { useEscrita } from '../hooks/useEscrita.js'
import { usePedido } from '../hooks/usePedido.js'
import { dataHoraDeInstante } from '../utils/horas.js'
import {
  corpoDeAlteracao,
  corpoDeRegisto,
  FORMULARIO_VAZIO,
  formularioDe,
  problemaDoFormulario,
} from '../utils/perturbacaoFormulario.js'
import { TIPOS_PERTURBACAO } from '../utils/perturbacoes.js'

// O máximo que o histórico aceita
const PAGINA_DO_HISTORICO = 100

async function carregarPorEncerrar(sinal) {
  const encontradas = []
  let pagina = 1
  let resposta
  do {
    resposta = await obterHistoricoPerturbacoes({ limite: PAGINA_DO_HISTORICO, pagina }, { sinal })
    encontradas.push(...resposta.itens.filter((p) => !p.encerrada_em))
    pagina += 1
  } while (resposta.tem_seguinte)
  return encontradas
}

const carregarAtuais = (sinal) => obterPerturbacoes({}, { sinal })

async function carregarListas(sinal) {
  const [linhas, paragens] = await Promise.all([obterLinhas({ sinal }), obterParagens({ sinal })])
  return { linhas, paragens }
}

// Mantém o que já se mostrou enquanto se recarrega, para o formulário e os botões não
// desaparecerem depois de uma escrita
function useRecarregavel(carregar) {
  const pedido = usePedido(carregar)
  const [guardados, setGuardados] = useState(null)
  if (pedido.dados && pedido.dados !== guardados) setGuardados(pedido.dados)
  if (!guardados || pedido.erro) return pedido
  return { ...pedido, aCarregar: false, dados: guardados }
}

// O 404 de uma escrita traz a frase do Core ("Perturbação não encontrada")
const comFraseNo404 = (promessa) =>
  promessa.catch((erro) => {
    if (erro.tipo === 'nao_encontrado' && erro.mensagem) {
      throw new ErroApi('invalido', erro.mensagem)
    }
    throw erro
  })

export default function GerirPerturbacoes() {
  const atuais = useRecarregavel(carregarAtuais)
  const porEncerrar = useRecarregavel(carregarPorEncerrar)
  const listas = useRecarregavel(carregarListas)
  const [valor, setValor] = useState(FORMULARIO_VAZIO)
  const [emAlteracao, setEmAlteracao] = useState(null)
  const escrita = useEscrita()
  const titulo = useRef(null)

  const nomesDasLinhas = Object.fromEntries(
    (listas.dados?.linhas ?? []).map(({ id, nome }) => [id, nome]),
  )

  function recarregar() {
    atuais.tentarDeNovo()
    porEncerrar.tentarDeNovo()
  }

  function limpar() {
    setValor(FORMULARIO_VAZIO)
    setEmAlteracao(null)
  }

  function abrirAlteracao(perturbacao) {
    setValor(formularioDe(perturbacao))
    setEmAlteracao(perturbacao)
    titulo.current?.focus()
  }

  async function guardar(evento) {
    evento.preventDefault()
    const problema = problemaDoFormulario(valor)
    if (problema) {
      escrita.avisar(problema)
      return
    }
    let acao = () => criarPerturbacao(corpoDeRegisto(valor))
    let sucesso = 'Perturbação registada.'
    if (emAlteracao) {
      const alteracoes = corpoDeAlteracao(valor, emAlteracao)
      if (Object.keys(alteracoes).length === 0) {
        escrita.avisar('Não mudou nada: altere pelo menos um campo.')
        return
      }
      acao = () => alterarPerturbacao(emAlteracao.id, alteracoes)
      sucesso = 'Perturbação alterada.'
    }
    if (await escrita.executar(() => comFraseNo404(acao()), sucesso)) limpar()
    // Também depois de um erro: um 404 ou um 409 querem dizer que a lista está desatualizada
    recarregar()
  }

  async function encerrar(perturbacao) {
    const feito = await escrita.executar(
      () => comFraseNo404(encerrarPerturbacao(perturbacao.id)),
      'Perturbação encerrada.',
    )
    if (feito && emAlteracao?.id === perturbacao.id) limpar()
    recarregar()
  }

  const comAcoes = { nomesDasLinhas, desativado: escrita.aEnviar, aoEncerrar: encerrar }

  return (
    <>
      <title>Gerir perturbações · MetroIsJustABus</title>
      <h1>Gerir perturbações</h1>
      <p>
        Cada registo, alteração ou encerramento é publicado logo. As datas são em hora de Lisboa.
        Nada se apaga: as encerradas ficam no histórico.
      </p>

      <section className="cartao" aria-labelledby="titulo-formulario-perturbacao">
        <h2 id="titulo-formulario-perturbacao" ref={titulo} tabIndex={-1}>
          {emAlteracao ? `Alterar a perturbação ${emAlteracao.id}` : 'Nova perturbação'}
        </h2>
        {listas.dados ? (
          <form className="formulario" onSubmit={guardar} noValidate>
            <CamposPerturbacao
              valor={valor}
              aoMudar={setValor}
              linhas={listas.dados.linhas}
              paragens={listas.dados.paragens}
            />
            <button type="submit" className="botao" disabled={escrita.aEnviar}>
              {emAlteracao ? 'Guardar alterações' : 'Registar perturbação'}
            </button>
            {emAlteracao && (
              <button type="button" className="botao botao-secundario" onClick={limpar}>
                Cancelar a alteração
              </button>
            )}
          </form>
        ) : (
          <ResultadoPedido pedido={listas}>{() => null}</ResultadoPedido>
        )}
        <Mensagem mensagem={escrita.mensagem} />
      </section>

      <section aria-labelledby="titulo-atuais">
        <h2 id="titulo-atuais">Ativas e planeadas</h2>
        <ResultadoPedido pedido={atuais} vazio="Não há perturbações ativas nem planeadas.">
          {(lista) => (
            <ul className="lista-perturbacoes">
              {lista.map((p) => (
                <li key={p.id}>
                  <Cartao perturbacao={p} aoAlterar={abrirAlteracao} {...comAcoes} />
                </li>
              ))}
            </ul>
          )}
        </ResultadoPedido>
      </section>

      <section aria-labelledby="titulo-por-encerrar">
        <h2 id="titulo-por-encerrar">Por encerrar (fim previsto já passou)</h2>
        {porEncerrar.erro ? (
          <Erro erro={porEncerrar.erro} tentarDeNovo={porEncerrar.tentarDeNovo} />
        ) : (
          <ResultadoPedido pedido={porEncerrar} vazio="Não há perturbações por encerrar.">
            {(lista) => (
              <ul className="lista-perturbacoes">
                {lista.map((p) => (
                  <li key={p.id}>
                    <Cartao perturbacao={p} {...comAcoes} />
                  </li>
                ))}
              </ul>
            )}
          </ResultadoPedido>
        )}
      </section>
    </>
  )
}

function Cartao({ perturbacao, nomesDasLinhas, desativado, aoAlterar, aoEncerrar }) {
  const [aConfirmar, setAConfirmar] = useState(false)
  const { id } = perturbacao
  const naoServidas = perturbacao.paragens_nao_servidas ?? []
  return (
    <article className="perturbacao" aria-label={`Perturbação ${id}`}>
      <h3>{TIPOS_PERTURBACAO[perturbacao.tipo] ?? 'Perturbação'}</h3>
      {perturbacao.estado && (
        <p>
          <EstadoPerturbacao estado={perturbacao.estado} />
        </p>
      )}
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
        {perturbacao.atraso_minutos > 0 && (
          <>
            <dt>Atraso</dt>
            <dd>{perturbacao.atraso_minutos} min</dd>
          </>
        )}
        {naoServidas.length > 0 && (
          <>
            <dt>Paragens não servidas</dt>
            <dd>{naoServidas.join(', ')}</dd>
          </>
        )}
      </dl>
      <p className="formulario">
        {aoAlterar && (
          <button
            type="button"
            className="botao botao-secundario"
            aria-label={`Alterar a perturbação ${id}`}
            onClick={() => aoAlterar(perturbacao)}
          >
            Alterar
          </button>
        )}
        {aConfirmar ? (
          <span
            className="confirmacao"
            role="group"
            aria-label={`Confirmar o encerramento da perturbação ${id}`}
          >
            <span className="ajuda">Uma perturbação encerrada já não se altera.</span>
            <button
              type="button"
              className="botao"
              disabled={desativado}
              onClick={async () => {
                await aoEncerrar(perturbacao)
                setAConfirmar(false)
              }}
            >
              Confirmar encerramento
            </button>
            <button
              type="button"
              className="botao botao-secundario"
              onClick={() => setAConfirmar(false)}
            >
              Cancelar
            </button>
          </span>
        ) : (
          <button
            type="button"
            className="botao botao-secundario"
            disabled={desativado}
            aria-label={`Encerrar a perturbação ${id}`}
            onClick={() => setAConfirmar(true)}
          >
            Encerrar
          </button>
        )}
      </p>
    </article>
  )
}
