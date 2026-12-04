import { useCallback, useRef, useState } from 'react'
import { mensagemDeErro } from '../utils/mensagens.js'

/**
 * Uma escrita de cada vez (guarda síncrona contra o duplo clique). `executar(acao, textoOk)`
 * devolve o resultado da ação, ou false se falhou; a mensagem (erro da API como texto, ou o
 * sucesso) fica em `mensagem`.
 */
export function useEscrita() {
  const [aEnviar, setAEnviar] = useState(false)
  const [mensagem, setMensagem] = useState(null)
  const emCurso = useRef(false)

  const executar = useCallback(async (acao, textoOk) => {
    if (emCurso.current) return false
    emCurso.current = true
    setAEnviar(true)
    setMensagem(null)
    try {
      const resultado = await acao()
      setMensagem({ erro: false, texto: textoOk })
      return resultado ?? true
    } catch (erro) {
      setMensagem({ erro: true, texto: mensagemDeErro(erro) })
      return false
    } finally {
      emCurso.current = false
      setAEnviar(false)
    }
  }, [])

  const avisar = useCallback((texto) => setMensagem({ erro: true, texto }), [])
  return { aEnviar, mensagem, executar, avisar }
}
