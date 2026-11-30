import { describe, expect, it } from 'vitest'
import { screen, within } from '@testing-library/react'
import { emSequencia, falha, ok, semRede, simularApi } from '../testes/api.js'
import { renderNaRota } from '../testes/render.jsx'
import { PARAGEM_P02, PROXIMAS_P02 } from '../testes/dados.js'

const GENERICA = 'Não foi possível obter a informação. Tente de novo dentro de instantes.'
const PROXIMAS = '/api/core/paragens/P02/proximas-passagens'
let api

function respostas(outras = {}) {
  return {
    '/api/core/paragens/P02': ok(PARAGEM_P02),
    [PROXIMAS]: ok(PROXIMAS_P02),
    ...outras,
  }
}

async function passagem(viagemId) {
  const ligacao = await screen.findByRole('link', { name: `Ver viagem ${viagemId}` })
  return ligacao.closest('li')
}

describe('RF-03: uma paragem e as linhas que a servem', () => {
  it('mostra o nome e as linhas, com ligações', async () => {
    api = simularApi(respostas())
    renderNaRota('/paragens/P02')

    expect(await screen.findByRole('heading', { level: 1, name: 'Centro' })).toBeVisible()
    const linhas = screen.getByRole('region', { name: 'Linhas que servem esta paragem' })
    const ligacoes = within(linhas).getAllByRole('link')
    expect(ligacoes.map((l) => l.textContent)).toEqual([
      'L1 Hospital - Universidade',
      'L2 Estação - Universidade',
    ])
    expect(ligacoes[0]).toHaveAttribute('href', '/linhas/L1')
    expect(screen.getByRole('link', { name: 'Perturbações nesta paragem' })).toHaveAttribute(
      'href',
      '/perturbacoes?paragem=P02',
    )
    expect(api.urls()).toEqual([
      '/api/core/paragens/P02',
      `${PROXIMAS}?limite=10`,
    ])
  })

  it('paragem sem linhas ativas mostra uma mensagem', async () => {
    api = simularApi(respostas({ '/api/core/paragens/P02': ok({ ...PARAGEM_P02, linhas: [] }) }))
    renderNaRota('/paragens/P02')

    expect(await screen.findByText('Nenhuma linha ativa serve esta paragem.')).toBeVisible()
  })

  it('404: paragem inexistente, com ligação para as linhas', async () => {
    api = simularApi({
      '/api/core/paragens/P99': falha(404, { detail: 'Paragem não encontrada' }),
      '/api/core/paragens/P99/proximas-passagens': falha(404, { detail: 'Paragem não encontrada' }),
    })
    renderNaRota('/paragens/P99')

    const alerta = await screen.findByRole('alert')
    expect(alerta).toHaveTextContent('Esta paragem não existe.')
    expect(within(alerta).getByRole('link')).toHaveAttribute('href', '/linhas')
    expect(screen.getAllByRole('alert')).toHaveLength(1)
  })

  it('falha de rede na paragem: mensagem genérica e "Tentar de novo"', async () => {
    api = simularApi(respostas({ '/api/core/paragens/P02': emSequencia(semRede(), ok(PARAGEM_P02)) }))
    const { utilizador } = renderNaRota('/paragens/P02')

    const linhas = screen.getByRole('region', { name: 'Linhas que servem esta paragem' })
    expect(await within(linhas).findByRole('alert')).toHaveTextContent(GENERICA)
    expect(screen.getByRole('heading', { level: 1, name: 'Paragem P02' })).toBeVisible()

    await utilizador.click(within(linhas).getByRole('button', { name: 'Tentar de novo' }))

    expect(await screen.findByRole('heading', { level: 1, name: 'Centro' })).toBeVisible()
  })
})

describe('RF-05 e RF-08: próximas passagens', () => {
  it('mostra a hora, a linha, o estado e a ligação à viagem com a data de serviço', async () => {
    api = simularApi(respostas())
    renderNaRota('/paragens/P02')

    const prevista = await passagem('L2-U-1300')
    expect(within(prevista).getByText('13:12')).toBeVisible()
    expect(prevista).toHaveTextContent('L2 Estação - Universidade')
    expect(within(prevista).getByText('Prevista')).toBeVisible()
    expect(within(prevista).getByRole('link')).toHaveAttribute(
      'href',
      '/viagens/L2-U-1300?data=2026-12-04',
    )
  })

  it('os estados estão escritos: atrasada, cancelada, desviada e paragem não servida', async () => {
    api = simularApi(respostas())
    renderNaRota('/paragens/P02')

    expect(
      within(await passagem('L1-U-1230')).getByText('Atrasada, 10 min de atraso'),
    ).toBeVisible()
    const cancelada = await passagem('L1-U-1800')
    expect(within(cancelada).getByText('Cancelada')).toBeVisible()
    expect(cancelada).toHaveClass('viagem-cancelada')
    const desviada = await passagem('L1-U-2000')
    expect(within(desviada).getByText('Desviada')).toBeVisible()
    expect(within(desviada).getByText('Paragem não servida')).toBeVisible()
  })

  it('A-17: a passagem das 00:40 da viagem de sexta é (+1) e liga à viagem de sexta', async () => {
    api = simularApi(respostas())
    renderNaRota('/paragens/P02')

    const tardia = await passagem('L1-U-2430')
    expect(tardia.querySelector('.hora')).toHaveTextContent('00:40 (+1) do dia seguinte')
    expect(within(tardia).getByRole('link')).toHaveAttribute(
      'href',
      '/viagens/L1-U-2430?data=2026-12-04',
    )
  })

  it('sem mais passagens hoje mostra uma mensagem', async () => {
    api = simularApi(respostas({ [PROXIMAS]: ok([]) }))
    renderNaRota('/paragens/P02')

    expect(await screen.findByText('Não há mais passagens nesta paragem hoje.')).toBeVisible()
  })

  it('erro do servidor só nas passagens: a paragem continua e "Tentar de novo" volta a pedir', async () => {
    api = simularApi(respostas({ [PROXIMAS]: emSequencia(falha(500), ok(PROXIMAS_P02)) }))
    const { utilizador } = renderNaRota('/paragens/P02')

    const seccao = screen.getByRole('region', { name: 'Próximas passagens' })
    expect(await within(seccao).findByRole('alert')).toHaveTextContent(GENERICA)
    expect(screen.getByRole('heading', { level: 1, name: 'Centro' })).toBeVisible()

    await utilizador.click(within(seccao).getByRole('button', { name: 'Tentar de novo' }))

    await passagem('L1-U-1230')
  })

  it('IDs de viagem com caracteres especiais ficam codificados na ligação', async () => {
    const especial = { ...PROXIMAS_P02[1], viagem_id: 'V/1?x' }
    api = simularApi(respostas({ [PROXIMAS]: ok([especial]) }))
    renderNaRota('/paragens/P02')

    expect(await screen.findByRole('link', { name: 'Ver viagem V/1?x' })).toHaveAttribute(
      'href',
      '/viagens/V%2F1%3Fx?data=2026-12-04',
    )
  })
})
