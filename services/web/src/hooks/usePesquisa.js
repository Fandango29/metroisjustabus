// RF-07: o texto da pesquisa por nome, guardado no URL (?q=) para poder ser partilhado e
// recarregado. O Core aceita de 1 a 60 caracteres e ignora maiúsculas e acentos.
import { useSearchParams } from 'react-router'

export const TAMANHO_MAXIMO_PESQUISA = 60

/** [texto da pesquisa sem espaços nas pontas ('' sem pesquisa), pesquisar(texto)] */
export function usePesquisa() {
  const [params, setParams] = useSearchParams()
  const q = (params.get('q') ?? '').trim().slice(0, TAMANHO_MAXIMO_PESQUISA)
  const pesquisar = (texto) => {
    const limpo = texto.trim()
    setParams(limpo ? { q: limpo } : {})
  }
  return [q, pesquisar]
}
