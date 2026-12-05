// RF-07: caixa de pesquisa por nome (o texto fica no URL, com o usePesquisa).
import { useState } from 'react'
import { TAMANHO_MAXIMO_PESQUISA, usePesquisa } from '../hooks/usePesquisa.js'

/**
 * @param rotulo texto do label (p. ex. "Pesquisar linhas por nome")
 * @param id id do campo, único na página
 */
export default function CaixaPesquisa({ rotulo, id }) {
  const [q, pesquisar] = usePesquisa()
  // A chave refaz o campo quando o URL muda (p. ex. com o botão "Voltar")
  return <Formulario key={q} inicial={q} rotulo={rotulo} id={id} aoPesquisar={pesquisar} />
}

function Formulario({ inicial, rotulo, id, aoPesquisar }) {
  const [texto, setTexto] = useState(inicial)
  return (
    <form
      role="search"
      className="formulario filtros"
      onSubmit={(evento) => {
        evento.preventDefault()
        aoPesquisar(texto)
      }}
    >
      <div className="campo">
        <label htmlFor={id}>{rotulo}</label>
        <input
          id={id}
          type="search"
          maxLength={TAMANHO_MAXIMO_PESQUISA}
          autoComplete="off"
          value={texto}
          onChange={(evento) => setTexto(evento.target.value)}
        />
      </div>
      <button type="submit" className="botao">
        Pesquisar
      </button>
      {inicial && (
        <button type="button" className="botao" onClick={() => aoPesquisar('')}>
          Limpar
        </button>
      )}
    </form>
  )
}
