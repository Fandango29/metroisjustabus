// RF-43: o nível de lotação estimado de uma viagem (baixa, média ou alta), visível sem login.
// É uma estimativa a partir das validações (A-29). Se o pedido falhar, ou enquanto carrega, não
// mostra nada: a página da viagem não depende dele.
import { useCallback } from 'react'
import { obterLotacao } from '../api/core.js'
import { usePedido } from '../hooks/usePedido.js'
import { NivelDeLotacao } from './Etiquetas.jsx'

const NIVEIS = ['baixa', 'media', 'alta']

export default function NivelLotacao({ viagemId, data }) {
  const carregar = useCallback((sinal) => obterLotacao(viagemId, data, { sinal }), [viagemId, data])
  const { dados } = usePedido(carregar)
  if (!NIVEIS.includes(dados?.nivel)) return null
  return (
    <p>
      Lotação estimada: <NivelDeLotacao nivel={dados.nivel} />
    </p>
  )
}
