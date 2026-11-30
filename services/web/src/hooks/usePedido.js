import { useCallback, useEffect, useMemo, useState } from 'react'

/**
 * Faz um pedido quando a página abre (ou quando `carregar` muda) e cancela-o quando a
 * página muda ou fecha. `carregar(sinal)` devolve uma promessa e tem de vir de um
 * useCallback, com as dependências de que precisa (IDs, data, filtros).
 *
 * Devolve {aCarregar, dados, erro, tentarDeNovo}. O erro é o que o cliente da API lançou
 * (normalmente um ErroApi); o componente Erro sabe mostrá-lo.
 *
 * (O nome começa por "use" porque o ESLint do React só reconhece assim um hook.)
 */
export function usePedido(carregar) {
  const [tentativa, setTentativa] = useState(0)
  // Cada pedido é um objeto novo: o resultado só conta se for do pedido atual
  const pedido = useMemo(() => ({ carregar, tentativa }), [carregar, tentativa])
  const [resultado, setResultado] = useState({ pedido: null, dados: null, erro: null })

  useEffect(() => {
    const controlo = new AbortController()
    pedido.carregar(controlo.signal).then(
      (dados) => setResultado({ pedido, dados, erro: null }),
      (erro) => {
        if (!controlo.signal.aborted) setResultado({ pedido, dados: null, erro })
      },
    )
    return () => controlo.abort()
  }, [pedido])

  const tentarDeNovo = useCallback(() => setTentativa((n) => n + 1), [])
  const aCarregar = resultado.pedido !== pedido
  return {
    aCarregar,
    dados: aCarregar ? null : resultado.dados,
    erro: aCarregar ? null : resultado.erro,
    tentarDeNovo,
  }
}
