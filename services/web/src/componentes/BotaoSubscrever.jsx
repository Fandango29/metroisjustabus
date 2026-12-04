// #94, RF-52: "Subscrever" nas páginas da linha, da paragem e da viagem. Só aparece a quem tem
// sessão com o papel passageiro (os visitantes e o staff não o veem); os serviços validam
// sempre o token. Mostra "Subscrita" quando a subscrição já existe.
import { useCallback, useState } from 'react'
import { obterSubscricoes, subscrever } from '../api/notificacoes.js'
import { useSessao } from '../autenticacao/contexto.js'
import { usePedido } from '../hooks/usePedido.js'
import { mensagemDeErro } from '../utils/mensagens.js'

export default function BotaoSubscrever({ tipo, alvoId }) {
  const sessao = useSessao()
  if (sessao.estado !== 'autenticado' || !sessao.temPapel('passageiro')) return null
  return <Subscrever tipo={tipo} alvoId={alvoId} />
}

function Subscrever({ tipo, alvoId }) {
  const carregar = useCallback((sinal) => obterSubscricoes({ sinal }), [])
  const pedido = usePedido(carregar)
  const [feita, setFeita] = useState(false)
  const [aEnviar, setAEnviar] = useState(false)
  const [erro, setErro] = useState(null)

  const jaExiste = (pedido.dados ?? []).some((s) => s.tipo === tipo && s.alvo_id === alvoId)
  if (feita || jaExiste) {
    return (
      <p className="estado" role="status">
        Subscrita
      </p>
    )
  }
  // Sem a lista não se sabe se já existe: o botão só aparece quando a lista chegou
  if (pedido.aCarregar || pedido.erro) return null

  async function aoClicar() {
    if (aEnviar) return
    setAEnviar(true)
    setErro(null)
    try {
      await subscrever(tipo, alvoId)
      setFeita(true)
    } catch (e) {
      setErro(e)
    } finally {
      setAEnviar(false)
    }
  }

  return (
    <div>
      <button type="button" className="botao" disabled={aEnviar} onClick={aoClicar}>
        Subscrever
      </button>
      {erro && (
        <p className="estado estado-erro" role="alert">
          {mensagemDeErro(erro)}
        </p>
      )}
    </div>
  )
}
