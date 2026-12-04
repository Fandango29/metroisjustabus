// RF-52 a RF-54 (#94): as subscrições e as preferências do passageiro. Só dentro de uma
// RotaProtegida papel="passageiro". O alvo das subscrições não é confirmado no Core (RNF-01),
// por isso o formulário só valida o formato do ID.
import { useCallback, useState } from 'react'
import { Link } from 'react-router'
import {
  guardarPreferencias,
  obterPreferencias,
  obterSubscricoes,
  removerSubscricao,
  subscrever,
} from '../api/notificacoes.js'
import { ResultadoPedido } from '../componentes/Estados.jsx'
import { usePedido } from '../hooks/usePedido.js'
import { caminhos } from '../utils/caminhos.js'
import { dataHoraDeInstante } from '../utils/horas.js'
import { mensagemDeErro } from '../utils/mensagens.js'

const TIPOS = { linha: 'Linha', paragem: 'Paragem', viagem: 'Viagem' }
const CANAIS = [
  ['app', 'Na aplicação'],
  ['email', 'Por email (simulado)'],
]
const TIPOS_EVENTO = [
  ['perturbacao', 'Perturbações'],
  ['horario', 'Alterações de horário'],
  ['rede', 'Alterações da rede'],
]
const FORMATO_ID = { linha: /^[A-Za-z0-9_-]{1,10}$/, paragem: /^[A-Za-z0-9_-]{1,10}$/, viagem: /^[A-Za-z0-9_-]{1,20}$/ }

function ligacao(subscricao) {
  const { tipo, alvo_id: id } = subscricao
  if (tipo === 'linha') return caminhos.linha(id)
  if (tipo === 'paragem') return caminhos.paragem(id)
  return caminhos.viagem(id)
}

export default function Subscricoes() {
  const carregar = useCallback((sinal) => obterSubscricoes({ sinal }), [])
  const subscricoes = usePedido(carregar)

  return (
    <>
      <title>As minhas subscrições · MetroIsJustABus</title>
      <h1>As minhas subscrições</h1>
      <p>
        Receba notificações das linhas, paragens e viagens que subscrever.{' '}
        <Link to={caminhos.notificacoes()}>Ver as notificações</Link>
      </p>

      <section aria-labelledby="titulo-subscricoes">
        <h2 id="titulo-subscricoes">Subscrições</h2>
        <ResultadoPedido
          pedido={subscricoes}
          vazio="Ainda não tem subscrições."
          textoACarregar="A carregar as suas subscrições…"
        >
          {(lista) => (
            <ul className="lista-cartoes">
              {lista.map((s) => (
                <Cartao key={s.id} subscricao={s} aoRemover={subscricoes.tentarDeNovo} />
              ))}
            </ul>
          )}
        </ResultadoPedido>
      </section>

      <section aria-labelledby="titulo-nova">
        <h2 id="titulo-nova">Nova subscrição</h2>
        <FormularioNova aoSubscrever={subscricoes.tentarDeNovo} />
      </section>

      <section aria-labelledby="titulo-preferencias">
        <h2 id="titulo-preferencias">Preferências</h2>
        <Preferencias />
      </section>
    </>
  )
}

function Cartao({ subscricao, aoRemover }) {
  const [aRemover, setARemover] = useState(false)
  const [erro, setErro] = useState(null)
  const nome = `${TIPOS[subscricao.tipo] ?? subscricao.tipo} ${subscricao.alvo_id}`

  async function remover() {
    if (aRemover) return
    setARemover(true)
    setErro(null)
    try {
      await removerSubscricao(subscricao.id)
      aoRemover()
    } catch (e) {
      // Já removida noutro lado: a lista refaz-se e deixa de a mostrar
      if (e?.tipo === 'nao_encontrado') aoRemover()
      else setErro(e)
      setARemover(false)
    }
  }

  return (
    <li>
      <article className="cartao" aria-labelledby={`subscricao-${subscricao.id}`}>
        <h3 id={`subscricao-${subscricao.id}`}>
          <Link to={ligacao(subscricao)}>{nome}</Link>
        </h3>
        <p>
          Subscrita em {dataHoraDeInstante(subscricao.criada_em)}
          {!subscricao.ativa && ' · Desativada (o alvo deixou de existir)'}
        </p>
        <p>
          <button
            type="button"
            className="botao botao-secundario"
            disabled={aRemover}
            aria-label={`Remover a subscrição: ${nome}`}
            onClick={remover}
          >
            Remover
          </button>
        </p>
        {erro && (
          <p className="estado estado-erro" role="alert">
            {mensagemDeErro(erro)}
          </p>
        )}
      </article>
    </li>
  )
}

