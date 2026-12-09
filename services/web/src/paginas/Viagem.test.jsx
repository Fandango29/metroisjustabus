import { describe, expect, it } from 'vitest'
import { screen, within } from '@testing-library/react'
import { emSequencia, falha, fixarAgora, ok, semRede, simularApi } from '../testes/api.js'
import { renderNaRota } from '../testes/render.jsx'
import { HORARIO_L1 } from '../testes/dados.js'

const GENERICA = 'Não foi possível obter a informação. Tente de novo dentro de instantes.'
let api

/** RF-43: a página da viagem também pede o nível de lotação (resposta simulada, sempre a mesma). */
const lotacao = (id) => ({
  [`/api/core/viagens/${id}/lotacao`]: ok({ viagem: id, data: '2026-12-04', nivel: 'baixa' }),
})

/** Detalhe da viagem como o Core o devolve (RF-06), a partir de uma viagem do horário. */
function detalhe(indice, extra = {}) {
  const { id, partida, estado, atraso_minutos, passagens } = HORARIO_L1.viagens[indice]
  return {
    id,
    linha_id: 'L1',
    partida,
    estado,
    ...(atraso_minutos ? { atraso_minutos } : {}),
    passagens,
    data: '2026-12-04',
    ...extra,
  }
}

describe('RF-06: detalhe de uma viagem', () => {
  it('mostra a linha, o dia de serviço, a partida, o estado e as passagens pela ordem', async () => {
    api = simularApi({ '/api/core/viagens/L1-U-0700': ok(detalhe(0)), ...lotacao('L1-U-0700') })
    renderNaRota('/viagens/L1-U-0700?data=2026-12-04')

    expect(screen.getByRole('heading', { level: 1, name: 'Viagem L1-U-0700' })).toBeVisible()
    expect(await screen.findByRole('link', { name: 'L1' })).toHaveAttribute(
      'href',
      '/linhas/L1?data=2026-12-04',
    )
    expect(screen.getByText('04/12/2026')).toBeVisible()
    expect(screen.getByText('Normal')).toBeVisible()
    const passagens = screen.getByRole('region', { name: 'Passagens nas paragens' })
    const itens = within(passagens).getAllByRole('listitem')
    expect(itens.map((i) => i.textContent)).toEqual([
      '07:00 Hospital',
      '07:10 Centro',
      '07:25 Universidade',
    ])
    expect(within(itens[1]).getByRole('link', { name: 'Centro' })).toHaveAttribute(
      'href',
      '/paragens/P02',
    )
    expect(api.urls().filter((u) => !u.includes('/lotacao'))).toEqual([
      '/api/core/viagens/L1-U-0700?data=2026-12-04',
    ])
  })

  it('por omissão pede a viagem de hoje em Lisboa', async () => {
    fixarAgora('2026-12-04T10:00:00Z')
    api = simularApi({ '/api/core/viagens/L1-U-0700': ok(detalhe(0)), ...lotacao('L1-U-0700') })
    renderNaRota('/viagens/L1-U-0700')

    await screen.findByText('Normal')
    expect(api.urls().filter((u) => !u.includes('/lotacao'))).toEqual([
      '/api/core/viagens/L1-U-0700?data=2026-12-04',
    ])
  })

  it('RF-08: atrasada mostra os minutos e avisa que as horas já os incluem', async () => {
    api = simularApi({ '/api/core/viagens/L1-U-1230': ok(detalhe(1)), ...lotacao('L1-U-1230') })
    renderNaRota('/viagens/L1-U-1230?data=2026-12-04')

    expect(await screen.findByText('Atrasada, 10 min de atraso')).toBeVisible()
    expect(screen.getByText('As horas já incluem o atraso.')).toBeVisible()
  })

  it('RF-08: cancelada está escrita e as horas ficam riscadas', async () => {
    api = simularApi({ '/api/core/viagens/L1-U-1800': ok(detalhe(2)), ...lotacao('L1-U-1800') })
    renderNaRota('/viagens/L1-U-1800?data=2026-12-04')

    expect(await screen.findByText('Cancelada')).toBeVisible()
    expect(screen.getByRole('region', { name: 'Passagens nas paragens' })).toHaveClass(
      'viagem-cancelada',
    )
  })

  it('RF-08: desviada marca a paragem não servida', async () => {
    api = simularApi({ '/api/core/viagens/L1-U-2000': ok(detalhe(3)), ...lotacao('L1-U-2000') })
    renderNaRota('/viagens/L1-U-2000?data=2026-12-04')

    expect(await screen.findByText('Desviada')).toBeVisible()
    const naoServida = screen.getByText('Paragem não servida').closest('li')
    expect(naoServida).toHaveTextContent('Centro')
  })

  it('A-17: a viagem das 24:30 mostra 00:30 (+1) e as passagens depois da meia-noite', async () => {
    api = simularApi({ '/api/core/viagens/L1-U-2430': ok(detalhe(4)), ...lotacao('L1-U-2430') })
    renderNaRota('/viagens/L1-U-2430?data=2026-12-04')

    await screen.findByText('Normal')
    const horas = [...document.querySelectorAll('.hora')].map((h) => h.textContent)
    expect(horas[0]).toBe('00:30 (+1) do dia seguinte')
    expect(horas.slice(1)).toEqual([
      '00:30 (+1) do dia seguinte',
      '00:40 (+1) do dia seguinte',
      '00:55 (+1) do dia seguinte',
    ])
    expect(document.body).not.toHaveTextContent('24:30')
  })

  it('um estado desconhecido não esconde a viagem', async () => {
    api = simularApi({
      '/api/core/viagens/L1-U-0700': ok(detalhe(0, { estado: 'suspensa' })),
      ...lotacao('L1-U-0700'),
    })
    renderNaRota('/viagens/L1-U-0700?data=2026-12-04')

    expect(await screen.findByText('Estado desconhecido')).toBeVisible()
  })
})

