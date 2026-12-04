// Peças comuns da gestão da rede (#94): o resultado de uma escrita, a mensagem e a
// desativação com confirmação na própria página (nunca window.confirm).
import { useState } from 'react'

export function Mensagem({ mensagem }) {
  if (!mensagem) return null
  return (
    <p
      className={mensagem.erro ? 'estado estado-erro' : 'estado'}
      role={mensagem.erro ? 'alert' : 'status'}
    >
      {mensagem.texto}
    </p>
  )
}

/** Desativar é irreversível: o primeiro botão pede, o segundo ("Confirmar desativação") faz. */
export function BotaoDesativar({ nome, aoConfirmar, desativado }) {
  const [aConfirmar, setAConfirmar] = useState(false)

  if (!aConfirmar) {
    return (
      <button
        type="button"
        className="botao botao-secundario"
        disabled={desativado}
        aria-label={`Desativar ${nome}`}
        onClick={() => setAConfirmar(true)}
      >
        Desativar
      </button>
    )
  }
  return (
    <span className="confirmacao" role="group" aria-label={`Confirmar a desativação de ${nome}`}>
      <span className="ajuda">Desativar é irreversível: nada se reativa nem se apaga.</span>
      <button
        type="button"
        className="botao"
        disabled={desativado}
        onClick={async () => {
          await aoConfirmar()
          setAConfirmar(false)
        }}
      >
        Confirmar desativação
      </button>
      <button type="button" className="botao botao-secundario" onClick={() => setAConfirmar(false)}>
        Cancelar
      </button>
    </span>
  )
}
