import { describe, expect, it } from 'vitest'
import { screen, waitFor, within } from '@testing-library/react'
import { criado, emSequencia, falha, ok, simularApi } from '../testes/api.js'
import { renderNaRota } from '../testes/render.jsx'
import { passageiro, sessaoFalsa, soStaff } from '../testes/sessao.js'

const CORE = '/api/core'
const ROTA = '/gestao/perturbacoes'
const LISTA = `${CORE}/perturbacoes`
const HISTORICO = `${CORE}/gestao/perturbacoes/historico`
const LINHAS = [{ id: 'L1', nome: 'Linha Um' }]
const PARAGENS = [
  { id: 'P1', nome: 'Alfa' },
  { id: 'P2', nome: 'Beta' },
]
const VIAGENS = [
  { id: 'V1', linha_id: 'L1', tipo_dia_id: 'util', ativa: true, horas: ['08:00', '08:10'] },
  { id: 'V0', linha_id: 'L1', tipo_dia_id: 'sab', ativa: false, horas: ['07:00', '07:10'] },
]

const perturbacao = (id, extra = {}) => ({
  id,
  tipo: 'atraso',
  ambito: 'linha',
  elemento_id: 'L1',
  descricao: `Perturbação número ${id}`,
  estado: 'ativa',
  inicio: '2026-12-10T08:00:00+00:00',
  fim_previsto: '2026-12-10T18:00:00+00:00',
  atraso_minutos: 5,
  paragens_nao_servidas: [],
  ...extra,
})
const historico = (itens, extra = {}) =>
  ok({ itens, pagina: 1, limite: 100, tem_seguinte: false, ...extra })

const BASE = {
  [LISTA]: ok([]),
  [HISTORICO]: historico([]),
  [`${CORE}/linhas`]: ok(LINHAS),
  [`${CORE}/paragens`]: ok(PARAGENS),
  [`${CORE}/linhas/L1/paragens`]: ok(PARAGENS.map((p, i) => ({ ...p, ordem: i + 1 }))),
  [`${CORE}/gestao/viagens`]: ok(VIAGENS),
}
const escritas = (api) => api.pedidos.filter((p) => p.metodo !== 'GET')

async function abrir(extra = {}) {
  const api = simularApi({ ...BASE, ...extra })
  const ecra = renderNaRota(ROTA, { sessao: soStaff() })
  await screen.findByRole('button', { name: 'Registar perturbação' })
  return { api, ...ecra }
}

const campo = (nome) => screen.getByLabelText(nome)

async function preencher(utilizador, { tipo, ambito, elemento, descricao, inicio, fim }) {
  if (tipo) await utilizador.selectOptions(campo('Tipo'), tipo)
  if (ambito) await utilizador.selectOptions(campo('Âmbito'), ambito)
  if (elemento) {
    await screen.findByRole('option', { name: new RegExp(`^${elemento}\\b`) })
    await utilizador.selectOptions(campo('Elemento afetado'), elemento)
  }
  if (descricao) await utilizador.type(campo('Descrição'), descricao)
  if (inicio) await utilizador.type(campo('Início'), inicio)
  if (fim) await utilizador.type(campo('Fim previsto (opcional)'), fim)
}

const registar = (utilizador) =>
  utilizador.click(screen.getByRole('button', { name: 'Registar perturbação' }))

describe('RF-10, RF-11: gerir perturbações, quem entra', () => {
  it('um visitante vai para o login, sem pedidos', async () => {
    const api = simularApi({})
    const visitante = sessaoFalsa()
    renderNaRota(ROTA, { sessao: visitante })

    await waitFor(() => expect(visitante.entrar).toHaveBeenCalled())
    expect(screen.queryByRole('heading', { name: 'Gerir perturbações' })).toBeNull()
    expect(api.pedidos).toEqual([])
  })

  it('o passageiro sem o papel staff vê "Sem permissão", sem pedidos', () => {
    const api = simularApi({})
    renderNaRota(ROTA, { sessao: passageiro() })

    expect(screen.getByRole('heading', { name: 'Sem permissão' })).toBeVisible()
    expect(screen.queryByRole('heading', { name: 'Gerir perturbações' })).toBeNull()
    expect(api.pedidos).toEqual([])
  })
})

