import { describe, expect, it } from 'vitest'
import { screen, waitFor, within } from '@testing-library/react'
import { falha, ok, simularApi } from '../testes/api.js'
import { renderNaRota } from '../testes/render.jsx'
import { passageiro, sessaoFalsa, soStaff } from '../testes/sessao.js'

const SUBS = '/api/notificacoes/subscricoes'
const PREFS = '/api/notificacoes/preferencias'
const LISTA = [
  { id: 7, tipo: 'linha', alvo_id: 'L1', ativa: true, criada_em: '2026-12-01T10:00:00+00:00' },
  { id: 8, tipo: 'paragem', alvo_id: 'P02', ativa: false, criada_em: '2026-12-02T10:00:00+00:00' },
]
const PREFS_OMISSAO = { canais: ['app'], tipos_evento: ['perturbacao', 'horario', 'rede'] }
const corpo = (api, metodo) => api.pedidos.find((p) => p.metodo === metodo)

describe('RF-52 a RF-54: página das subscrições', () => {
  it('só o passageiro a vê: um visitante vai para o login e o staff sem passageiro não entra', async () => {
    const api = simularApi({})
    const visitante = sessaoFalsa()
    renderNaRota('/subscricoes', { sessao: visitante })
    await waitFor(() => expect(visitante.entrar).toHaveBeenCalled())
    expect(api.pedidos).toEqual([])
  })

  it('o staff sem o papel passageiro vê "Sem permissão" e não faz pedidos', () => {
    const api = simularApi({})
    renderNaRota('/subscricoes', { sessao: soStaff() })
    expect(screen.getByRole('heading', { name: 'Sem permissão' })).toBeVisible()
    expect(api.pedidos).toEqual([])
  })

  it('lista as subscrições com ligação ao alvo e mostra as preferências por omissão', async () => {
    simularApi({ [SUBS]: ok(LISTA), [PREFS]: ok(PREFS_OMISSAO) })
    renderNaRota('/subscricoes', { sessao: passageiro() })

    expect(await screen.findByRole('link', { name: 'Linha L1' })).toHaveAttribute('href', '/linhas/L1')
    expect(screen.getByRole('link', { name: 'Paragem P02' })).toHaveAttribute('href', '/paragens/P02')
    expect(screen.getByText(/Desativada/)).toBeVisible()
    expect(await screen.findByRole('checkbox', { name: /Na aplicação/ })).toBeChecked()
    expect(screen.getByRole('checkbox', { name: /Por email/ })).not.toBeChecked()
    expect(screen.getByRole('checkbox', { name: 'Alterações da rede' })).toBeChecked()
  })

  it('mostra o estado vazio', async () => {
    simularApi({ [SUBS]: ok([]), [PREFS]: ok(PREFS_OMISSAO) })
    renderNaRota('/subscricoes', { sessao: passageiro() })
    expect(await screen.findByText('Ainda não tem subscrições.')).toBeVisible()
  })

  it('subscrever envia o tipo e o ID e refaz a lista', async () => {
    const api = simularApi({
      [SUBS]: { sequencia: [ok([]), ok(LISTA)] },
      [PREFS]: ok(PREFS_OMISSAO),
    })
    // O POST e o GET vão para o mesmo caminho: separa-se pelo método
    const fetchOriginal = api.fetch.getMockImplementation()
    api.fetch.mockImplementation(async (url, opcoes = {}) =>
      opcoes.method === 'POST'
        ? (api.pedidos.push({ url, metodo: 'POST', corpo: JSON.parse(opcoes.body) }),
          new Response(JSON.stringify(LISTA[0]), { status: 201 }))
        : fetchOriginal(url, opcoes),
    )
    const { utilizador } = renderNaRota('/subscricoes', { sessao: passageiro() })
    await screen.findByText('Ainda não tem subscrições.')

    await utilizador.selectOptions(screen.getByLabelText('Tipo'), 'viagem')
    await utilizador.type(screen.getByLabelText('ID'), ' V1-U ')
    await utilizador.click(screen.getByRole('button', { name: 'Subscrever' }))

    expect(await screen.findByText('Subscrição criada.')).toBeVisible()
    expect(corpo(api, 'POST').corpo).toEqual({ tipo: 'viagem', alvo_id: 'V1-U' })
    expect(await screen.findByRole('link', { name: 'Linha L1' })).toBeVisible()
  })

  it('um ID fora do formato não envia nada', async () => {
    const api = simularApi({ [SUBS]: ok([]), [PREFS]: ok(PREFS_OMISSAO) })
    const { utilizador } = renderNaRota('/subscricoes', { sessao: passageiro() })
    await screen.findByText('Ainda não tem subscrições.')
    await utilizador.type(screen.getByLabelText('ID'), 'a/b')
    await utilizador.click(screen.getByRole('button', { name: 'Subscrever' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Indique um ID')
    expect(api.pedidos.some((p) => p.metodo === 'POST')).toBe(false)
  })

  it('remover envia o DELETE do ID certo', async () => {
    const api = simularApi({ [SUBS]: ok(LISTA), [PREFS]: ok(PREFS_OMISSAO) })
    const original = api.fetch.getMockImplementation()
    api.fetch.mockImplementation(async (url, opcoes = {}) =>
      opcoes.method === 'DELETE'
        ? (api.pedidos.push({ url, metodo: 'DELETE' }), new Response(null, { status: 204 }))
        : original(url, opcoes),
    )
    const { utilizador } = renderNaRota('/subscricoes', { sessao: passageiro() })
    await utilizador.click(await screen.findByRole('button', { name: 'Remover a subscrição: Linha L1' }))
    await waitFor(() => expect(corpo(api, 'DELETE')).toBeTruthy())
    expect(corpo(api, 'DELETE').url).toBe('/api/notificacoes/subscricoes/7')
  })

  it('guardar as preferências envia os canais e os tipos escolhidos', async () => {
    const api = simularApi({ [SUBS]: ok([]), [PREFS]: ok(PREFS_OMISSAO) })
    const original = api.fetch.getMockImplementation()
    api.fetch.mockImplementation(async (url, opcoes = {}) =>
      opcoes.method === 'PUT'
        ? (api.pedidos.push({ url, metodo: 'PUT', corpo: JSON.parse(opcoes.body) }),
          new Response(
            JSON.stringify({ canais: ['app', 'email'], tipos_evento: ['perturbacao'] }),
            { status: 200 },
          ))
        : original(url, opcoes),
    )
    const { utilizador } = renderNaRota('/subscricoes', { sessao: passageiro() })
    await utilizador.click(await screen.findByRole('checkbox', { name: /Por email/ }))
    await utilizador.click(screen.getByRole('checkbox', { name: 'Alterações de horário' }))
    await utilizador.click(screen.getByRole('checkbox', { name: 'Alterações da rede' }))
    await utilizador.click(screen.getByRole('button', { name: 'Guardar' }))

    expect(await screen.findByText('Preferências guardadas.')).toBeVisible()
    expect(corpo(api, 'PUT').corpo).toEqual({
      canais: ['app', 'email'],
      tipos_evento: ['perturbacao'],
    })
  })

  it('sem nenhum canal, não envia e avisa', async () => {
    const api = simularApi({ [SUBS]: ok([]), [PREFS]: ok(PREFS_OMISSAO) })
    const { utilizador } = renderNaRota('/subscricoes', { sessao: passageiro() })
    await utilizador.click(await screen.findByRole('checkbox', { name: /Na aplicação/ }))
    await utilizador.click(screen.getByRole('button', { name: 'Guardar' }))
    expect(await screen.findByText(/pelo menos um canal/)).toBeVisible()
    expect(api.pedidos.some((p) => p.metodo === 'PUT')).toBe(false)
  })

  it('um erro do servidor ao carregar mostra a mensagem genérica', async () => {
    simularApi({ [SUBS]: falha(500), [PREFS]: ok(PREFS_OMISSAO) })
    renderNaRota('/subscricoes', { sessao: passageiro() })
    expect(await screen.findAllByRole('alert')).not.toHaveLength(0)
    expect(within(document.body).queryByText('500')).toBeNull()
  })
})
