// RF-17, RF-40 (#94): viagens de uma linha, todas (ativas e inativas, de todos os tipos de dia),
// como o Core as lista ao staff. As horas são uma por paragem da sequência, pela ordem, até
// 47:59 (A-17).
import { useCallback, useState } from 'react'
import { alterarViagem, criarViagem, desativarViagem, obterViagensGestao } from '../../api/gestao.js'
import { ResultadoPedido } from '../Estados.jsx'
import { useEscrita } from '../../hooks/useEscrita.js'
import { usePedido } from '../../hooks/usePedido.js'
import { FORMATO_ID_HORARIO, lerCapacidade, lerHoras } from '../../utils/gestao.js'
import { BotaoDesativar, Mensagem } from './Comuns.jsx'

export default function Viagens({ linhas, tiposDia }) {
  const ativas = linhas.filter((l) => l.ativa !== false)
  const [linhaId, setLinhaId] = useState('')
  const linha = ativas.find((l) => l.id === linhaId)

  return (
    <section className="cartao" aria-labelledby="titulo-viagens-gestao">
      <h2 id="titulo-viagens-gestao">Viagens</h2>
      <div className="formulario">
        <div className="campo">
          <label htmlFor="viagens-linha">Linha das viagens</label>
          <select id="viagens-linha" value={linhaId} onChange={(e) => setLinhaId(e.target.value)}>
            <option value="">Escolha uma linha</option>
            {ativas.map((l) => (
              <option key={l.id} value={l.id}>
                {l.id}: {l.nome}
              </option>
            ))}
          </select>
        </div>
      </div>
      {linha && <ViagensDaLinha key={linha.id} linha={linha} tiposDia={tiposDia} />}
    </section>
  )
}

function ViagensDaLinha({ linha, tiposDia }) {
  const carregar = useCallback((sinal) => obterViagensGestao(linha.id, { sinal }), [linha.id])
  const pedido = usePedido(carregar)
  const nomeDoTipo = (id) => tiposDia.find((t) => t.id === id)?.nome ?? id

  return (
    <>
      <ResultadoPedido
        pedido={pedido}
        vazio="Esta linha ainda não tem viagens."
        textoACarregar="A carregar as viagens…"
      >
        {(viagens) => (
          <ul className="lista-cartoes">
            {viagens.map((v) => (
              <ViagemCartao
                key={v.id}
                viagem={v}
                linha={linha}
                tiposDia={tiposDia}
                nomeDoTipo={nomeDoTipo}
                aoEscrever={pedido.tentarDeNovo}
              />
            ))}
          </ul>
        )}
      </ResultadoPedido>
      <NovaViagem linha={linha} tiposDia={tiposDia} aoEscrever={pedido.tentarDeNovo} />
    </>
  )
}

function CamposViagem({ prefixo, linha, tiposDia, valor, aoMudar }) {
  const paragens = linha.paragens ?? []
  return (
    <>
      <div className="campo">
        <label htmlFor={`${prefixo}-tipo`}>Tipo de dia da viagem {prefixo}</label>
        <select
          id={`${prefixo}-tipo`}
          value={valor.tipo}
          onChange={(e) => aoMudar({ ...valor, tipo: e.target.value })}
        >
          <option value="">Escolha um tipo de dia</option>
          {tiposDia.map((t) => (
            <option key={t.id} value={t.id}>
              {t.nome} ({t.id})
            </option>
          ))}
        </select>
      </div>
      <div className="campo">
        <label htmlFor={`${prefixo}-capacidade`}>Capacidade da viagem {prefixo}</label>
        <input
          id={`${prefixo}-capacidade`}
          type="text"
          inputMode="numeric"
          maxLength={4}
          autoComplete="off"
          value={valor.capacidade}
          onChange={(e) => aoMudar({ ...valor, capacidade: e.target.value })}
        />
      </div>
      {paragens.map((p, i) => (
        <div className="campo" key={`${p.id}-${i}`}>
          <label htmlFor={`${prefixo}-hora-${i}`}>
            Hora em {p.nome} ({i + 1}.ª paragem), viagem {prefixo}
          </label>
          <input
            id={`${prefixo}-hora-${i}`}
            type="text"
            placeholder="HH:MM"
            maxLength={5}
            autoComplete="off"
            value={valor.horas[i] ?? ''}
            onChange={(e) => {
              const horas = [...valor.horas]
              horas[i] = e.target.value
              aoMudar({ ...valor, horas })
            }}
          />
        </div>
      ))}
    </>
  )
}

const VAZIO = { tipo: '', capacidade: '', horas: [] }

