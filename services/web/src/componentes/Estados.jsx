// Estados comuns de uma página que depende de um pedido: a carregar, vazio e erro.
// Nunca mostram detalhes técnicos (código HTTP, URL, ID de correlação, pilha).
import { Link } from 'react-router'

const MENSAGEM_GENERICA = 'Não foi possível obter a informação. Tente de novo dentro de instantes.'

export function ACarregar({ texto = 'A carregar…' }) {
  return (
    <p className="estado estado-a-carregar" role="status">
      {texto}
    </p>
  )
}

export function Vazio({ children }) {
  return <p className="estado estado-vazio">{children}</p>
}

/**
 * @param erro o erro do pedido (ErroApi ou outro)
 * @param naoEncontrado frase para o 404 (p. ex. "Esta linha não existe ou não está ativa.")
 * @param mostrarDetalhe no 404, mostrar também a frase do serviço (quando acrescenta algo,
 *   como "A viagem não se realiza nesta data: circula em dia útil")
 * @param voltar {para, texto} ligação mostrada no 404
 * @param tentarDeNovo função do usePedido, para os erros de rede, tempo e servidor
 */
export function Erro({ erro, naoEncontrado, mostrarDetalhe = false, voltar, tentarDeNovo }) {
  if (erro?.tipo === 'nao_encontrado') {
    return (
      <div className="estado estado-erro" role="alert">
        <p>{naoEncontrado ?? 'Não foi encontrado o que procurava.'}</p>
        {mostrarDetalhe && erro.mensagem && <p>{erro.mensagem}.</p>}
        {voltar && (
          <p>
            <Link to={voltar.para}>{voltar.texto}</Link>
          </p>
        )}
      </div>
    )
  }
  if (erro?.tipo === 'invalido') {
    return (
      <div className="estado estado-erro" role="alert">
        <p>{erro.mensagem ? `${erro.mensagem}.` : 'O pedido não é válido.'}</p>
      </div>
    )
  }
  // RF-50: a sessão acabou (ou não há) e a renovação do token não a recuperou
  if (erro?.tipo === 'nao_autenticado') {
    return (
      <div className="estado estado-erro" role="alert">
        <p>A sessão terminou ou não tem sessão iniciada. Use &quot;Entrar&quot; para continuar.</p>
      </div>
    )
  }
  if (erro?.tipo === 'sem_permissao') {
    return (
      <div className="estado estado-erro" role="alert">
        <p>A sua conta não tem permissão para ver esta informação.</p>
      </div>
    )
  }
  return (
    <div className="estado estado-erro" role="alert">
      <p>{MENSAGEM_GENERICA}</p>
      {tentarDeNovo && (
        <button type="button" className="botao" onClick={tentarDeNovo}>
          Tentar de novo
        </button>
      )}
    </div>
  )
}

/**
 * Mostra o estado de um pedido do usePedido e, quando há dados, chama children(dados).
 * Com `vazio`, uma lista vazia mostra essa frase em vez de children.
 */
export function ResultadoPedido({ pedido, vazio, textoACarregar, children, ...erro }) {
  if (pedido.aCarregar) return <ACarregar texto={textoACarregar} />
  if (pedido.erro) return <Erro erro={pedido.erro} tentarDeNovo={pedido.tentarDeNovo} {...erro} />
  if (vazio && Array.isArray(pedido.dados) && pedido.dados.length === 0) {
    return <Vazio>{vazio}</Vazio>
  }
  return children(pedido.dados)
}
