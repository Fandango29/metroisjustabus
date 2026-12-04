// RF-17, RF-40 (#94): viagens de uma linha. A lista é a do horário público da linha numa data
// (só as viagens ativas do tipo de dia dessa data). As horas são uma por paragem da sequência,
// pela ordem, até 47:59 (A-17).
import { useCallback, useState } from 'react'
import { obterHorario } from '../../api/core.js'
import { alterarViagem, criarViagem, desativarViagem } from '../../api/gestao.js'
import { ResultadoPedido } from '../Estados.jsx'
import { usePedido } from '../../hooks/usePedido.js'
import { FORMATO_ID_HORARIO, lerCapacidade, lerHoras } from '../../utils/gestao.js'
import { dataValida, hojeEmLisboa } from '../../utils/horas.js'
import { useEscrita } from '../../hooks/useEscrita.js'
import { BotaoDesativar, Mensagem } from './Comuns.jsx'

export default function Viagens({ linhas, tiposDia }) {
  const ativas = linhas.filter((l) => l.ativa !== false)
  const [linhaId, setLinhaId] = useState('')
  const [data, setData] = useState(hojeEmLisboa())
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
        <div className="campo">
          <label htmlFor="viagens-data">Dia a consultar</label>
          <input
            id="viagens-data"
            type="date"
            value={data}
            onChange={(e) => setData(e.target.value)}
          />
        </div>
      </div>
      {linha && dataValida(data) && <ViagensDaLinha key={linha.id} linha={linha} data={data} tiposDia={tiposDia} />}
    </section>
  )
}

function ViagensDaLinha({ linha, data, tiposDia }) {
  const carregar = useCallback((sinal) => obterHorario(linha.id, data, { sinal }), [linha.id, data])
  const horario = usePedido(carregar)

  return (
    <>
      <p className="ajuda">
        Mostram-se as viagens ativas que circulam no dia escolhido; para ver as de outro tipo de dia,
        escolha outro dia.
      </p>
      <ResultadoPedido
        pedido={horario}
        textoACarregar="A carregar as viagens…"
        naoEncontrado="Esta linha não existe ou não está ativa."
      >
        {({ tipo_dia: tipoDia, viagens }) => (
          <>
            <p>Tipo de dia: {tipoDia.nome} ({tipoDia.id})</p>
            {viagens.length === 0 ? (
              <p className="estado estado-vazio">Esta linha não tem viagens neste dia.</p>
            ) : (
              <ul className="lista-cartoes">
                {viagens.map((v) => (
                  <ViagemCartao
                    key={v.id}
                    viagem={v}
                    linha={linha}
                    tiposDia={tiposDia}
                    aoEscrever={horario.tentarDeNovo}
                  />
                ))}
              </ul>
            )}
          </>
        )}
      </ResultadoPedido>
      <NovaViagem linha={linha} tiposDia={tiposDia} aoEscrever={horario.tentarDeNovo} />
    </>
  )
}

function CamposViagem({ prefixo, linha, tiposDia, valor, aoMudar }) {
  const paragens = linha.paragens ?? []
  return (
    <>
      <div className="campo">
        <label htmlFor={`${prefixo}-tipo`}>Tipo de dia da viagem {prefixo}</label>
        <input
          id={`${prefixo}-tipo`}
          type="text"
          list={`${prefixo}-tipos`}
          maxLength={20}
          autoComplete="off"
          value={valor.tipo}
          onChange={(e) => aoMudar({ ...valor, tipo: e.target.value })}
        />
        <datalist id={`${prefixo}-tipos`}>
          {tiposDia.map((t) => (
            <option key={t.id} value={t.id}>
              {t.nome}
            </option>
          ))}
        </datalist>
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
    if (!FORMATO_ID_HORARIO.test(id.trim()) || !FORMATO_ID_HORARIO.test(valor.tipo.trim())) {
      escrita.avisar('Indique o ID da viagem e o ID do tipo de dia (1 a 20 letras, algarismos, "-" ou "_").')
      return
    }
    const lidas = lerHoras(paragens.map((_, i) => valor.horas[i] ?? ''))
    if (lidas.erro) {
      escrita.avisar(lidas.erro)
      return
    }
    const corpo = {
      id: id.trim(),
      linha_id: linha.id,
      tipo_dia_id: valor.tipo.trim(),
      horas: lidas.horas,
    }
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

function ViagemCartao({ viagem, linha, tiposDia, aoEscrever }) {
  const [aEditar, setAEditar] = useState(false)
  const [valor, setValor] = useState(VAZIO)
  const escrita = useEscrita()
  const paragens = linha.paragens ?? []

  async function guardar(evento) {
    evento.preventDefault()
    const alteracoes = {}
    if (valor.tipo.trim()) {
      if (!FORMATO_ID_HORARIO.test(valor.tipo.trim())) {
        escrita.avisar('O ID do tipo de dia tem de 1 a 20 letras, algarismos, "-" ou "_".')
        return
      }
      alteracoes.tipo_dia_id = valor.tipo.trim()
    }
    if (valor.capacidade.trim()) {
      const capacidade = lerCapacidade(valor.capacidade)
      if (capacidade === null) {
        escrita.avisar('A capacidade é um número inteiro de 1 a 2000.')
        return
      }
      alteracoes.capacidade = capacidade
    }
    // As horas substituem-se todas: só vão se alguma foi preenchida, e então têm de estar todas
    if (paragens.some((_, i) => (valor.horas[i] ?? '').trim())) {
      const lidas = lerHoras(paragens.map((_, i) => valor.horas[i] ?? ''))
      if (lidas.erro) {
        escrita.avisar(lidas.erro)
        return
      }
      alteracoes.horas = lidas.horas
    }
    if (Object.keys(alteracoes).length === 0) {
      escrita.avisar('Preencha pelo menos um dos campos a alterar.')
      return
    }
    const resposta = await escrita.executar(() => alterarViagem(viagem.id, alteracoes), 'Viagem alterada.')
    if (resposta) {
      aoEscrever()
      setAEditar(false)
      setValor(VAZIO)
    }
  }

  return (
    <li>
      <article className="cartao" aria-label={`Viagem ${viagem.id}`}>
        <h3>
          {viagem.id} · partida às {viagem.partida}
        </h3>
        <p className="formulario">
          <button
            type="button"
            className="botao botao-secundario"
            aria-label={`Alterar a viagem ${viagem.id}`}
            onClick={() => setAEditar(!aEditar)}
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
        {aEditar && (
          <form className="formulario" onSubmit={guardar}>
            <p className="ajuda">
              Só se envia o que preencher. As horas mudam todas de uma vez: preencha uma por paragem.
            </p>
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