function NovaViagem({ linha, tiposDia, aoEscrever }) {
  const [id, setId] = useState('')
  const [valor, setValor] = useState(VAZIO)
  const escrita = useEscrita()
  const paragens = linha.paragens ?? []

  async function criar(evento) {
    evento.preventDefault()
    if (!FORMATO_ID_HORARIO.test(id.trim()) || !valor.tipo) {
      escrita.avisar('Indique o ID da viagem (1 a 20 letras, algarismos, "-" ou "_") e o tipo de dia.')
      return
    }
    const lidas = lerHoras(paragens.map((_, i) => valor.horas[i] ?? ''))
    if (lidas.erro) {
      escrita.avisar(lidas.erro)
      return
    }
    const corpo = { id: id.trim(), linha_id: linha.id, tipo_dia_id: valor.tipo, horas: lidas.horas }
    if (valor.capacidade.trim()) {
      const capacidade = lerCapacidade(valor.capacidade)
      if (capacidade === null) {
        escrita.avisar('A capacidade é um número inteiro de 1 a 2000.')
        return
      }
      corpo.capacidade = capacidade
    }
    const resposta = await escrita.executar(() => criarViagem(corpo), 'Viagem criada.')
    if (resposta) {
      aoEscrever()
      setId('')
      setValor(VAZIO)
    }
  }

  return (
    <form className="formulario" onSubmit={criar} aria-label="Nova viagem">
      <h3>Nova viagem na linha {linha.id}</h3>
      <div className="campo">
        <label htmlFor="nova-viagem-id">ID da nova viagem</label>
        <input
          id="nova-viagem-id"
          type="text"
          maxLength={20}
          autoComplete="off"
          value={id}
          onChange={(e) => setId(e.target.value)}
        />
      </div>
      <CamposViagem prefixo="nova" linha={linha} tiposDia={tiposDia} valor={valor} aoMudar={setValor} />
      <p className="ajuda">Capacidade vazia: o Core usa 80. Horas de 00:00 a 47:59.</p>
      <button type="submit" className="botao" disabled={escrita.aEnviar}>
        Criar viagem
      </button>
      <Mensagem mensagem={escrita.mensagem} />
    </form>
  )
}

function ViagemCartao({ viagem, linha, tiposDia, nomeDoTipo, aoEscrever }) {
  const [aEditar, setAEditar] = useState(false)
  const [valor, setValor] = useState(VAZIO)
  const escrita = useEscrita()
  const paragens = linha.paragens ?? []

  function abrirEdicao() {
    // O formulário abre com o que a viagem tem hoje
    setValor({
      tipo: viagem.tipo_dia_id,
      capacidade: String(viagem.capacidade),
      horas: [...viagem.horas],
    })
    setAEditar(!aEditar)
  }

  async function guardar(evento) {
    evento.preventDefault()
    const alteracoes = {}
    if (valor.tipo && valor.tipo !== viagem.tipo_dia_id) alteracoes.tipo_dia_id = valor.tipo
    if (valor.capacidade.trim() !== String(viagem.capacidade)) {
      const capacidade = lerCapacidade(valor.capacidade)
      if (capacidade === null) {
        escrita.avisar('A capacidade é um número inteiro de 1 a 2000.')
        return
      }
      alteracoes.capacidade = capacidade
    }
    const lidas = lerHoras(paragens.map((_, i) => valor.horas[i] ?? ''))
    if (lidas.erro) {
      escrita.avisar(lidas.erro)
      return
    }
    if (lidas.horas.join() !== viagem.horas.join()) alteracoes.horas = lidas.horas
    if (Object.keys(alteracoes).length === 0) {
      escrita.avisar('Não mudou nada: altere o tipo de dia, a capacidade ou as horas.')
      return
    }
    const resposta = await escrita.executar(
      () => alterarViagem(viagem.id, alteracoes),
      'Viagem alterada.',
    )
    if (resposta) {
      aoEscrever()
      setAEditar(false)
    }
  }

  return (
    <li>
      <article className="cartao" aria-label={`Viagem ${viagem.id}`}>
        <h3>
          {viagem.id} · partida às {viagem.horas[0]}{' '}
          <span className="etiqueta">{viagem.ativa ? 'Ativa' : 'Inativa'}</span>
        </h3>
        <p>
          {nomeDoTipo(viagem.tipo_dia_id)} · capacidade {viagem.capacidade}
        </p>
        <p>
          {paragens.length === viagem.horas.length
            ? paragens.map((p, i) => `${p.nome} ${viagem.horas[i]}`).join(' → ')
            : viagem.horas.join(' → ')}
        </p>
        {viagem.ativa && (
          <p className="formulario">
            <button
              type="button"
              className="botao botao-secundario"
              aria-label={`Alterar a viagem ${viagem.id}`}
              onClick={abrirEdicao}
            >
              Alterar
            </button>
            <BotaoDesativar
              nome={`a viagem ${viagem.id}`}
              desativado={escrita.aEnviar}
              aoConfirmar={async () => {
                const resposta = await escrita.executar(
                  () => desativarViagem(viagem.id),
                  'Viagem desativada.',
                )
                if (resposta) aoEscrever()
              }}
            />
          </p>
        )}
        {aEditar && (
          <form className="formulario" onSubmit={guardar}>
            <p className="ajuda">As horas mudam todas de uma vez: uma por paragem, até 47:59.</p>
            <CamposViagem
              prefixo={viagem.id}
              linha={linha}
              tiposDia={tiposDia}
              valor={valor}
              aoMudar={setValor}
            />
            <button type="submit" className="botao" disabled={escrita.aEnviar}>
              Guardar alterações
            </button>
          </form>
        )}
        <Mensagem mensagem={escrita.mensagem} />
      </article>
    </li>
  )
}
