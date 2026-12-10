// RF-10, RF-11 (#161): os campos de uma perturbação. O elemento do âmbito escolhe-se sempre
// numa lista, nunca se escreve o ID. As listas das viagens e das paragens do âmbito só se
// pedem quando fazem falta.
import { useCallback } from 'react'
import { obterParagensDaLinha } from '../../api/core.js'
import { obterViagensGestao } from '../../api/gestao.js'
import { usePedido } from '../../hooks/usePedido.js'
import {
  AMBITOS,
  MAX_ATRASO_MIN,
  MAX_DESCRICAO_PERTURBACAO,
} from '../../utils/perturbacaoFormulario.js'
import { TIPOS_PERTURBACAO } from '../../utils/perturbacoes.js'
import { Erro } from '../Estados.jsx'

export default function CamposPerturbacao({ valor, aoMudar, linhas, paragens }) {
  const mudar = (campos) => aoMudar({ ...valor, ...campos })
  const precisaViagens = valor.ambito === 'viagem'
  const carregarViagens = useCallback(
    async (sinal) => {
      if (!precisaViagens) return []
      return Promise.all(
        linhas.map(async (linha) => ({
          linha,
          viagens: await obterViagensGestao(linha.id, { sinal }),
        })),
      )
    },
    [precisaViagens, linhas],
  )
  const viagens = usePedido(carregarViagens)
  const grupos = viagens.dados ?? []

  return (
    <>
      <div className="campo">
        <label htmlFor="perturbacao-tipo">Tipo</label>
        <select
          id="perturbacao-tipo"
          value={valor.tipo}
          onChange={(e) => mudar({ tipo: e.target.value })}
        >
          <option value="">Escolha um tipo</option>
          {Object.entries(TIPOS_PERTURBACAO).map(([id, nome]) => (
            <option key={id} value={id}>
              {nome}
            </option>
          ))}
        </select>
      </div>
      <div className="campo">
        <label htmlFor="perturbacao-ambito">Âmbito</label>
        <select
          id="perturbacao-ambito"
          value={valor.ambito}
          // Outro âmbito: o elemento e as paragens escolhidos deixam de servir
          onChange={(e) => mudar({ ambito: e.target.value, elemento: '', paragens: [] })}
        >
          <option value="">Escolha um âmbito</option>
          {Object.entries(AMBITOS).map(([id, nome]) => (
            <option key={id} value={id}>
              {nome}
            </option>
          ))}
        </select>
      </div>

      {valor.ambito && valor.ambito !== 'periodo' && (
        <div className="campo">
          <label htmlFor="perturbacao-elemento">Elemento afetado</label>
          <select
            id="perturbacao-elemento"
            value={valor.elemento}
            onChange={(e) => mudar({ elemento: e.target.value, paragens: [] })}
          >
            <option value="">Escolha o elemento</option>
            <OpcoesElemento valor={valor} linhas={linhas} paragens={paragens} grupos={grupos} />
          </select>
          {precisaViagens && viagens.aCarregar && <p className="ajuda">A carregar as viagens…</p>}
          {precisaViagens && viagens.erro && (
            <Erro erro={viagens.erro} tentarDeNovo={viagens.tentarDeNovo} />
          )}
        </div>
      )}

      <div className="campo">
        <label htmlFor="perturbacao-descricao">Descrição</label>
        <textarea
          id="perturbacao-descricao"
          rows={3}
          cols={40}
          maxLength={MAX_DESCRICAO_PERTURBACAO}
          value={valor.descricao}
          onChange={(e) => mudar({ descricao: e.target.value })}
        />
      </div>
      <div className="campo">
        <label htmlFor="perturbacao-inicio">Início</label>
        <input
          id="perturbacao-inicio"
          type="datetime-local"
          value={valor.inicio}
          onChange={(e) => mudar({ inicio: e.target.value })}
        />
      </div>
      <div className="campo">
        <label htmlFor="perturbacao-fim">Fim previsto (opcional)</label>
        <input
          id="perturbacao-fim"
          type="datetime-local"
          value={valor.fim}
          onChange={(e) => mudar({ fim: e.target.value })}
        />
      </div>

      {valor.tipo === 'atraso' && (
        <div className="campo">
          <label htmlFor="perturbacao-atraso">Atraso em minutos</label>
          <input
            id="perturbacao-atraso"
            type="number"
            min={1}
            max={MAX_ATRASO_MIN}
            value={valor.atraso}
            onChange={(e) => mudar({ atraso: e.target.value })}
          />
        </div>
      )}

      {valor.tipo === 'desvio' && (
        <ParagensNaoServidas valor={valor} mudar={mudar} paragens={paragens} grupos={grupos} />
      )}
    </>
  )
}