describe('RF-10: registar uma perturbação', () => {
  it('envia só os campos preenchidos, em hora de Lisboa, com o token, e atualiza a lista', async () => {
    const nova = perturbacao(7, { descricao: 'Obras na avenida' })
    const { api, utilizador } = await abrir({
      [LISTA]: emSequencia(ok([]), ok([nova])),
      [`POST ${LISTA}`]: criado(nova),
    })
    await screen.findByText('Não há perturbações ativas nem planeadas.')

    await preencher(utilizador, {
      tipo: 'atraso',
      ambito: 'linha',
      elemento: 'L1',
      descricao: 'Obras na avenida',
      // Verão: Lisboa está em +01:00
      inicio: '2026-07-01T08:05',
    })
    await utilizador.type(campo('Atraso em minutos'), '5')
    await registar(utilizador)

    expect(await screen.findByText('Perturbação registada.')).toBeVisible()
    expect(escritas(api)).toHaveLength(1)
    expect(escritas(api)[0].corpo).toEqual({
      tipo: 'atraso',
      ambito: 'linha',
      elemento_id: 'L1',
      descricao: 'Obras na avenida',
      inicio: '2026-07-01T08:05:00+01:00',
      atraso_minutos: 5,
    })
    expect(escritas(api)[0].cabecalhos.Authorization).toBe('Bearer token-da-sara')
    expect(await screen.findByRole('article', { name: 'Perturbação 7' })).toBeVisible()
    expect(campo('Descrição')).toHaveValue('')
  })

  it('o atraso, as paragens não servidas e o elemento só aparecem quando se aplicam', async () => {
    const { utilizador } = await abrir()
    const grupo = () => screen.queryByRole('group', { name: 'Paragens não servidas' })

    expect(screen.queryByLabelText('Atraso em minutos')).toBeNull()
    expect(screen.queryByLabelText('Elemento afetado')).toBeNull()
    expect(grupo()).toBeNull()

    await preencher(utilizador, { tipo: 'atraso', ambito: 'linha' })
    expect(campo('Atraso em minutos')).toBeVisible()
    expect(campo('Elemento afetado')).toBeVisible()
    expect(grupo()).toBeNull()

    await preencher(utilizador, { tipo: 'desvio', elemento: 'L1' })
    expect(screen.queryByLabelText('Atraso em minutos')).toBeNull()
    expect(await within(grupo()).findByRole('checkbox', { name: 'Beta' })).toBeVisible()

    await preencher(utilizador, { ambito: 'periodo' })
    expect(screen.queryByLabelText('Elemento afetado')).toBeNull()
  })

  it('um desvio numa viagem leva a viagem e as paragens não servidas da sua linha', async () => {
    const { api, utilizador } = await abrir({ [`POST ${LISTA}`]: criado(perturbacao(8)) })

    await preencher(utilizador, {
      tipo: 'desvio',
      ambito: 'viagem',
      elemento: 'V1',
      descricao: 'Rua cortada',
      inicio: '2026-12-10T08:00',
      fim: '2026-12-10T10:00',
    })
    // A viagem desativada não se pode escolher
    expect(screen.queryByRole('option', { name: /^V0\b/ })).toBeNull()
    await utilizador.click(await screen.findByRole('checkbox', { name: 'Beta' }))
    await registar(utilizador)

    await screen.findByText('Perturbação registada.')
    expect(escritas(api)[0].corpo).toEqual({
      tipo: 'desvio',
      ambito: 'viagem',
      elemento_id: 'V1',
      descricao: 'Rua cortada',
      inicio: '2026-12-10T08:00:00+00:00',
      fim_previsto: '2026-12-10T10:00:00+00:00',
      paragens_nao_servidas: ['P2'],
    })
  })

  it('no âmbito de período não envia elemento_id', async () => {
    const { api, utilizador } = await abrir({ [`POST ${LISTA}`]: criado(perturbacao(9)) })

    await preencher(utilizador, {
      tipo: 'outro',
      ambito: 'periodo',
      descricao: 'Greve',
      inicio: '2026-12-10T08:00',
    })
    await registar(utilizador)

    await screen.findByText('Perturbação registada.')
    expect(escritas(api)[0].corpo).toEqual({
      tipo: 'outro',
      ambito: 'periodo',
      descricao: 'Greve',
      inicio: '2026-12-10T08:00:00+00:00',
    })
  })

  it('mostra a frase do 422 do Core e mantém o formulário', async () => {
    const { utilizador } = await abrir({
      [`POST ${LISTA}`]: falha(422, { detail: 'O fim previsto tem de ser depois do início' }),
    })

    await preencher(utilizador, {
      tipo: 'outro',
      ambito: 'periodo',
      descricao: 'Greve',
      inicio: '2026-12-10T08:00',
      fim: '2026-12-10T07:00',
    })
    await registar(utilizador)

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'O fim previsto tem de ser depois do início.',
    )
    expect(campo('Descrição')).toHaveValue('Greve')
  })

  it('não faz o pedido com um atraso sem minutos', async () => {
    const { api, utilizador } = await abrir()

    await preencher(utilizador, {
      tipo: 'atraso',
      ambito: 'linha',
      elemento: 'L1',
      descricao: 'Trânsito',
      inicio: '2026-12-10T08:00',
    })
    await registar(utilizador)

    expect(await screen.findByRole('alert')).toHaveTextContent('Indique o atraso')
    expect(escritas(api)).toHaveLength(0)
  })
})

