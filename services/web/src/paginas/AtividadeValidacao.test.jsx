import { describe, expect, it } from 'vitest'
import { screen, within } from '@testing-library/react'
import { falha, ok, semRede, simularApi } from '../testes/api.js'
import { renderNaRota } from '../testes/render.jsx'
import { passageiro, sessaoFalsa, soStaff } from '../testes/sessao.js'
import { instanteDeLisboa } from '../utils/horas.js'

const URL = '/api/bilhetes/validacoes'
const CODIGO = 'Qm9sZXRvLWRlLXRlc3RlMQ'

const item = (n, extra = {}) => ({
  validacao_id: String(n),
  bilhete_id: 10 + n,
  tipo_bilhete_id: 'SIMPLES',
  linha_id: 'L1',
  viagem_id: `V${n}`,
  data_servico: '2026-12-01',
  paragem_id: 'P1',
  validado_em: '2026-12-01T08:05:00+00:00',
  ...extra,
})
const resposta = (validacoes, extra = {}) =>
  ok({ validacoes, pagina: 1, limite: 50, tem_seguinte: false, ...extra })

describe('RF-35: atividade de validação', () => {
  it('mostra as validações com data e hora de Lisboa, e nunca o código', async () => {
    const api = simularApi({
      [URL + '?limite=50&pagina=1']: resposta([
        item(1, { validado_em: '2026-07-01T08:05:00+01:00', codigo: CODIGO }),
        item(2),
      ]),
    })
    renderNaRota('/gestao/validacoes', { sessao: soStaff() })

    expect(await screen.findByText('01/07/2026, 08:05')).toBeVisible()
    expect(screen.getByText('01/12/2026, 08:05')).toBeVisible()
    const linhas = screen.getAllByRole('row')
    expect(within(linhas[1]).getByText('V1')).toBeVisible()
    expect(within(linhas[1]).getByText('11')).toBeVisible()
    expect(within(linhas[1]).getByText('01/12/2026')).toBeVisible()
    expect(document.body.innerHTML).not.toContain(CODIGO)
    expect(api.pedidos[0].cabecalhos.Authorization).toBe('Bearer token-da-sara')
  })

  it('os filtros vão para o pedido (datas com o offset de Lisboa) e para o URL', async () => {
    const api = simularApi({
      [URL + '?limite=50&pagina=1']: resposta([]),
      [URL +
      '?linha_id=L1&desde=2026-07-01T08%3A00%3A00%2B01%3A00&ate=2026-12-01T08%3A00%3A00%2B00%3A00&limite=50&pagina=1']:
        resposta([item(1)]),
    })
    const { utilizador } = renderNaRota('/gestao/validacoes', { sessao: soStaff() })
    await screen.findByText('Sem validações para estes filtros')

    await utilizador.type(screen.getByLabelText('Linha'), 'L1')
    await utilizador.type(screen.getByLabelText('Desde'), '2026-07-01T08:00')
    await utilizador.type(screen.getByLabelText('Até'), '2026-12-01T08:00')
    await utilizador.click(screen.getByRole('button', { name: 'Procurar' }))

    expect(await screen.findByText('V1')).toBeVisible()
    expect(api.urls().at(-1)).toContain('linha_id=L1')
    expect(api.urls().at(-1)).toContain('desde=2026-07-01T08%3A00%3A00%2B01%3A00')
  })

  it('os filtros do URL entram no formulário e no pedido', async () => {
    const api = simularApi({
      [URL + '?bilhete_id=12&viagem_id=V2&limite=50&pagina=1']: resposta([item(2)]),
    })
    renderNaRota('/gestao/validacoes?bilhete_id=12&viagem_id=V2', { sessao: soStaff() })

    expect(await screen.findByText('V2')).toBeVisible()
    expect(screen.getByLabelText('Bilhete (ID)')).toHaveValue('12')
    expect(screen.getByLabelText('Viagem')).toHaveValue('V2')
    expect(api.urls()).toHaveLength(1)
  })

  it('o "até" é exclusivo e diz-se junto ao campo', async () => {
    simularApi({ [URL + '?limite=50&pagina=1']: resposta([]) })
    renderNaRota('/gestao/validacoes', { sessao: soStaff() })

    expect(await screen.findByText(/exclusivo/)).toBeVisible()
  })

  it('paginação: Seguinte e Anterior com a página e o tem_seguinte da API', async () => {
    const api = simularApi({
      [URL + '?limite=50&pagina=1']: resposta([item(1)], { tem_seguinte: true }),
      [URL + '?limite=50&pagina=2']: resposta([item(2)], { pagina: 2 }),
    })
    const { utilizador } = renderNaRota('/gestao/validacoes', { sessao: soStaff() })

    await screen.findByText('V1')
    expect(screen.getByRole('button', { name: 'Anterior' })).toBeDisabled()
    await utilizador.click(screen.getByRole('button', { name: 'Seguinte' }))
    expect(await screen.findByText('V2')).toBeVisible()
    expect(screen.getByText('Página 2')).toBeVisible()
    expect(screen.getByRole('button', { name: 'Seguinte' })).toBeDisabled()

    await utilizador.click(screen.getByRole('button', { name: 'Anterior' }))
    expect(await screen.findByText('V1')).toBeVisible()
    expect(api.urls()).toHaveLength(3)
  })

  it('lista vazia', async () => {
    simularApi({ [URL + '?limite=50&pagina=1']: resposta([]) })
    renderNaRota('/gestao/validacoes', { sessao: soStaff() })

    expect(await screen.findByText('Sem validações para estes filtros')).toBeVisible()
  })

  it.each([
    [401, 'sessão'],
    [403, 'não tem permissão'],
  ])('erro %s', async (estado, texto) => {
    simularApi({ [URL + '?limite=50&pagina=1']: falha(estado) })
    renderNaRota('/gestao/validacoes', { sessao: soStaff() })

    expect(await screen.findByRole('alert')).toHaveTextContent(texto)
  })

  it('422: mostra a mensagem dos filtros', async () => {
    simularApi({
      [URL + '?limite=50&pagina=1']: falha(422, { detail: 'desde tem de ser anterior a ate' }),
    })
    renderNaRota('/gestao/validacoes', { sessao: soStaff() })

    expect(await screen.findByRole('alert')).toHaveTextContent('desde tem de ser anterior a ate')
  })

  it('erro de rede: deixa tentar de novo', async () => {
    const api = simularApi({
      [URL + '?limite=50&pagina=1']: { sequencia: [semRede(), resposta([item(1)])] },
    })
    const { utilizador } = renderNaRota('/gestao/validacoes', { sessao: soStaff() })

    await utilizador.click(await screen.findByRole('button', { name: 'Tentar de novo' }))
    expect(await screen.findByText('V1')).toBeVisible()
    expect(api.urls()).toHaveLength(2)
  })

  it('texto livre entra sempre como texto', async () => {
    simularApi({ [URL + '?limite=50&pagina=1']: resposta([item(1, { linha_id: '<img src=x>' })]) })
    renderNaRota('/gestao/validacoes', { sessao: soStaff() })

    expect(await screen.findByText('<img src=x>')).toBeVisible()
    expect(document.querySelector('main img')).toBeNull()
  })

  it('o código do bilhete nunca vai para o URL nem para o storage', async () => {
    simularApi({ [URL + '?limite=50&pagina=1']: resposta([item(1, { codigo: CODIGO })]) })
    renderNaRota('/gestao/validacoes', { sessao: soStaff() })

    await screen.findByText('V1')
    expect(window.location.href).not.toContain(CODIGO)
    expect(localStorage.length).toBe(0)
    expect(sessionStorage.length).toBe(0)
  })
})

