// RF-15 (#94): paragens. O Core não tem uma lista de todas as paragens: mostram-se as das
// linhas e as que o staff criou ou mudou nesta sessão (ver a página).
import { useState } from 'react'
import { alterarParagem, criarParagem, desativarParagem } from '../../api/gestao.js'
import { FORMATO_ID_REDE, MAX_NOME } from '../../utils/gestao.js'
import { useEscrita } from '../../hooks/useEscrita.js'
import { BotaoDesativar, Mensagem } from './Comuns.jsx'

export default function Paragens({ paragens, aoEscrever }) {
  return (
    <section className="cartao" aria-labelledby="titulo-paragens-gestao">
      <h2 id="titulo-paragens-gestao">Paragens</h2>
      {paragens.length === 0 ? (
        <p className="estado estado-vazio">Ainda não há paragens para mostrar.</p>
      ) : (
        <ul className="lista-cartoes">
          {paragens.map((p) => (
            <ParagemCartao key={p.id} paragem={p} aoEscrever={aoEscrever} />
          ))}
        </ul>
      )}
      <NovaParagem aoEscrever={aoEscrever} />
    </section>
  )
}

function ParagemCartao({ paragem, aoEscrever }) {
  const [nome, setNome] = useState(paragem.nome)
  const escrita = useEscrita()

  async function guardar(evento) {
    evento.preventDefault()
    const texto = nome.trim()
    if (!texto || texto.length > MAX_NOME) {
      escrita.avisar(`O nome tem de ter de 1 a ${MAX_NOME} caracteres.`)
      return
    }
    const resposta = await escrita.executar(
      () => alterarParagem(paragem.id, texto),
      'Nome guardado.',
    )
    if (resposta) aoEscrever(resposta.dados)
  }

  return (
    <li>
      <article className="cartao" aria-label={`Paragem ${paragem.id}`}>
        <h3>
          {paragem.id} <span className="etiqueta">{paragem.ativa ? 'Ativa' : 'Inativa'}</span>
        </h3>
        <form className="formulario" onSubmit={guardar}>
          <div className="campo">
            <label htmlFor={`paragem-nome-${paragem.id}`}>Nome da paragem {paragem.id}</label>
            <input
              id={`paragem-nome-${paragem.id}`}
              type="text"
              maxLength={MAX_NOME}
              value={nome}
              onChange={(e) => setNome(e.target.value)}
            />
          </div>
          <button type="submit" className="botao" disabled={escrita.aEnviar}>
            Guardar nome
          </button>
          {paragem.ativa && (
            <BotaoDesativar
              nome={`a paragem ${paragem.id}`}
              desativado={escrita.aEnviar}
              aoConfirmar={async () => {
                const resposta = await escrita.executar(
                  () => desativarParagem(paragem.id),
                  'Paragem desativada.',
                )
                if (resposta) aoEscrever(resposta.dados)
              }}
            />
          )}
        </form>
        <Mensagem mensagem={escrita.mensagem} />
      </article>
    </li>
  )
}

function NovaParagem({ aoEscrever }) {
  const [id, setId] = useState('')
  const [nome, setNome] = useState('')
  const escrita = useEscrita()

  async function criar(evento) {
    evento.preventDefault()
    if (!FORMATO_ID_REDE.test(id.trim()) || !nome.trim() || nome.trim().length > MAX_NOME) {
      escrita.avisar('Indique um ID de 1 a 10 letras, algarismos, "-" ou "_" e um nome.')
      return
    }
    const resposta = await escrita.executar(
      () => criarParagem(id.trim(), nome.trim()),
      'Paragem criada.',
    )
    if (resposta) {
      aoEscrever(resposta.dados)
      setId('')
      setNome('')
    }
  }

  return (
    <form className="formulario" onSubmit={criar} aria-label="Nova paragem">
      <h3>Nova paragem</h3>
      <div className="campo">
        <label htmlFor="nova-paragem-id">ID da nova paragem</label>
        <input
          id="nova-paragem-id"
          type="text"
          maxLength={10}
          autoComplete="off"
          value={id}
          onChange={(e) => setId(e.target.value)}
        />
      </div>
      <div className="campo">
        <label htmlFor="nova-paragem-nome">Nome da nova paragem</label>
        <input
          id="nova-paragem-nome"
          type="text"
          maxLength={MAX_NOME}
          autoComplete="off"
          value={nome}
          onChange={(e) => setNome(e.target.value)}
        />
      </div>
      <button type="submit" className="botao" disabled={escrita.aEnviar}>
        Criar paragem
      </button>
      <Mensagem mensagem={escrita.mensagem} />
    </form>
  )
}