describe('RF-06: erros', () => {
  it('404 de uma viagem que não circula nesse dia mostra a frase do Core', async () => {
    api = simularApi({
      '/api/core/viagens/L1-U-0700': falha(404, {
        detail: 'A viagem não se realiza nesta data: circula em dia útil',
      }),
    })
    renderNaRota('/viagens/L1-U-0700?data=2026-12-05')

    const alerta = await screen.findByRole('alert')
    expect(alerta).toHaveTextContent('Esta viagem não foi encontrada nesta data.')
    expect(alerta).toHaveTextContent('A viagem não se realiza nesta data: circula em dia útil.')
    expect(within(alerta).getByRole('link', { name: 'Ver as linhas e os horários' })).toBeVisible()
  })

  it('404 sem frase do Core mostra só a mensagem da página', async () => {
    api = simularApi({ '/api/core/viagens/X': falha(404, {}) })
    renderNaRota('/viagens/X?data=2026-12-05')

    const alerta = await screen.findByRole('alert')
    expect(alerta).toHaveTextContent('Esta viagem não foi encontrada nesta data.')
    expect(within(alerta).getAllByRole('paragraph')).toHaveLength(2)
  })

  it('422: data inválida mostra a mensagem do Core', async () => {
    api = simularApi({
      '/api/core/viagens/L1-U-0700': falha(422, {
        detail: 'Data inválida: usar o formato AAAA-MM-DD',
      }),
    })
    renderNaRota('/viagens/L1-U-0700?data=amanha')

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Data inválida: usar o formato AAAA-MM-DD.',
    )
    expect(api.urls()).toEqual(['/api/core/viagens/L1-U-0700?data=amanha'])
  })

  it('422 sem frase do Core mostra uma mensagem genérica de pedido inválido', async () => {
    api = simularApi({ '/api/core/viagens/L1-U-0700': falha(422, { detail: [{ msg: 'x' }] }) })
    renderNaRota('/viagens/L1-U-0700?data=2026-12-04')

    expect(await screen.findByRole('alert')).toHaveTextContent('O pedido não é válido.')
  })

  it('falha de rede: mensagem genérica e "Tentar de novo"', async () => {
    api = simularApi({
      '/api/core/viagens/L1-U-0700': emSequencia(semRede(), ok(detalhe(0))),
      ...lotacao('L1-U-0700'),
    })
    const { utilizador } = renderNaRota('/viagens/L1-U-0700?data=2026-12-04')

    expect(await screen.findByRole('alert')).toHaveTextContent(GENERICA)
    await utilizador.click(screen.getByRole('button', { name: 'Tentar de novo' }))

    expect(await screen.findByText('Normal')).toBeVisible()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })
})