describe('RF-51: atividade de validação só para o staff', () => {
  it('o passageiro: "Sem permissão", sem pedidos', () => {
    const api = simularApi({})
    renderNaRota('/gestao/validacoes', { sessao: passageiro() })

    expect(screen.getByRole('heading', { level: 1, name: 'Sem permissão' })).toBeVisible()
    expect(api.fetch).not.toHaveBeenCalled()
  })

  it('sem sessão leva ao login', () => {
    const sessao = sessaoFalsa()
    const api = simularApi({})
    renderNaRota('/gestao/validacoes', { sessao })

    expect(sessao.entrar).toHaveBeenCalled()
    expect(api.fetch).not.toHaveBeenCalled()
  })
})

describe('#88: instanteDeLisboa', () => {
  it('usa o offset de Lisboa no verão e no inverno, e nas mudanças de hora', () => {
    expect(instanteDeLisboa('2026-07-01T08:00')).toBe('2026-07-01T08:00:00+01:00')
    expect(instanteDeLisboa('2026-12-01T08:00')).toBe('2026-12-01T08:00:00+00:00')
    expect(instanteDeLisboa('2026-03-29T00:30')).toBe('2026-03-29T00:30:00+00:00')
    expect(instanteDeLisboa('2026-03-29T03:00')).toBe('2026-03-29T03:00:00+01:00')
    expect(instanteDeLisboa('2026-10-25T03:00')).toBe('2026-10-25T03:00:00+00:00')
  })

  it('texto inválido dá null', () => {
    expect(instanteDeLisboa('')).toBeNull()
    expect(instanteDeLisboa('2026-02-31T10:00')).toBeNull()
    expect(instanteDeLisboa('abc')).toBeNull()
  })
})
