import { describe, expect, it } from 'vitest'
import { fireEvent, screen, within } from '@testing-library/react'
import { emSequencia, falha, fixarAgora, ok, simularApi } from '../testes/api.js'
import { renderNaRota } from '../testes/render.jsx'
import { HORARIO_L1, LINHAS, PARAGENS_L1 } from '../testes/dados.js'

const GENERICA = 'Não foi possível obter a informação. Tente de novo dentro de instantes.'
let api

function respostas(horario = ok(HORARIO_L1), outras = {}) {
  return {
    '/api/core/linhas': ok(LINHAS),
    '/api/core/linhas/L1/paragens': ok(PARAGENS_L1),
    '/api/core/linhas/L1/horario': horario,
    ...outras,
  }
}

/** O item do horário de uma viagem (encontrado pela ligação "Ver viagem <id>"). */
async function viagem(id) {
  const ligacao = await screen.findByRole('link', { name: `Ver viagem ${id}` })
  return ligacao.closest('li')
}

describe('RF-02: paragens de uma linha', () => {
  it('mostra o nome da linha e as paragens pela ordem do percurso, com ligações', async () => {
    api = simularApi(respostas())
    renderNaRota('/linhas/L1?data=2026-12-04')

    expect(
      await screen.findByRole('heading', { level: 1, name: 'Linha L1: Hospital - Universidade' }),
    ).toBeVisible()
    const seccao = screen.getByRole('region', { name: 'Paragens' })
    const ligacoes = within(seccao).getAllByRole('link')
    expect(ligacoes.map((l) => l.textContent)).toEqual(['Hospital', 'Centro', 'Universidade'])
    expect(ligacoes[1]).toHaveAttribute('href', '/paragens/P02')
    expect(screen.getByRole('link', { name: 'Perturbações desta linha' })).toHaveAttribute(
      'href',
      '/perturbacoes?linha=L1',
    )
  })

  it('sem a lista de linhas, o título fica só com o ID', async () => {
    api = simularApi(respostas(ok(HORARIO_L1), { '/api/core/linhas': falha(503) }))
    renderNaRota('/linhas/L1?data=2026-12-04')

    const seccao = screen.getByRole('region', { name: 'Paragens' })
    expect(await within(seccao).findByRole('link', { name: 'Centro' })).toBeVisible()
    expect(screen.getByRole('heading', { level: 1, name: 'Linha L1' })).toBeVisible()
  })

  it('linha sem paragens mostra uma mensagem', async () => {
    api = simularApi(respostas(ok(HORARIO_L1), { '/api/core/linhas/L1/paragens': ok([]) }))
    renderNaRota('/linhas/L1?data=2026-12-04')

    expect(await screen.findByText('Esta linha ainda não tem paragens.')).toBeVisible()
  })

  it('404: linha inexistente ou inativa, com ligação para a lista', async () => {
    api = simularApi(
      respostas(falha(404, { detail: 'Linha não encontrada' }), {
        '/api/core/linhas/L1/paragens': falha(404, { detail: 'Linha não encontrada' }),
      }),
    )
    renderNaRota('/linhas/L1?data=2026-12-04')

    const alerta = await screen.findByRole('alert')
    expect(alerta).toHaveTextContent('Esta linha não existe ou não está ativa.')
    expect(within(alerta).getByRole('link', { name: 'Ver todas as linhas' })).toHaveAttribute(
      'href',
      '/linhas',
    )
    expect(screen.queryByRole('region', { name: 'Horário' })).not.toBeInTheDocument()
    expect(screen.getAllByRole('alert')).toHaveLength(1)
  })
})

