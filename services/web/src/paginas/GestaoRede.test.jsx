import { describe, expect, it } from 'vitest'
import { screen, waitFor, within } from '@testing-library/react'
import { criado, emSequencia, falha, ok, simularApi } from '../testes/api.js'
import { renderNaRota } from '../testes/render.jsx'
import { passageiro, sessaoFalsa, soStaff, staff } from '../testes/sessao.js'

const CORE = '/api/core'
const LINHAS = [{ id: 'L1', nome: 'Linha Um' }]
const PARAGENS_L1 = [
  { id: 'P1', nome: 'Alfa', ordem: 1 },
  { id: 'P2', nome: 'Beta', ordem: 2 },
]
const HORARIO = {
  linha_id: 'L1',
  data: '2026-12-04',
  tipo_dia: { id: 'util', nome: 'Dia útil' },
  viagens: [{ id: 'V1', partida: '08:00', estado: 'normal', passagens: [] }],
}
const PARAGENS = [
  { id: 'P1', nome: 'Alfa', ativa: true },
  { id: 'P2', nome: 'Beta', ativa: true },
  { id: 'P3', nome: 'Gama', ativa: false },
]
const TIPOS = {
  tipos_dia: [
    { id: 'sab', nome: 'Sábado' },
    { id: 'util', nome: 'Dia útil' },
  ],
  excecoes: [{ data: '2026-12-25', tipo_dia_id: 'sab', descricao: 'Natal' }],
}
const VIAGENS = [
  { id: 'V1', linha_id: 'L1', tipo_dia_id: 'util', capacidade: 80, ativa: true, horas: ['08:00', '08:10'] },
  { id: 'V0', linha_id: 'L1', tipo_dia_id: 'sab', capacidade: 60, ativa: false, horas: ['07:00', '07:10'] },
]
const BASE = {
  [`${CORE}/gestao/paragens`]: ok(PARAGENS),
  [`${CORE}/gestao/tipos-dia`]: ok(TIPOS),
  [`${CORE}/gestao/viagens`]: ok(VIAGENS),
  [`${CORE}/linhas`]: ok(LINHAS),
  [`${CORE}/linhas/L1/paragens`]: ok(PARAGENS_L1),
  [`${CORE}/linhas/L1/horario`]: ok(HORARIO),
}
const escritas = (api) => api.pedidos.filter((p) => p.metodo !== 'GET')
const abrir = async (extra = {}) => {
  const api = simularApi({ ...BASE, ...extra })
  const ecra = renderNaRota('/gestao/rede', { sessao: staff() })
  await screen.findByRole('heading', { name: 'Paragens' })
  return { api, ...ecra }
}

describe('RF-15 a RF-17: gestão da rede, quem entra', () => {
  it('um visitante vai para o login e quem não é staff vê "Sem permissão", sem pedidos', async () => {
    const api = simularApi({})
    const visitante = sessaoFalsa()
    renderNaRota('/gestao/rede', { sessao: visitante })
    await waitFor(() => expect(visitante.entrar).toHaveBeenCalled())
    expect(api.pedidos).toEqual([])
  })

  it('o passageiro sem o papel staff não vê a página', () => {
    const api = simularApi({})
    renderNaRota('/gestao/rede', { sessao: passageiro() })
    expect(screen.getByRole('heading', { name: 'Sem permissão' })).toBeVisible()
    expect(screen.queryByRole('heading', { name: 'Gestão da rede' })).toBeNull()
    expect(api.pedidos).toEqual([])
  })

  it('o staff vê as quatro secções, com o estado das paragens em texto', async () => {
    await abrir()
    for (const nome of ['Paragens', 'Linhas', 'Tipos de dia e calendário', 'Viagens']) {
      expect(screen.getByRole('heading', { level: 2, name: nome })).toBeVisible()
    }
    expect(within(screen.getByRole('article', { name: 'Paragem P1' })).getByText('Ativa')).toBeVisible()
    // As listas vêm do Core, também o que está desativado
    const inativa = screen.getByRole('article', { name: 'Paragem P3' })
    expect(within(inativa).getByText('Inativa')).toBeVisible()
    expect(within(inativa).queryByRole('button', { name: /Desativar/ })).toBeNull()
    expect(screen.getByRole('article', { name: 'Tipo de dia util' })).toBeVisible()
    expect(screen.getByRole('article', { name: 'Tipo de dia sab' })).toBeVisible()
    expect(screen.getByRole('list', { name: 'Exceções do calendário' })).toHaveTextContent('25/12/2026: sab (Natal)')
  })

  it('uma linha cujo horário dá 404 está desativada e já não aceita viagens nem desativar', async () => {
    simularApi({ ...BASE, [`${CORE}/linhas/L1/horario`]: falha(404, { detail: 'Linha não encontrada' }) })
    renderNaRota('/gestao/rede', { sessao: staff() })
    const cartao = await screen.findByRole('article', { name: 'Linha L1' })
    expect(within(cartao).getByText('Inativa')).toBeVisible()
    expect(within(cartao).queryByRole('button', { name: /Desativar/ })).toBeNull()
    expect(screen.queryByRole('option', { name: /L1: Linha Um/ })).toBeNull()
  })

  it('só com o papel staff (sem passageiro) também entra', async () => {
    simularApi(BASE)
    renderNaRota('/gestao/rede', { sessao: soStaff() })
    expect(await screen.findByRole('heading', { name: 'Gestão da rede' })).toBeVisible()
  })
})

