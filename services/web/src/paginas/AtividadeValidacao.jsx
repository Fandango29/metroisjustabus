// RF-35 (#88): a atividade de validação, para o staff. Só dentro de uma RotaProtegida
// papel="staff". Os filtros ficam no URL (a página pode ser partilhada e recarregada) e o
// "Procurar" aplica-os. A API nunca devolve o código do bilhete, por isso nunca aparece aqui.
import { useCallback, useState } from 'react'
import { useSearchParams } from 'react-router'
import { obterValidacoes } from '../api/bilhetes.js'
import { ResultadoPedido, Vazio } from '../componentes/Estados.jsx'
import { usePedido } from '../hooks/usePedido.js'
import { dataLegivel, dataHoraDeInstante, instanteDeLisboa } from '../utils/horas.js'

const LIMITE = 50
const CAMPOS_TEXTO = ['bilhete_id', 'linha_id', 'viagem_id']
const CAMPOS_DATA = ['desde', 'ate']

const lerPagina = (texto) => (/^[1-9]\d{0,5}$/.test(texto ?? '') ? Number(texto) : 1)

export default function AtividadeValidacao() {
  const [params, setParams] = useSearchParams()
  const pagina = lerPagina(params.get('pagina'))
  const bilhete = params.get('bilhete_id') ?? ''
  const linha = params.get('linha_id') ?? ''
  const viagem = params.get('viagem_id') ?? ''
  const desde = params.get('desde') ?? ''
  const ate = params.get('ate') ?? ''

  const carregar = useCallback(
    (sinal) =>
      obterValidacoes(
        {
          bilhete_id: bilhete.trim(),
          linha_id: linha.trim(),
          viagem_id: viagem.trim(),
          desde: instanteDeLisboa(desde),
          ate: instanteDeLisboa(ate),
          limite: LIMITE,
          pagina,
        },
        { sinal },
      ),
    [bilhete, linha, viagem, desde, ate, pagina],
  )
  const pedido = usePedido(carregar)

  function procurar(valores) {
    const novos = new URLSearchParams()
    for (const campo of [...CAMPOS_TEXTO, ...CAMPOS_DATA]) {
      const valor = valores[campo].trim()
      if (valor) novos.set(campo, valor)
    }
    setParams(novos)
  }

  function irParaPagina(nova) {
    const novos = new URLSearchParams(params)
    if (nova > 1) novos.set('pagina', String(nova))
    else novos.delete('pagina')
    setParams(novos)
  }

  return (
    <>
      <title>Atividade de validação · MetroIsJustABus</title>
      <h1>Atividade de validação</h1>
      <p>As validações de bilhetes registadas, da mais recente para a mais antiga.</p>

      {/* A chave refaz o formulário quando o URL muda (p. ex. com o botão "Voltar") */}
      <Filtros
        key={JSON.stringify([bilhete, linha, viagem, desde, ate])}
        inicial={{ bilhete_id: bilhete, linha_id: linha, viagem_id: viagem, desde, ate }}
        aoProcurar={procurar}
      />

      <ResultadoPedido pedido={pedido} textoACarregar="A carregar a atividade…">
        {(resposta) =>
          resposta.validacoes.length === 0 ? (
            <Vazio>Sem validações para estes filtros</Vazio>
          ) : (
            <>
              <Tabela validacoes={resposta.validacoes} />
              <nav className="paginacao" aria-label="Páginas de resultados">
                <button
                  type="button"
                  className="botao"
                  disabled={pagina <= 1}
                  onClick={() => irParaPagina(pagina - 1)}
                >
                  Anterior
                </button>
                <span>Página {resposta.pagina}</span>
                <button
                  type="button"
                  className="botao"
                  disabled={!resposta.tem_seguinte}
                  onClick={() => irParaPagina(pagina + 1)}
                >
                  Seguinte
                </button>
              </nav>
            </>
          )
        }
      </ResultadoPedido>
    </>
  )
}

function Filtros({ inicial, aoProcurar }) {
  const [valores, setValores] = useState(inicial)
  const mudar = (campo) => (evento) => setValores({ ...valores, [campo]: evento.target.value })

  return (
    <form
      className="formulario"
      onSubmit={(evento) => {
        evento.preventDefault()
        aoProcurar(valores)
      }}
    >
      <div className="campo">
        <label htmlFor="filtro-bilhete">Bilhete (ID)</label>
        <input
          id="filtro-bilhete"
          type="text"
          inputMode="numeric"
          maxLength={10}
          autoComplete="off"
          value={valores.bilhete_id}
          onChange={mudar('bilhete_id')}
        />
      </div>
      <div className="campo">
        <label htmlFor="filtro-linha">Linha</label>
        <input
          id="filtro-linha"
          type="text"
          maxLength={10}
          autoComplete="off"
          value={valores.linha_id}
          onChange={mudar('linha_id')}
        />
      </div>
      <div className="campo">
        <label htmlFor="filtro-viagem">Viagem</label>
        <input
          id="filtro-viagem"
          type="text"
          maxLength={20}
          autoComplete="off"
          value={valores.viagem_id}
          onChange={mudar('viagem_id')}
        />
      </div>
      <div className="campo">
        <label htmlFor="filtro-desde">Desde</label>
        <input
          id="filtro-desde"
          type="datetime-local"
          value={valores.desde}
          onChange={mudar('desde')}
        />
        <p className="ajuda">Hora de Lisboa; inclui este instante.</p>
      </div>
      <div className="campo">
        <label htmlFor="filtro-ate">Até</label>
        <input id="filtro-ate" type="datetime-local" value={valores.ate} onChange={mudar('ate')} />
        <p className="ajuda">Hora de Lisboa; exclusivo: não inclui este instante.</p>
      </div>
      <button type="submit" className="botao">
        Procurar
      </button>
    </form>
  )
}

function Tabela({ validacoes }) {
  return (
    <table className="tabela-responsiva">
      <caption className="so-leitor">Validações</caption>
      <thead>
        <tr>
          <th scope="col">Data e hora</th>
          <th scope="col">Linha</th>
          <th scope="col">Viagem</th>
          <th scope="col">Data de serviço</th>
          <th scope="col">Paragem</th>
          <th scope="col">Tipo de bilhete</th>
          <th scope="col">Bilhete</th>
        </tr>
      </thead>
      <tbody>
        {validacoes.map((v) => (
          <tr key={v.validacao_id}>
            <td data-rotulo="Data e hora">{dataHoraDeInstante(v.validado_em)}</td>
            <td data-rotulo="Linha">{v.linha_id}</td>
            <td data-rotulo="Viagem">{v.viagem_id}</td>
            <td data-rotulo="Data de serviço">{dataLegivel(v.data_servico)}</td>
            <td data-rotulo="Paragem">{v.paragem_id}</td>
            <td data-rotulo="Tipo de bilhete">{v.tipo_bilhete_id}</td>
            <td data-rotulo="Bilhete">{v.bilhete_id}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