describe('RF-04 e RF-08: horário de uma linha', () => {
  it('por omissão pede o horário de hoje em Lisboa', async () => {
    // 23:30 UTC de 1 de julho já é dia 2 em Lisboa (UTC+1)
    fixarAgora('2026-07-01T23:30:00Z')
    api = simularApi(respostas(ok({ ...HORARIO_L1, data: '2026-07-02' })))
    renderNaRota('/linhas/L1')

    await viagem('L1-U-0700')
    expect(api.urls()).toContain('/api/core/linhas/L1/horario?data=2026-07-02')
    expect(screen.getByLabelText('Data')).toHaveValue('2026-07-02')
  })

  it('mostra o tipo de dia e as viagens, com a partida e ligação ao detalhe', async () => {
    api = simularApi(respostas())
    renderNaRota('/linhas/L1?data=2026-12-04')

    const primeira = await viagem('L1-U-0700')
    expect(screen.getByText('04/12/2026: Dia útil')).toBeVisible()
    expect(primeira).toHaveTextContent('Partida 07:00')
    expect(within(primeira).getByText('Normal')).toBeVisible()
    expect(within(primeira).getByRole('link', { name: 'Ver viagem L1-U-0700' })).toHaveAttribute(
      'href',
      '/viagens/L1-U-0700?data=2026-12-04',
    )
    // As passagens de cada viagem, com ligação a cada paragem
    expect(within(primeira).getByText('Passagens nas paragens')).toBeVisible()
    expect(within(primeira).getByRole('link', { name: 'Universidade' })).toHaveAttribute(
      'href',
      '/paragens/P03',
    )
  })

  it('os estados estão escritos: atrasada com os minutos, cancelada, desviada e paragem não servida', async () => {
    api = simularApi(respostas())
    renderNaRota('/linhas/L1?data=2026-12-04')

    expect(
      within(await viagem('L1-U-1230')).getByText('Atrasada, 10 min de atraso'),
    ).toBeVisible()
    const cancelada = await viagem('L1-U-1800')
    expect(within(cancelada).getByText('Cancelada')).toBeVisible()
    expect(cancelada).toHaveClass('viagem-cancelada')
    const desviada = await viagem('L1-U-2000')
    expect(within(desviada).getByText('Desviada')).toBeVisible()
    const naoServida = within(desviada).getByText('Paragem não servida').closest('li')
    expect(naoServida).toHaveTextContent('Centro')
    expect(naoServida).toHaveClass('passagem-nao-servida')
  })

  it('A-17: a viagem das 24:30 aparece como 00:30 (+1), com texto para leitores de ecrã', async () => {
    api = simularApi(respostas())
    renderNaRota('/linhas/L1?data=2026-12-04')

    const tardia = await viagem('L1-U-2430')
    const partida = tardia.querySelector('.viagem-resumo .hora')
    expect(partida).toHaveTextContent('00:30 (+1) do dia seguinte')
    expect(within(partida).getByText('(+1)', { exact: false })).toHaveAttribute(
      'aria-hidden',
      'true',
    )
    expect(within(tardia).getByRole('link', { name: 'Ver viagem L1-U-2430' })).toHaveAttribute(
      'href',
      '/viagens/L1-U-2430?data=2026-12-04',
    )
    expect(tardia).not.toHaveTextContent('24:30')
  })

  it('mudar a data pede o horário dessa data', async () => {
    api = simularApi(respostas())
    renderNaRota('/linhas/L1?data=2026-12-04')
    await viagem('L1-U-0700')

    fireEvent.change(screen.getByLabelText('Data'), { target: { value: '2026-12-05' } })

    await screen.findByRole('status')
    await viagem('L1-U-0700')
    expect(api.urls()).toContain('/api/core/linhas/L1/horario?data=2026-12-05')
    expect(screen.getByLabelText('Data')).toHaveValue('2026-12-05')
  })

  it('apagar a data no campo não faz pedidos', async () => {
    api = simularApi(respostas())
    renderNaRota('/linhas/L1?data=2026-12-04')
    await viagem('L1-U-0700')
    const pedidos = api.urls().length

    fireEvent.change(screen.getByLabelText('Data'), { target: { value: '' } })

    expect(api.urls()).toHaveLength(pedidos)
  })

  it('data sem viagens mostra uma mensagem', async () => {
    api = simularApi(respostas(ok({ ...HORARIO_L1, viagens: [] })))
    renderNaRota('/linhas/L1?data=2026-12-04')

    expect(await screen.findByText('Não há viagens desta linha nesta data.')).toBeVisible()
  })

  it('422: data inválida no endereço mostra a mensagem do Core, sem "Tentar de novo"', async () => {
    api = simularApi(
      respostas(falha(422, { detail: 'Data inválida: usar o formato AAAA-MM-DD' })),
    )
    renderNaRota('/linhas/L1?data=2026-13-45')

    const alerta = await screen.findByRole('alert')
    expect(alerta).toHaveTextContent('Data inválida: usar o formato AAAA-MM-DD.')
    expect(within(alerta).queryByRole('button')).not.toBeInTheDocument()
    expect(screen.getByLabelText('Data')).toHaveValue('')
  })

  it('erro do servidor só no horário: as paragens continuam e "Tentar de novo" volta a pedir', async () => {
    api = simularApi(respostas(emSequencia(falha(502), ok(HORARIO_L1))))
    const { utilizador } = renderNaRota('/linhas/L1?data=2026-12-04')

    const alerta = await screen.findByRole('alert')
    expect(alerta).toHaveTextContent(GENERICA)
    expect(screen.getByRole('link', { name: 'Centro' })).toBeVisible()

    await utilizador.click(screen.getByRole('button', { name: 'Tentar de novo' }))

    await viagem('L1-U-0700')
  })

  it('IDs de viagem com caracteres especiais ficam codificados na ligação', async () => {
    const especial = { ...HORARIO_L1.viagens[0], id: '../V1?x=1' }
    api = simularApi(respostas(ok({ ...HORARIO_L1, viagens: [especial] })))
    renderNaRota('/linhas/L1?data=2026-12-04')

    expect(await screen.findByRole('link', { name: 'Ver viagem ../V1?x=1' })).toHaveAttribute(
      'href',
      '/viagens/..%2FV1%3Fx%3D1?data=2026-12-04',
    )
  })

  it('o ID da linha no endereço vai codificado no pedido', async () => {
    api = simularApi({
      '/api/core/linhas': ok(LINHAS),
      '/api/core/linhas/L1%3Fa%3Db/paragens': falha(404, { detail: 'Linha não encontrada' }),
      '/api/core/linhas/L1%3Fa%3Db/horario': falha(404, { detail: 'Linha não encontrada' }),
    })
    renderNaRota('/linhas/L1%3Fa%3Db?data=2026-12-04')

    await screen.findByRole('alert')
    expect(screen.getByRole('heading', { level: 1, name: 'Linha L1?a=b' })).toBeVisible()
    expect(api.urls()).toContain('/api/core/linhas/L1%3Fa%3Db/paragens')
  })
})
