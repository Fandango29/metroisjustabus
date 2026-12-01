// RF-22, RF-23: o passageiro escolhe o tipo e confirma a compra (pagamento simulado, A-10).
// Só dentro de uma RotaProtegida papel="passageiro"; o Bilhetes valida sempre o token.
//
// Chave de idempotência (RF-23): uma por tentativa de compra, gerada no primeiro clique e
// guardada só em memória (um ref: nunca no storage nem no URL). Depois de uma falha de rede,
// do tempo limite ou de um erro do servidor, a compra pode ter sido feita: "Tentar de novo"
// repete com a mesma chave, e o Bilhetes devolve o mesmo bilhete em vez de comprar outro. A
// tentativa acaba com uma resposta certa (bilhete, 402, 404, 409) ou ao mudar de tipo.
//
// O código do bilhete não aparece aqui: só no detalhe, que se abre pelo ID (sem o passar no
// state do router, que o browser guarda no histórico).
import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import {
  chaveContinuaDepoisDe,
  comprarBilhete,
  gerarChaveIdempotencia,
  obterTiposBilhete,
} from '../api/bilhetes.js'
import { Erro, ResultadoPedido } from '../componentes/Estados.jsx'
import { EstadoBilhete } from '../componentes/Etiquetas.jsx'
import { usePedido } from '../hooks/usePedido.js'
import { precoEmEuros, textoValidade, textoViagens } from '../utils/bilhetes.js'
import { caminhos } from '../utils/caminhos.js'

const MENSAGENS_DE_ERRO = {
  pagamento_recusado: 'O pagamento foi recusado e o bilhete não foi emitido. Pode tentar de novo.',
  conflito:
    'Não foi possível comprar: este tipo de bilhete já não está à venda, ou este pedido já ' +
    'tinha sido usado noutra compra. Confirme o tipo e tente de novo.',
  nao_encontrado: 'Este tipo de bilhete não existe ou já não está à venda.',
  sem_resposta:
    'Não foi possível confirmar a compra. Verifique a ligação e tente de novo: se o pedido ' +
    'anterior tiver chegado, não é comprado um segundo bilhete.',
}

export default function Comprar() {
  const [query, setQuery] = useSearchParams()
  const tipoId = query.get('tipo') ?? ''
  const carregar = useCallback((sinal) => obterTiposBilhete({ sinal }), [])
  const tipos = usePedido(carregar)

  const chave = useRef(null)
  const aComprar = useRef(false)
  const [emCurso, setEmCurso] = useState(false)
  const [resultado, setResultado] = useState(null)
  const zonaResultado = useRef(null)

  // O resultado de uma compra (bilhete ou erro) recebe o foco, para o leitor de ecrã o ler
  useEffect(() => {
    if (resultado) zonaResultado.current?.focus()
  }, [resultado])

  const escolher = (novoId) => {
    // Outro tipo é outra tentativa de compra: chave nova
    chave.current = null
    setResultado(null)
    setQuery({ tipo: novoId }, { replace: true })
  }

  const recomecar = () => {
    chave.current = null
    setResultado(null)
  }

  const comprar = async (tipo) => {
    // Guarda síncrona: um segundo clique antes de o botão ficar desativado não faz nada
    if (aComprar.current) return
    aComprar.current = true
    setEmCurso(true)
    setResultado(null)
    chave.current ??= gerarChaveIdempotencia()
    try {
      const { estado, dados } = await comprarBilhete(tipo.id, chave.current)
      chave.current = null
      setResultado({ bilhete: dados, repetido: estado === 200, tipo })
    } catch (erro) {
      if (!chaveContinuaDepoisDe(erro)) chave.current = null
      setResultado({ erro })
      // Um tipo desativado entretanto deixa de aparecer na lista
      if (erro?.tipo === 'conflito') tipos.tentarDeNovo()
    } finally {
      aComprar.current = false
      setEmCurso(false)
    }
  }

  return (
    <>
      <title>Comprar bilhete · MetroIsJustABus</title>
      <h1>Comprar bilhete</h1>
      <p>
        <Link to={caminhos.tiposBilhete()}>Ver os tipos de bilhete e as condições</Link>
      </p>

      <ResultadoPedido pedido={tipos} vazio="De momento não há bilhetes à venda.">
        {(lista) => {
          const tipo = lista.find(({ id }) => id === tipoId)
          if (resultado?.bilhete) {
            return (
              <Comprado
                resultado={resultado}
                zona={zonaResultado}
                aoComprarOutro={recomecar}
              />
            )
          }
          const pendente = resultado?.erro && chaveContinuaDepoisDe(resultado.erro)
          return (
            <form
              className="compra"
              aria-label="Comprar bilhete"
              onSubmit={(evento) => {
                evento.preventDefault()
                if (tipo) comprar(tipo)
              }}
            >
              <fieldset className="escolha-tipo" disabled={emCurso}>
                <legend>Tipo de bilhete</legend>
                {lista.map((opcao) => (
                  <label key={opcao.id} className="opcao">
                    <input
                      type="radio"
                      name="tipo"
                      value={opcao.id}
                      checked={opcao.id === tipoId}
                      onChange={() => escolher(opcao.id)}
                    />
                    <span>
                      {opcao.nome} · {precoEmEuros(opcao.preco_centimos)}
                    </span>
                  </label>
                ))}
              </fieldset>

              {/* Fora do resumo: um 409 recarrega a lista, e o tipo pode já não estar nela */}
              {resultado?.erro && <ErroDaCompra erro={resultado.erro} zona={zonaResultado} />}

              {tipoId && !tipo && !resultado?.erro && (
                <p className="estado estado-erro" role="alert">
                  O tipo de bilhete escolhido não existe ou já não está à venda. Escolha outro.
                </p>
              )}

              {tipo ? (
                <>
                  <h2>Resumo</h2>
                  <dl className="detalhes">
                    <dt>Bilhete</dt>
                    <dd>{tipo.nome}</dd>
                    <dt>Viagens</dt>
                    <dd>{textoViagens(tipo.viagens)}</dd>
                    <dt>Validade</dt>
                    <dd>{textoValidade(tipo)}</dd>
                    <dt>Condições</dt>
                    <dd>{tipo.condicoes}</dd>
                    <dt>Preço</dt>
                    <dd>{precoEmEuros(tipo.preco_centimos)}</dd>
                  </dl>
                  <p className="ajuda">Pagamento simulado: não é pedido nenhum meio de pagamento.</p>
                  <p>
                    <button type="submit" className="botao" disabled={emCurso} aria-busy={emCurso}>
                      {emCurso
                        ? 'A comprar…'
                        : pendente
                          ? 'Tentar de novo'
                          : `Confirmar compra (${precoEmEuros(tipo.preco_centimos)})`}
                    </button>
                  </p>
                </>
              ) : (
                !tipoId && <p>Escolha um tipo de bilhete.</p>
              )}
            </form>
          )
        }}
      </ResultadoPedido>
    </>
  )
}