describe('RF-11: alterar uma perturbação', () => {
  const alterar = async (utilizador) =>
    utilizador.click(await screen.findByRole('button', { name: 'Alterar a perturbação 3' }))
  const guardar = (utilizador) =>
    utilizador.click(screen.getByRole('button', { name: 'Guardar alterações' }))

  it('abre o formulário preenchido e envia só o campo mudado', async () => {
    const antes = perturbacao(3)
    const { api, utilizador } = await abrir({
      [LISTA]: emSequencia(ok([antes]), ok([perturbacao(3, { descricao: 'Novo texto' })])),
      [`PATCH ${LISTA}/3`]: ok(antes),
    })
    await alterar(utilizador)

    expect(campo('Tipo')).toHaveValue('atraso')
    expect(campo('Elemento afetado')).toHaveValue('L1')
    expect(campo('Início')).toHaveValue('2026-12-10T08:00')
    expect(campo('Atraso em minutos')).toHaveValue(5)
    await utilizador.clear(campo('Descrição'))
    await utilizador.type(campo('Descrição'), 'Novo texto')
    await guardar(utilizador)

    expect(await screen.findByText('Perturbação alterada.')).toBeVisible()
    expect(escritas(api)[0].corpo).toEqual({ descricao: 'Novo texto' })
    const artigo = screen.getByRole('article', { name: 'Perturbação 3' })
    expect(await within(artigo).findByText('Novo texto')).toBeVisible()
  })

  it('ao mudar de atraso para cancelamento e tirar o fim, limpa os dois com null', async () => {
    const { api, utilizador } = await abrir({
      [LISTA]: ok([perturbacao(3)]),
      [`PATCH ${LISTA}/3`]: ok(perturbacao(3)),
    })
    await alterar(utilizador)
    await utilizador.selectOptions(campo('Tipo'), 'cancelamento')
    await utilizador.clear(campo('Fim previsto (opcional)'))
    await guardar(utilizador)

    await screen.findByText('Perturbação alterada.')
    expect(escritas(api)[0].corpo).toEqual({
      tipo: 'cancelamento',
      fim_previsto: null,
      atraso_minutos: null,
    })
  })

  it('sem mudanças não faz o pedido', async () => {
    const { api, utilizador } = await abrir({ [LISTA]: ok([perturbacao(3)]) })
    await alterar(utilizador)
    await guardar(utilizador)

    expect(await screen.findByRole('alert')).toHaveTextContent('Não mudou nada')
    expect(escritas(api)).toHaveLength(0)
  })

  it.each([
    [409, 'A perturbação está encerrada e já não pode ser alterada'],
    [404, 'Perturbação não encontrada'],
  ])('mostra a frase do %i do Core e atualiza a lista', async (estado, detail) => {
    const { utilizador } = await abrir({
      [LISTA]: emSequencia(ok([perturbacao(3)]), ok([])),
      [`PATCH ${LISTA}/3`]: falha(estado, { detail }),
    })
    await alterar(utilizador)
    await utilizador.type(campo('Descrição'), ' mais')
    await guardar(utilizador)

    expect(await screen.findByRole('alert')).toHaveTextContent(`${detail}.`)
    expect(await screen.findByText('Não há perturbações ativas nem planeadas.')).toBeVisible()
  })
})