describe('RF-15: paragens', () => {
  it('criar envia {id, nome} e recarrega a lista', async () => {
    const { api, utilizador } = await abrir({
      [`${CORE}/gestao/paragens`]: emSequencia(ok(PARAGENS), ok([...PARAGENS, { id: 'P9', nome: 'Nova', ativa: true }])),
      [`POST ${CORE}/paragens`]: criado({ id: 'P9', nome: 'Nova', ativa: true }),
    })
    await utilizador.type(screen.getByLabelText('ID da nova paragem'), ' P9 ')
    await utilizador.type(screen.getByLabelText('Nome da nova paragem'), 'Nova')
    await utilizador.click(screen.getByRole('button', { name: 'Criar paragem' }))

    expect(await screen.findByText('Paragem criada.')).toBeVisible()
    expect(escritas(api)).toMatchObject([{ metodo: 'POST', url: `${CORE}/paragens`, corpo: { id: 'P9', nome: 'Nova' } }])
    expect(await screen.findByRole('article', { name: 'Paragem P9' })).toBeVisible()
    expect(api.urls().filter((u) => u === `${CORE}/gestao/paragens`)).toHaveLength(2)
  })

  it('um ID repetido (409) mostra a mensagem da API junto do formulário', async () => {
    const { utilizador } = await abrir({
      [`POST ${CORE}/paragens`]: falha(409, { detail: 'Já existe uma paragem com este ID' }),
    })
    await utilizador.type(screen.getByLabelText('ID da nova paragem'), 'P1')
    await utilizador.type(screen.getByLabelText('Nome da nova paragem'), 'Outra')
    await utilizador.click(screen.getByRole('button', { name: 'Criar paragem' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Já existe uma paragem com este ID.')
  })

  it('um 422 mostra a mensagem da API e um ID inválido nem sai do browser', async () => {
    const { api, utilizador } = await abrir({
      [`POST ${CORE}/paragens`]: falha(422, { detail: 'nome inválido' }),
    })
    await utilizador.type(screen.getByLabelText('ID da nova paragem'), 'a b')
    await utilizador.type(screen.getByLabelText('Nome da nova paragem'), 'X')
    await utilizador.click(screen.getByRole('button', { name: 'Criar paragem' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Indique um ID')
    expect(escritas(api)).toEqual([])

    await utilizador.clear(screen.getByLabelText('ID da nova paragem'))
    await utilizador.type(screen.getByLabelText('ID da nova paragem'), 'P8')
    await utilizador.click(screen.getByRole('button', { name: 'Criar paragem' }))
    expect(await screen.findByText('nome inválido.')).toBeVisible()
  })

  it('alterar o nome envia o PATCH', async () => {
    const { api, utilizador } = await abrir({
      [`PATCH ${CORE}/paragens/P1`]: ok({ id: 'P1', nome: 'Alfa 2', ativa: true }),
    })
    const campo = screen.getByLabelText('Nome da paragem P1')
    await utilizador.clear(campo)
    await utilizador.type(campo, 'Alfa 2')
    const cartao = screen.getByRole('article', { name: 'Paragem P1' })
    await utilizador.click(within(cartao).getByRole('button', { name: 'Guardar nome' }))
    await screen.findByText('Nome guardado.')
    expect(escritas(api)).toMatchObject([{ metodo: 'PATCH', url: `${CORE}/paragens/P1`, corpo: { nome: 'Alfa 2' } }])
  })

  it('desativar pede confirmação na página: o primeiro botão não envia, o segundo sim', async () => {
    const { api, utilizador } = await abrir({
      [`POST ${CORE}/paragens/P2/desativar`]: ok({ id: 'P2', nome: 'Beta', ativa: false }),
    })
    await utilizador.click(screen.getByRole('button', { name: 'Desativar a paragem P2' }))
    expect(escritas(api)).toEqual([])
    await utilizador.click(screen.getByRole('button', { name: 'Cancelar' }))
    expect(screen.queryByRole('button', { name: 'Confirmar desativação' })).toBeNull()

    await utilizador.click(screen.getByRole('button', { name: 'Desativar a paragem P2' }))
    await utilizador.click(screen.getByRole('button', { name: 'Confirmar desativação' }))
    expect(await screen.findByText('Paragem desativada.')).toBeVisible()
    expect(escritas(api)).toMatchObject([{ metodo: 'POST', url: `${CORE}/paragens/P2/desativar` }])
    await waitFor(() =>
      expect(api.urls().filter((u) => u === `${CORE}/gestao/paragens`)).toHaveLength(2),
    )
  })

  it('desativar uma paragem numa linha ativa (409) mostra a frase da API', async () => {
    const { utilizador } = await abrir({
      [`POST ${CORE}/paragens/P1/desativar`]: falha(409, { detail: 'A paragem está numa linha ativa' }),
    })
    await utilizador.click(screen.getByRole('button', { name: 'Desativar a paragem P1' }))
    await utilizador.click(screen.getByRole('button', { name: 'Confirmar desativação' }))
    expect(await screen.findByText('A paragem está numa linha ativa.')).toBeVisible()
  })
})

describe('RF-16: linhas', () => {
  it('criar escolhe as paragens por ordem, com subir e descer, e envia a sequência', async () => {
    const { api, utilizador } = await abrir({
      [`POST ${CORE}/linhas`]: criado({ id: 'L2', nome: 'Dois', ativa: true, paragens: [] }),
    })
    await utilizador.type(screen.getByLabelText('ID da nova linha'), 'L2')
    await utilizador.type(screen.getByLabelText('Nome da nova linha'), 'Dois')
    const escolher = screen.getByLabelText('Paragem a acrescentar', { selector: '#nova-linha-escolher' })
    // Só as paragens ativas se podem escolher
    expect(within(escolher).queryByRole('option', { name: /Gama/ })).toBeNull()
    await utilizador.selectOptions(escolher, 'P1')
    const formulario = screen.getByRole('form', { name: 'Nova linha' })
    await utilizador.click(within(formulario).getByRole('button', { name: 'Acrescentar ao fim' }))
    await utilizador.selectOptions(escolher, 'P2')
    await utilizador.click(within(formulario).getByRole('button', { name: 'Acrescentar ao fim' }))
    await utilizador.click(within(formulario).getByRole('button', { name: 'Subir Beta' }))

    const ordem = within(within(formulario).getByRole('list', { name: 'Sequência das paragens' }))
      .getAllByRole('listitem')
      .map((li) => li.textContent)
    expect(ordem[0]).toContain('Beta')
    expect(ordem[1]).toContain('Alfa')

    await utilizador.click(within(formulario).getByRole('button', { name: 'Criar linha' }))
    expect(await screen.findByText('Linha criada.')).toBeVisible()
    expect(escritas(api)).toMatchObject([
      { metodo: 'POST', url: `${CORE}/linhas`, corpo: { id: 'L2', nome: 'Dois', paragens: ['P2', 'P1'] } },
    ])
  })

  it('uma sequência com menos de 2 paragens não é enviada', async () => {
    const { api, utilizador } = await abrir()
    await utilizador.type(screen.getByLabelText('ID da nova linha'), 'L2')
    await utilizador.type(screen.getByLabelText('Nome da nova linha'), 'Dois')
    await utilizador.click(screen.getByRole('button', { name: 'Criar linha' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('pelo menos 2 paragens')
    expect(escritas(api)).toEqual([])
  })

  it('alterar o nome envia o PATCH', async () => {
    const { api, utilizador } = await abrir({
      [`PATCH ${CORE}/linhas/L1`]: ok({ id: 'L1', nome: 'Um', ativa: true, paragens: PARAGENS_L1 }),
    })
    const campo = screen.getByLabelText('Nome da linha L1')
    await utilizador.clear(campo)
    await utilizador.type(campo, 'Um')
    const cartao = screen.getByRole('article', { name: 'Linha L1' })
    await utilizador.click(within(cartao).getByRole('button', { name: 'Guardar nome' }))
    await screen.findByText('Nome guardado.')
    expect(escritas(api)).toMatchObject([{ metodo: 'PATCH', url: `${CORE}/linhas/L1`, corpo: { nome: 'Um' } }])
  })

  it('substituir a sequência envia o PUT e, com viagens (409), mostra a frase da API', async () => {
    const { api, utilizador } = await abrir({
      [`PUT ${CORE}/linhas/L1/paragens`]: falha(409, { detail: 'A linha já tem viagens' }),
    })
    await utilizador.click(screen.getByRole('button', { name: 'Substituir a sequência da linha L1' }))
    expect(screen.getByText(/um percurso novo é uma linha nova/)).toBeVisible()
    await utilizador.click(screen.getByRole('button', { name: 'Subir Beta' }))
    await utilizador.click(screen.getByRole('button', { name: 'Guardar a sequência' }))
    expect(await screen.findByText('A linha já tem viagens.')).toBeVisible()
    expect(escritas(api)).toMatchObject([
      { metodo: 'PUT', url: `${CORE}/linhas/L1/paragens`, corpo: { paragens: ['P2', 'P1'] } },
    ])
  })

  it('desativar uma linha pede confirmação e envia o POST', async () => {
    const { api, utilizador } = await abrir({
      [`POST ${CORE}/linhas/L1/desativar`]: ok({ id: 'L1', nome: 'Linha Um', ativa: false, paragens: PARAGENS_L1 }),
    })
    await utilizador.click(screen.getByRole('button', { name: 'Desativar a linha L1' }))
    expect(escritas(api)).toEqual([])
    await utilizador.click(screen.getByRole('button', { name: 'Confirmar desativação' }))
    await screen.findByText('Linha desativada.')
    expect(escritas(api)).toMatchObject([{ metodo: 'POST', url: `${CORE}/linhas/L1/desativar` }])
  })
})

describe('RF-17: tipos de dia e calendário', () => {
  it('criar um tipo de dia envia {id, nome}', async () => {
    const { api, utilizador } = await abrir({
      [`POST ${CORE}/tipos-dia`]: criado({ id: 'feriado', nome: 'Feriado' }),
      [`${CORE}/gestao/tipos-dia`]: emSequencia(
        ok(TIPOS),
        ok({ ...TIPOS, tipos_dia: [...TIPOS.tipos_dia, { id: 'feriado', nome: 'Feriado' }] }),
      ),
    })
    await utilizador.type(screen.getByLabelText('ID do novo tipo de dia'), 'feriado')
    await utilizador.type(screen.getByLabelText('Nome do novo tipo de dia'), 'Feriado')
    await utilizador.click(screen.getByRole('button', { name: 'Criar tipo de dia' }))
    expect(await screen.findByText('Tipo de dia criado.')).toBeVisible()
    expect(escritas(api)).toMatchObject([
      { metodo: 'POST', url: `${CORE}/tipos-dia`, corpo: { id: 'feriado', nome: 'Feriado' } },
    ])
    expect(await screen.findByRole('article', { name: 'Tipo de dia feriado' })).toBeVisible()
  })

  it('alterar o nome de um tipo de dia envia o PATCH', async () => {
    const { api, utilizador } = await abrir({
      [`PATCH ${CORE}/tipos-dia/util`]: ok({ id: 'util', nome: 'Útil' }),
    })
    const campo = screen.getByLabelText('Nome do tipo de dia util')
    await utilizador.clear(campo)
    await utilizador.type(campo, 'Útil')
    const cartao = screen.getByRole('article', { name: 'Tipo de dia util' })
    await utilizador.click(within(cartao).getByRole('button', { name: 'Guardar nome' }))
    await screen.findByText('Nome guardado.')
    expect(escritas(api)).toMatchObject([{ metodo: 'PATCH', url: `${CORE}/tipos-dia/util`, corpo: { nome: 'Útil' } }])
  })

  it('a exceção do calendário faz PUT na data e um tipo inexistente (422) mostra a frase', async () => {
    const { api, utilizador } = await abrir({
      [`PUT ${CORE}/calendario-excecoes/2026-12-25`]: falha(422, { detail: 'tipo de dia inexistente' }),
    })
    await utilizador.type(screen.getByLabelText('Data da exceção'), '2026-12-25')
    await utilizador.selectOptions(screen.getByLabelText('Tipo de dia da exceção'), 'util')
    await utilizador.type(screen.getByLabelText('Descrição da exceção'), 'Natal')
    await utilizador.click(screen.getByRole('button', { name: 'Guardar exceção' }))
    expect(await screen.findByText('tipo de dia inexistente.')).toBeVisible()
    expect(escritas(api)).toMatchObject([
      {
        metodo: 'PUT',
        url: `${CORE}/calendario-excecoes/2026-12-25`,
        corpo: { tipo_dia_id: 'util', descricao: 'Natal' },
      },
    ])
  })
})

describe('RF-17: viagens', () => {
  async function comLinha(extra) {
    const ecra = await abrir(extra)
    await ecra.utilizador.selectOptions(screen.getByLabelText('Linha das viagens'), 'L1')
    await screen.findByRole('article', { name: 'Viagem V1' })
    return ecra
  }

  it('escolher a linha mostra todas as suas viagens, ativas e inativas, pedidas por linha_id', async () => {
    const { api } = await comLinha()
    expect(screen.getByRole('heading', { name: /V1 · partida às 08:00/ })).toBeVisible()
    const inativa = screen.getByRole('article', { name: 'Viagem V0' })
    expect(within(inativa).getByText('Inativa')).toBeVisible()
    expect(within(inativa).getByText(/Sábado · capacidade 60/)).toBeVisible()
    expect(within(inativa).getByText('Alfa 07:00 → Beta 07:10')).toBeVisible()
    expect(within(inativa).queryByRole('button', { name: /Alterar|Desativar/ })).toBeNull()
    expect(api.urls()).toContain(`${CORE}/gestao/viagens?linha_id=L1`)
  })

  it('criar envia uma hora por paragem pela ordem da sequência (até 47:59) e a capacidade', async () => {
    const { api, utilizador } = await comLinha({
      [`POST ${CORE}/viagens`]: criado({ id: 'V2', linha_id: 'L1', tipo_dia_id: 'util', capacidade: 50, ativa: true, horas: [] }),
    })
    await utilizador.type(screen.getByLabelText('ID da nova viagem'), 'V2')
    await utilizador.selectOptions(screen.getByLabelText('Tipo de dia da viagem nova'), 'util')
    await utilizador.type(screen.getByLabelText('Capacidade da viagem nova'), '50')
    await utilizador.type(screen.getByLabelText(/Hora em Alfa .*viagem nova/), '23:50')
    await utilizador.type(screen.getByLabelText(/Hora em Beta .*viagem nova/), '47:59')
    await utilizador.click(screen.getByRole('button', { name: 'Criar viagem' }))

    expect(await screen.findByText('Viagem criada.')).toBeVisible()
    expect(escritas(api)).toMatchObject([
      {
        metodo: 'POST',
        url: `${CORE}/viagens`,
        corpo: { id: 'V2', linha_id: 'L1', tipo_dia_id: 'util', capacidade: 50, horas: ['23:50', '47:59'] },
      },
    ])
    await waitFor(() =>
      expect(api.urls().filter((u) => u.startsWith(`${CORE}/gestao/viagens`))).toHaveLength(2),
    )
  })

  it('horas que diminuem, fora de 47:59 ou em falta não são enviadas', async () => {
    const { api, utilizador } = await comLinha()
    await utilizador.type(screen.getByLabelText('ID da nova viagem'), 'V2')
    await utilizador.selectOptions(screen.getByLabelText('Tipo de dia da viagem nova'), 'util')
    await utilizador.type(screen.getByLabelText(/Hora em Alfa .*viagem nova/), '09:00')
    await utilizador.type(screen.getByLabelText(/Hora em Beta .*viagem nova/), '08:00')
    await utilizador.click(screen.getByRole('button', { name: 'Criar viagem' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('não podem diminuir')

    await utilizador.clear(screen.getByLabelText(/Hora em Beta .*viagem nova/))
    await utilizador.type(screen.getByLabelText(/Hora em Beta .*viagem nova/), '48:00')
    await utilizador.click(screen.getByRole('button', { name: 'Criar viagem' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('de 00:00 a 47:59')
    expect(escritas(api)).toEqual([])
  })

  it('um ID repetido (409) mostra a frase da API junto do formulário', async () => {
    const { utilizador } = await comLinha({
      [`POST ${CORE}/viagens`]: falha(409, { detail: 'Já existe uma viagem com este ID' }),
    })
    await utilizador.type(screen.getByLabelText('ID da nova viagem'), 'V1')
    await utilizador.selectOptions(screen.getByLabelText('Tipo de dia da viagem nova'), 'util')
    await utilizador.type(screen.getByLabelText(/Hora em Alfa .*viagem nova/), '08:00')
    await utilizador.type(screen.getByLabelText(/Hora em Beta .*viagem nova/), '08:10')
    await utilizador.click(screen.getByRole('button', { name: 'Criar viagem' }))
    expect(await screen.findByText('Já existe uma viagem com este ID.')).toBeVisible()
  })

  it('alterar abre com os valores atuais e só envia o que mudou, com as horas todas pela ordem', async () => {
    const { api, utilizador } = await comLinha({
      [`PATCH ${CORE}/viagens/V1`]: ok({ id: 'V1', linha_id: 'L1', tipo_dia_id: 'sab', capacidade: 80, ativa: true, horas: [] }),
    })
    await utilizador.click(screen.getByRole('button', { name: 'Alterar a viagem V1' }))
    expect(screen.getByLabelText('Capacidade da viagem V1')).toHaveValue('80')
    expect(screen.getByLabelText(/Hora em Beta .*viagem V1/)).toHaveValue('08:10')

    await utilizador.click(screen.getByRole('button', { name: 'Guardar alterações' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Não mudou nada')
    expect(escritas(api)).toEqual([])

    await utilizador.selectOptions(screen.getByLabelText('Tipo de dia da viagem V1'), 'sab')
    const beta = screen.getByLabelText(/Hora em Beta .*viagem V1/)
    await utilizador.clear(beta)
    await utilizador.type(beta, '08:15')
    await utilizador.click(screen.getByRole('button', { name: 'Guardar alterações' }))
    await waitFor(() => expect(escritas(api)).toHaveLength(1))
    expect(escritas(api)[0]).toMatchObject({
      metodo: 'PATCH',
      url: `${CORE}/viagens/V1`,
      corpo: { tipo_dia_id: 'sab', horas: ['08:00', '08:15'] },
    })
    expect(escritas(api)[0].corpo).not.toHaveProperty('capacidade')
  })

  it('alterar só a capacidade envia só a capacidade', async () => {
    const { api, utilizador } = await comLinha({
      [`PATCH ${CORE}/viagens/V1`]: ok({ id: 'V1', linha_id: 'L1', tipo_dia_id: 'util', capacidade: 90, ativa: true, horas: [] }),
    })
    await utilizador.click(screen.getByRole('button', { name: 'Alterar a viagem V1' }))
    const campo = screen.getByLabelText('Capacidade da viagem V1')
    await utilizador.clear(campo)
    await utilizador.type(campo, '90')
    await utilizador.click(screen.getByRole('button', { name: 'Guardar alterações' }))
    await waitFor(() => expect(escritas(api)).toHaveLength(1))
    expect(escritas(api)[0].corpo).toEqual({ capacidade: 90 })
  })

  it('desativar uma viagem pede confirmação e envia o POST', async () => {
    const { api, utilizador } = await comLinha({
      [`POST ${CORE}/viagens/V1/desativar`]: ok({ id: 'V1', linha_id: 'L1', tipo_dia_id: 'util', capacidade: 80, ativa: false, horas: [] }),
    })
    await utilizador.click(screen.getByRole('button', { name: 'Desativar a viagem V1' }))
    expect(escritas(api)).toEqual([])
    await utilizador.click(screen.getByRole('button', { name: 'Confirmar desativação' }))
    await waitFor(() => expect(escritas(api)).toHaveLength(1))
    expect(escritas(api)[0]).toMatchObject({ metodo: 'POST', url: `${CORE}/viagens/V1/desativar` })
  })
})