function ErroDaCompra({ erro, zona }) {
  const tipo = chaveContinuaDepoisDe(erro) ? 'sem_resposta' : erro?.tipo
  if (!Object.hasOwn(MENSAGENS_DE_ERRO, tipo)) {
    // Sessão terminada, sem permissão, ou outro erro: as mensagens comuns, sem detalhes
    return (
      <div ref={zona} tabIndex={-1}>
        <Erro erro={erro} />
      </div>
    )
  }
  // Sem resposta, a compra pode ter sido feita: é um aviso (tentar de novo é seguro), não um erro
  const classe = tipo === 'sem_resposta' ? 'estado estado-aviso' : 'estado estado-erro'
  return (
    <div ref={zona} tabIndex={-1} className={classe} role="alert">
      <p>{MENSAGENS_DE_ERRO[tipo]}</p>
    </div>
  )
}

function Comprado({ resultado, zona, aoComprarOutro }) {
  const { bilhete, repetido, tipo } = resultado
  return (
    <section
      ref={zona}
      tabIndex={-1}
      className="resultado-compra"
      role="status"
      aria-labelledby="titulo-resultado"
    >
      <h2 id="titulo-resultado">
        {repetido ? 'Esta compra já tinha sido feita' : 'Bilhete comprado'}
      </h2>
      {repetido && (
        <p>
          O pedido chegou mais de uma vez: não foi comprado outro bilhete nem cobrado outra vez.
          Este é o bilhete dessa compra.
        </p>
      )}
      <dl className="detalhes">
        <dt>Bilhete</dt>
        <dd>{tipo.id === bilhete.tipo_id ? tipo.nome : bilhete.tipo_id}</dd>
        <dt>Estado</dt>
        <dd>
          <EstadoBilhete estado={bilhete.estado} />
        </dd>
        <dt>Preço pago</dt>
        <dd>{precoEmEuros(bilhete.preco_pago_centimos)}</dd>
      </dl>
      <p className="acoes">
        <Link to={caminhos.bilhete(bilhete.id)}>Ver o bilhete e o código</Link>
        <Link to={caminhos.meusBilhetes()}>Os meus bilhetes</Link>
        <button type="button" className="botao botao-secundario" onClick={aoComprarOutro}>
          Comprar outro bilhete
        </button>
      </p>
    </section>
  )
}