function FormularioNova({ aoSubscrever }) {
  const [tipo, setTipo] = useState('linha')
  const [alvo, setAlvo] = useState('')
  const [aEnviar, setAEnviar] = useState(false)
  const [mensagem, setMensagem] = useState(null)

  async function enviar(evento) {
    evento.preventDefault()
    if (aEnviar) return
    const id = alvo.trim()
    if (!FORMATO_ID[tipo].test(id)) {
      setMensagem({ erro: true, texto: 'Indique um ID só com letras, algarismos, "-" ou "_".' })
      return
    }
    setAEnviar(true)
    setMensagem(null)
    try {
      const { estado } = await subscrever(tipo, id)
      setMensagem({
        erro: false,
        texto: estado === 201 ? 'Subscrição criada.' : 'Já tinha esta subscrição.',
      })
      setAlvo('')
      aoSubscrever()
    } catch (e) {
      setMensagem({ erro: true, texto: mensagemDeErro(e) })
    } finally {
      setAEnviar(false)
    }
  }

  return (
    <form className="formulario" onSubmit={enviar}>
      <div className="campo">
        <label htmlFor="subscricao-tipo">Tipo</label>
        <select id="subscricao-tipo" value={tipo} onChange={(e) => setTipo(e.target.value)}>
          {Object.entries(TIPOS).map(([valor, texto]) => (
            <option key={valor} value={valor}>
              {texto}
            </option>
          ))}
        </select>
      </div>
      <div className="campo">
        <label htmlFor="subscricao-alvo">ID</label>
        <input
          id="subscricao-alvo"
          type="text"
          maxLength={20}
          autoComplete="off"
          value={alvo}
          onChange={(e) => setAlvo(e.target.value)}
        />
      </div>
      <button type="submit" className="botao" disabled={aEnviar}>
        Subscrever
      </button>
      {mensagem && (
        <p
          className={mensagem.erro ? 'estado estado-erro' : 'estado'}
          role={mensagem.erro ? 'alert' : 'status'}
        >
          {mensagem.texto}
        </p>
      )}
    </form>
  )
}

function Preferencias() {
  const carregar = useCallback((sinal) => obterPreferencias({ sinal }), [])
  const pedido = usePedido(carregar)
  return (
    <ResultadoPedido pedido={pedido} textoACarregar="A carregar as preferências…">
      {(preferencias) => <FormularioPreferencias inicial={preferencias} />}
    </ResultadoPedido>
  )
}

function FormularioPreferencias({ inicial }) {
  const [canais, setCanais] = useState(inicial.canais)
  const [tipos, setTipos] = useState(inicial.tipos_evento)
  const [aEnviar, setAEnviar] = useState(false)
  const [mensagem, setMensagem] = useState(null)

  const alternar = (lista, definir) => (valor) => (evento) => {
    definir(evento.target.checked ? [...lista, valor] : lista.filter((v) => v !== valor))
  }

  async function guardar(evento) {
    evento.preventDefault()
    if (aEnviar) return
    if (canais.length === 0 || tipos.length === 0) {
      setMensagem({ erro: true, texto: 'Escolha pelo menos um canal e um tipo de evento.' })
      return
    }
    setAEnviar(true)
    setMensagem(null)
    try {
      // Na ordem fixa da lista, como a API as guarda
      const resposta = await guardarPreferencias(
        CANAIS.map(([valor]) => valor).filter((v) => canais.includes(v)),
        TIPOS_EVENTO.map(([valor]) => valor).filter((v) => tipos.includes(v)),
      )
      setCanais(resposta.dados.canais)
      setTipos(resposta.dados.tipos_evento)
      setMensagem({ erro: false, texto: 'Preferências guardadas.' })
    } catch (e) {
      setMensagem({ erro: true, texto: mensagemDeErro(e) })
    } finally {
      setAEnviar(false)
    }
  }

  return (
    <form className="formulario formulario-preferencias" onSubmit={guardar}>
      <fieldset className="campo">
        <legend>Canais</legend>
        {CANAIS.map(([valor, texto]) => (
          <label key={valor}>
            <input
              type="checkbox"
              checked={canais.includes(valor)}
              onChange={alternar(canais, setCanais)(valor)}
            />{' '}
            {texto}
          </label>
        ))}
      </fieldset>
      <fieldset className="campo">
        <legend>Tipos de evento</legend>
        {TIPOS_EVENTO.map(([valor, texto]) => (
          <label key={valor}>
            <input
              type="checkbox"
              checked={tipos.includes(valor)}
              onChange={alternar(tipos, setTipos)(valor)}
            />{' '}
            {texto}
          </label>
        ))}
      </fieldset>
      <button type="submit" className="botao" disabled={aEnviar}>
        Guardar
      </button>
      {mensagem && (
        <p
          className={mensagem.erro ? 'estado estado-erro' : 'estado'}
          role={mensagem.erro ? 'alert' : 'status'}
        >
          {mensagem.texto}
        </p>
      )}
    </form>
  )
}