// O elemento guardado continua na lista mesmo que já não seja escolhível (p. ex. desativado)
function OpcoesElemento({ valor, linhas, paragens, grupos }) {
  const { ambito, elemento } = valor
  let ids
  let opcoes
  if (ambito === 'viagem') {
    const comEscolhiveis = grupos.map(({ linha, viagens }) => ({
      linha,
      viagens: viagens.filter((v) => v.ativa || v.id === elemento),
    }))
    ids = comEscolhiveis.flatMap((g) => g.viagens.map((v) => v.id))
    opcoes = comEscolhiveis.map(({ linha, viagens }) => (
      <optgroup key={linha.id} label={`${linha.id}: ${linha.nome}`}>
        {viagens.map((v) => (
          <option key={v.id} value={v.id}>
            {v.id} · partida às {v.horas[0]} ({v.tipo_dia_id})
          </option>
        ))}
      </optgroup>
    ))
  } else {
    const lista = ambito === 'linha' ? linhas : paragens
    ids = lista.map((x) => x.id)
    opcoes = lista.map((x) => (
      <option key={x.id} value={x.id}>
        {x.id}: {x.nome}
      </option>
    ))
  }
  return (
    <>
      {elemento && !ids.includes(elemento) && <option value={elemento}>{elemento}</option>}
      {opcoes}
    </>
  )
}

// A-08: as paragens que o desvio deixa de servir, só as do âmbito
function ParagensNaoServidas({ valor, mudar, paragens, grupos }) {
  const { ambito, elemento } = valor
  let linhaId = ''
  if (ambito === 'linha') linhaId = elemento
  if (ambito === 'viagem') {
    linhaId = grupos.find((g) => g.viagens.some((v) => v.id === elemento))?.linha.id ?? ''
  }
  const carregar = useCallback(
    async (sinal) => (linhaId ? obterParagensDaLinha(linhaId, { sinal }) : []),
    [linhaId],
  )
  const daLinha = usePedido(carregar)

  let opcoes = daLinha.dados ?? []
  if (ambito === 'periodo') opcoes = paragens
  if (ambito === 'paragem') opcoes = paragens.filter((p) => p.id === elemento)
  // As já escolhidas aparecem sempre, para se poderem tirar
  const fora = valor.paragens.filter((id) => !opcoes.some((p) => p.id === id))
  const todas = [...opcoes, ...fora.map((id) => ({ id, nome: id }))]

  const alternar = (id) => (e) =>
    mudar({
      paragens: e.target.checked
        ? [...valor.paragens, id]
        : valor.paragens.filter((outro) => outro !== id),
    })

  return (
    <fieldset className="campo">
      <legend>Paragens não servidas</legend>
      {todas.length === 0 && (
        <p className="ajuda">Escolha primeiro o âmbito e o elemento para ver as paragens.</p>
      )}
      {linhaId && daLinha.erro && (
        <Erro erro={daLinha.erro} tentarDeNovo={daLinha.tentarDeNovo} />
      )}
      {todas.map((p) => (
        <label key={p.id} className="opcao">
          <input type="checkbox" checked={valor.paragens.includes(p.id)} onChange={alternar(p.id)} />
          {p.nome}
        </label>
      ))}
    </fieldset>
  )
}
