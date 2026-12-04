// RF-16 (#94): linhas e a sequência das suas paragens.
import { useState } from 'react'
import {
  alterarLinha,
  criarLinha,
  desativarLinha,
  substituirSequencia,
} from '../../api/gestao.js'
import { FORMATO_ID_REDE, MAX_NOME } from '../../utils/gestao.js'
import { useEscrita } from '../../hooks/useEscrita.js'
import { BotaoDesativar, Mensagem } from './Comuns.jsx'

export default function Linhas({ linhas, paragensAtivas, aoEscrever }) {
  return (
    <section className="cartao" aria-labelledby="titulo-linhas-gestao">
      <h2 id="titulo-linhas-gestao">Linhas</h2>
      {linhas.length === 0 ? (
        <p className="estado estado-vazio">Ainda não há linhas.</p>
      ) : (
        <ul className="lista-cartoes">
          {linhas.map((l) => (
            <LinhaCartao
              key={l.id}
              linha={l}
              paragensAtivas={paragensAtivas}
              aoEscrever={aoEscrever}
            />
          ))}
        </ul>
      )}
      <NovaLinha paragensAtivas={paragensAtivas} aoEscrever={aoEscrever} />
    </section>
  )
}

/** Escolhe as paragens por ordem, com botões para subir, descer e retirar. */
export function EditorSequencia({ prefixo, paragensAtivas, valor, aoMudar }) {
  const [escolhida, setEscolhida] = useState('')
  const nomeDe = (id) => paragensAtivas.find((p) => p.id === id)?.nome ?? id
  const mover = (i, d) => {
    const copia = [...valor]
    ;[copia[i], copia[i + d]] = [copia[i + d], copia[i]]
    aoMudar(copia)
  }

  return (
    <div className="campo">
      <div className="campo">
        <label htmlFor={`${prefixo}-escolher`}>Paragem a acrescentar</label>
        <select
          id={`${prefixo}-escolher`}
          value={escolhida}
          onChange={(e) => setEscolhida(e.target.value)}
        >
          <option value="">Escolha uma paragem ativa</option>
          {paragensAtivas.map((p) => (
            <option key={p.id} value={p.id}>
              {p.nome} ({p.id})
            </option>
          ))}
        </select>
      </div>
      <button
        type="button"
        className="botao botao-secundario"
        disabled={!escolhida}
        onClick={() => {
          aoMudar([...valor, escolhida])
          setEscolhida('')
        }}
      >
        Acrescentar ao fim
      </button>
      {valor.length === 0 ? (
        <p className="ajuda">A sequência está vazia (são precisas pelo menos 2 paragens).</p>
      ) : (
        <ol className="lista-paragens" aria-label="Sequência das paragens">
          {valor.map((id, i) => (
            <li key={`${id}-${i}`}>
              {nomeDe(id)} ({id}){' '}
              <button
                type="button"
                className="botao botao-secundario"
                disabled={i === 0}
                aria-label={`Subir ${nomeDe(id)}`}
                onClick={() => mover(i, -1)}
              >
                Subir
              </button>{' '}
              <button
                type="button"
                className="botao botao-secundario"
                disabled={i === valor.length - 1}
                aria-label={`Descer ${nomeDe(id)}`}
                onClick={() => mover(i, 1)}
              >
                Descer
              </button>{' '}
              <button
                type="button"
                className="botao botao-secundario"
                aria-label={`Retirar ${nomeDe(id)}`}
                onClick={() => aoMudar(valor.filter((_, j) => j !== i))}
              >
                Retirar
              </button>
            </li>
          ))}
        </ol>
      )}
    </div>
  )
}

