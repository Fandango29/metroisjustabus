// RF-17 (#94): tipos de dia e exceções do calendário, como o Core os lista ao staff.
import { useState } from 'react'
import { alterarTipoDia, criarTipoDia, definirExcecao } from '../../api/gestao.js'
import { FORMATO_ID_HORARIO, MAX_DESCRICAO, MAX_NOME } from '../../utils/gestao.js'
import { dataLegivel, dataValida } from '../../utils/horas.js'
import { useEscrita } from '../../hooks/useEscrita.js'
import { Mensagem } from './Comuns.jsx'

export default function TiposDia({ tiposDia, excecoes, aoEscrever }) {
  return (
    <section className="cartao" aria-labelledby="titulo-tipos-dia-gestao">
      <h2 id="titulo-tipos-dia-gestao">Tipos de dia e calendário</h2>
      {tiposDia.length === 0 ? (
        <p className="estado estado-vazio">Ainda não há tipos de dia para mostrar.</p>
      ) : (
        <ul className="lista-cartoes">
          {tiposDia.map((t) => (
            <TipoDiaCartao key={t.id} tipo={t} aoEscrever={aoEscrever} />
          ))}
        </ul>
      )}
      <NovoTipoDia aoEscrever={aoEscrever} />
      <FormularioExcecao tiposDia={tiposDia} excecoes={excecoes} aoEscrever={aoEscrever} />
    </section>
  )
}

function TipoDiaCartao({ tipo, aoEscrever }) {
  const [nome, setNome] = useState(tipo.nome)
  const escrita = useEscrita()

  async function guardar(evento) {
    evento.preventDefault()
    const texto = nome.trim()
    if (!texto || texto.length > MAX_NOME) {
      escrita.avisar(`O nome tem de ter de 1 a ${MAX_NOME} caracteres.`)
      return
    }
    const resposta = await escrita.executar(() => alterarTipoDia(tipo.id, texto), 'Nome guardado.')
    if (resposta) aoEscrever(resposta.dados)
  }

  return (
    <li>
      <article className="cartao" aria-label={`Tipo de dia ${tipo.id}`}>
        <h3>{tipo.id}</h3>
        <form className="formulario" onSubmit={guardar}>
          <div className="campo">
            <label htmlFor={`tipo-dia-nome-${tipo.id}`}>Nome do tipo de dia {tipo.id}</label>
            <input
              id={`tipo-dia-nome-${tipo.id}`}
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
        <Mensagem mensagem={escrita.mensagem} />
      </article>
    </li>
  )
}

function NovoTipoDia({ aoEscrever }) {
  const [id, setId] = useState('')
  const [nome, setNome] = useState('')
  const escrita = useEscrita()

  async function criar(evento) {
    evento.preventDefault()
    if (!FORMATO_ID_HORARIO.test(id.trim()) || !nome.trim() || nome.trim().length > MAX_NOME) {
      escrita.avisar('Indique um ID de 1 a 20 letras, algarismos, "-" ou "_" e um nome.')
      return
    }
    const resposta = await escrita.executar(
      () => criarTipoDia(id.trim(), nome.trim()),
      'Tipo de dia criado.',
    )
    if (resposta) {
      aoEscrever(resposta.dados)
      setId('')
      setNome('')
    }
  }

  return (
    <form className="formulario" onSubmit={criar} aria-label="Novo tipo de dia">
      <h3>Novo tipo de dia</h3>
      <div className="campo">
        <label htmlFor="novo-tipo-dia-id">ID do novo tipo de dia</label>
        <input
          id="novo-tipo-dia-id"
          type="text"
          maxLength={20}
          autoComplete="off"
          value={id}
          onChange={(e) => setId(e.target.value)}
        />
      </div>
      <div className="campo">
        <label htmlFor="novo-tipo-dia-nome">Nome do novo tipo de dia</label>
        <input
          id="novo-tipo-dia-nome"
          type="text"
          maxLength={MAX_NOME}
          autoComplete="off"
          value={nome}
          onChange={(e) => setNome(e.target.value)}
        />
      </div>
      <button type="submit" className="botao" disabled={escrita.aEnviar}>
        Criar tipo de dia
      </button>
      <Mensagem mensagem={escrita.mensagem} />
    </form>
  )
}

function FormularioExcecao({ tiposDia, excecoes, aoEscrever }) {
  const [data, setData] = useState('')
  const [tipo, setTipo] = useState('')
  const [descricao, setDescricao] = useState('')
  const escrita = useEscrita()

  async function guardar(evento) {
    evento.preventDefault()
    if (!dataValida(data) || !tipo || !descricao.trim()) {
      escrita.avisar('Indique a data, o tipo de dia e uma descrição.')
      return
    }
    if (descricao.trim().length > MAX_DESCRICAO) {
      escrita.avisar(`A descrição tem no máximo ${MAX_DESCRICAO} caracteres.`)
      return
    }
    const resposta = await escrita.executar(
      () => definirExcecao(data, tipo, descricao.trim()),
      'Exceção guardada.',
    )
    if (resposta) {
      setDescricao('')
      aoEscrever()
    }
  }

  return (
    <form className="formulario" onSubmit={guardar} aria-label="Exceção do calendário">
      <h3>Exceção do calendário</h3>
      <p className="ajuda">Cria a exceção da data ou substitui a que já existe.</p>
      {excecoes.length > 0 && (
        <ul aria-label="Exceções do calendário">
          {excecoes.map((e) => (
            <li key={e.data}>
              {dataLegivel(e.data)}: {e.tipo_dia_id} ({e.descricao})
            </li>
          ))}
        </ul>
      )}
      <div className="campo">
        <label htmlFor="excecao-data">Data da exceção</label>
        <input id="excecao-data" type="date" value={data} onChange={(e) => setData(e.target.value)} />
      </div>
      <div className="campo">
        <label htmlFor="excecao-tipo">Tipo de dia da exceção</label>
        <select id="excecao-tipo" value={tipo} onChange={(e) => setTipo(e.target.value)}>
          <option value="">Escolha um tipo de dia</option>
          {tiposDia.map((t) => (
            <option key={t.id} value={t.id}>
              {t.nome} ({t.id})
            </option>
          ))}
        </select>
      </div>
      <div className="campo">
        <label htmlFor="excecao-descricao">Descrição da exceção</label>
        <input
          id="excecao-descricao"
          type="text"
          maxLength={MAX_DESCRICAO}
          autoComplete="off"
          value={descricao}
          onChange={(e) => setDescricao(e.target.value)}
        />
      </div>
      <button type="submit" className="botao" disabled={escrita.aEnviar}>
        Guardar exceção
      </button>
      <Mensagem mensagem={escrita.mensagem} />
    </form>
  )
}