describe('RF-11: encerrar uma perturbação', () => {
  const encerrar = (utilizador, id) =>
    utilizador.click(screen.getByRole('button', { name: `Encerrar a perturbação ${id}` }))
  const confirmar = (utilizador) =>
    utilizador.click(screen.getByRole('button', { name: 'Confirmar encerramento' }))

  it('pede confirmação na página antes de encerrar, e atualiza a lista', async () => {
    const { api, utilizador } = await abrir({
      [LISTA]: emSequencia(ok([perturbacao(3)]), ok([])),
      [`POST ${LISTA}/3/encerrar`]: ok(perturbacao(3)),
    })
    await screen.findByRole('article', { name: 'Perturbação 3' })

    await encerrar(utilizador, 3)
    expect(escritas(api)).toHaveLength(0)
    await utilizador.click(screen.getByRole('button', { name: 'Cancelar' }))
    expect(escritas(api)).toHaveLength(0)
    await encerrar(utilizador, 3)
    await confirmar(utilizador)

    expect(await screen.findByText('Perturbação encerrada.')).toBeVisible()
    expect(escritas(api)).toHaveLength(1)
    expect(escritas(api)[0].url).toBe(`${LISTA}/3/encerrar`)
    await waitFor(() =>
      expect(screen.queryByRole('article', { name: 'Perturbação 3' })).toBeNull(),
    )
  })

  it('as não encerradas com o fim já passado, de todas as páginas, só se encerram', async () => {
    const passada = (id, extra = {}) => ({
      ...perturbacao(id),
      estado: undefined,
      fim_previsto: '2026-12-01T10:00:00+00:00',
      encerrada_em: null,
      ...extra,
    })
    const jaEncerrada = passada(1, { encerrada_em: '2026-12-01T09:00:00+00:00' })
    const pagina1 = historico([jaEncerrada], { tem_seguinte: true })
    const { api, utilizador } = await abrir({
      [`${HISTORICO}?limite=100&pagina=1`]: pagina1,
      [`${HISTORICO}?limite=100&pagina=2`]: emSequencia(
        historico([passada(2)], { pagina: 2 }),
        historico([], { pagina: 2 }),
      ),
      [`POST ${LISTA}/2/encerrar`]: ok(passada(2)),
    })
    const seccao = screen.getByRole('region', { name: 'Por encerrar (fim previsto já passou)' })

    expect(await within(seccao).findByRole('article', { name: 'Perturbação 2' })).toBeVisible()
    expect(within(seccao).queryByRole('article', { name: 'Perturbação 1' })).toBeNull()
    expect(within(seccao).queryByRole('button', { name: /^Alterar/ })).toBeNull()

    await encerrar(utilizador, 2)
    await confirmar(utilizador)

    expect(await screen.findByText('Perturbação encerrada.')).toBeVisible()
    expect(escritas(api)[0].url).toBe(`${LISTA}/2/encerrar`)
    expect(await within(seccao).findByText('Não há perturbações por encerrar.')).toBeVisible()
  })

  it('um 404 ao encerrar mostra a frase do Core', async () => {
    const { utilizador } = await abrir({
      [LISTA]: ok([perturbacao(3)]),
      [`POST ${LISTA}/3/encerrar`]: falha(404, { detail: 'Perturbação não encontrada' }),
    })
    await screen.findByRole('article', { name: 'Perturbação 3' })
    await encerrar(utilizador, 3)
    await confirmar(utilizador)

    expect(await screen.findByRole('alert')).toHaveTextContent('Perturbação não encontrada.')
  })
})