function LinhaCartao({ linha, paragensAtivas, aoEscrever }) {
  const [nome, setNome] = useState(linha.nome)
  const [aEditar, setAEditar] = useState(false)
  const [sequencia, setSequencia] = useState([])
  const escrita = useEscrita()
  const inativa = linha.ativa === false

  async function guardarNome(evento) {
    evento.preventDefault()
    const texto = nome.trim()
    if (!texto || texto.length > MAX_NOME) {
      escrita.avisar(`O nome tem de ter de 1 a ${MAX_NOME} caracteres.`)
      return
    }
    const resposta = await escrita.executar(() => alterarLinha(linha.id, texto), 'Nome guardado.')
    if (resposta) aoEscrever(resposta.dados)
  }

  async function guardarSequencia() {
    if (sequencia.length < 2) {
      escrita.avisar('Escolha pelo menos 2 paragens.')
      return
    }
    const resposta = await escrita.executar(
      () => substituirSequencia(linha.id, sequencia),
      'Sequência guardada.',
    )
    if (resposta) {
      aoEscrever(resposta.dados)
      setAEditar(false)
    }
  }

  return (
    <li>
      <article className="cartao" aria-label={`Linha ${linha.id}`}>
        <h3>
          {linha.id} <span className="etiqueta">{inativa ? 'Inativa' : 'Ativa'}</span>
        </h3>
        {linha.paragens ? (
          <p>
            {linha.paragens.map((p) => p.nome).join(' → ') || 'Sem paragens.'}
          </p>
        ) : (
          <p className="ajuda">Sequência indisponível.</p>
        )}
        <form className="formulario" onSubmit={guardarNome}>
          <div className="campo">
            <label htmlFor={`linha-nome-${linha.id}`}>Nome da linha {linha.id}</label>
            <input
              id={`linha-nome-${linha.id}`}
              type="text"
              maxLength={MAX_NOME}
              value={nome}
              onChange={(e) => setNome(e.target.value)}
            />
          </div>
          <button type="submit" className="botao" disabled={escrita.aEnviar}>
            Guardar nome
          </button>
        </form>
        {!inativa && (
          <p className="formulario">
            <button
              type="button"
              className="botao botao-secundario"
              aria-label={`Substituir a sequência da linha ${linha.id}`}
              onClick={() => {
                setSequencia((linha.paragens ?? []).map((p) => p.id))
                setAEditar(!aEditar)
              }}
            >
              Substituir a sequência
            </button>
            <BotaoDesativar
              nome={`a linha ${linha.id}`}
              desativado={escrita.aEnviar}
              aoConfirmar={async () => {
                const resposta = await escrita.executar(
                  () => desativarLinha(linha.id),
                  'Linha desativada.',
                )
                if (resposta) aoEscrever({ ...resposta.dados, paragens: linha.paragens })
              }}
            />
          </p>
        )}
        {aEditar && (
          <div>
            <p className="ajuda">
              Só se substitui a sequência de uma linha sem viagens: um percurso novo é uma linha
              nova.
            </p>
            <EditorSequencia
              prefixo={`seq-${linha.id}`}
              paragensAtivas={paragensAtivas}
              valor={sequencia}
              aoMudar={setSequencia}
            />
            <button
              type="button"
              className="botao"
              disabled={escrita.aEnviar}
              onClick={guardarSequencia}
            >
              Guardar a sequência
            </button>
          </div>
        )}
        <Mensagem mensagem={escrita.mensagem} />
      </article>
    </li>
  )
}

function NovaLinha({ paragensAtivas, aoEscrever }) {
  const [id, setId] = useState('')
  const [nome, setNome] = useState('')
  const [sequencia, setSequencia] = useState([])
  const escrita = useEscrita()

  async function criar(evento) {
    evento.preventDefault()
    if (!FORMATO_ID_REDE.test(id.trim()) || !nome.trim() || nome.trim().length > MAX_NOME) {
      escrita.avisar('Indique um ID de 1 a 10 letras, algarismos, "-" ou "_" e um nome.')
      return
    }
    if (sequencia.length < 2) {
      escrita.avisar('Escolha pelo menos 2 paragens, por ordem.')
      return
    }
    const resposta = await escrita.executar(
      () => criarLinha(id.trim(), nome.trim(), sequencia),
      'Linha criada.',
    )
    if (resposta) {
      aoEscrever(resposta.dados)
      setId('')
      setNome('')
      setSequencia([])
    }
  }

  return (
    <form className="formulario" onSubmit={criar} aria-label="Nova linha">
      <h3>Nova linha</h3>
      <div className="campo">
        <label htmlFor="nova-linha-id">ID da nova linha</label>
        <input
          id="nova-linha-id"
          type="text"
          maxLength={10}
          autoComplete="off"
          value={id}
          onChange={(e) => setId(e.target.value)}
        />
      </div>
      <div className="campo">
        <label htmlFor="nova-linha-nome">Nome da nova linha</label>
        <input
          id="nova-linha-nome"
          type="text"
          maxLength={MAX_NOME}
          autoComplete="off"
          value={nome}
          onChange={(e) => setNome(e.target.value)}
        />
      </div>
      <EditorSequencia
        prefixo="nova-linha"
        paragensAtivas={paragensAtivas}
        valor={sequencia}
        aoMudar={setSequencia}
      />
      <button type="submit" className="botao" disabled={escrita.aEnviar}>
        Criar linha
      </button>
      <Mensagem mensagem={escrita.mensagem} />
    </form>
  )
}
