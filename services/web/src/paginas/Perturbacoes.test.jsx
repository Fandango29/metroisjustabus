import { describe, expect, it } from 'vitest'
import { screen, within } from '@testing-library/react'
import { emSequencia, falha, ok, semRede, simularApi } from '../testes/api.js'
import { renderNaRota } from '../testes/render.jsx'
import { LINHAS, PARAGEM_P02, PARAGENS_L1, PERTURBACOES } from '../testes/dados.js'

const GENERICA = 'Não foi possível obter a informação. Tente de novo dentro de instantes.'
let api

function respostas(perturbacoes = ok(PERTURBACOES), outras = {}) {
  return {
    '/api/core/linhas': ok(LINHAS),
    '/api/core/linhas/L1/paragens': ok(PARAGENS_L1),
    '/api/core/paragens/P02': ok(PARAGEM_P02),
    '/api/core/perturbacoes': perturbacoes,
    ...outras,
  }
}

/** O cartão de uma perturbação, encontrado pela descrição. */
async function cartao(descricao) {
  return (await screen.findByText(descricao)).closest('article')
}

/** O valor de um campo da lista de detalhes do cartão (dt → dd). */
function campo(artigo, nome) {
  const termo = within(artigo).getByText(nome, { selector: 'dt' })
  return termo.nextElementSibling
}

const pedidosDePerturbacoes = () =>
  api.urls().filter((url) => url.startsWith('/api/core/perturbacoes'))

describe('RF-12: perturbações ativas e planeadas', () => {
  it('mostra cada perturbação com tipo, estado, descrição, âmbito e datas', async () => {
    api = simularApi(respostas())
    renderNaRota('/perturbacoes')

    const atraso = await cartao('Obras na Avenida')
    expect(within(atraso).getByRole('heading', { level: 2, name: 'Atraso' })).toBeVisible()
    expect(within(atraso).getByText('Ativa')).toBeVisible()
    expect(within(campo(atraso, 'Afeta')).getByRole('link')).toHaveTextContent(
      'Linha L1: Hospital - Universidade',
    )
    expect(within(campo(atraso, 'Afeta')).getByRole('link')).toHaveAttribute('href', '/linhas/L1')
    expect(campo(atraso, 'Início')).toHaveTextContent('04/12/2026, 07:00')
    expect(campo(atraso, 'Fim previsto')).toHaveTextContent('04/12/2026, 20:00')
    expect(campo(atraso, 'Atraso')).toHaveTextContent('10 min')
    expect(pedidosDePerturbacoes()).toEqual(['/api/core/perturbacoes'])
  })

  it('os estados e âmbitos estão escritos: planeada, toda a rede, sem fim previsto, não servidas', async () => {
    api = simularApi(respostas())
    renderNaRota('/perturbacoes')

    const desvio = await cartao('Feira no Centro')
    expect(within(desvio).getByRole('heading', { name: 'Desvio' })).toBeVisible()
    expect(within(desvio).getByText('Planeada')).toBeVisible()
    expect(campo(desvio, 'Fim previsto')).toHaveTextContent('Sem fim previsto')
    expect(within(campo(desvio, 'Paragens não servidas')).getByRole('link')).toHaveAttribute(
      'href',
      '/paragens/P02',
    )
    expect(within(desvio).queryByText('Atraso', { selector: 'dt' })).not.toBeInTheDocument()

    const greve = await cartao('Greve geral')
    expect(within(greve).getByRole('heading', { name: 'Cancelamento' })).toBeVisible()
    expect(campo(greve, 'Afeta')).toHaveTextContent('Toda a rede')
    // Verão (+01:00): a hora mostrada é a de Lisboa, sem conversão
    expect(campo(greve, 'Início')).toHaveTextContent('01/07/2027, 00:00')

    const outra = await cartao('Autocarro de substituição')
    expect(within(outra).getByRole('heading', { name: 'Outra perturbação' })).toBeVisible()
    expect(campo(outra, 'Afeta')).toHaveTextContent('Viagem L1-U-0700')
  })

  it('o estado não depende só da cor: as etiquetas têm texto e o símbolo é escondido', async () => {
    api = simularApi(respostas())
    renderNaRota('/perturbacoes')

    const etiqueta = within(await cartao('Obras na Avenida')).getByText('Ativa')
    expect(etiqueta).toHaveClass('etiqueta-ativa')
    expect(etiqueta.querySelector('[aria-hidden="true"]')).toHaveTextContent('●')
  })

  it('sem perturbações mostra uma mensagem', async () => {
    api = simularApi(respostas(ok([])))
    renderNaRota('/perturbacoes')

    expect(await screen.findByText('Não há perturbações ativas nem planeadas.')).toBeVisible()
  })

  it('erro do servidor: mensagem genérica, sem detalhes, e "Tentar de novo"', async () => {
    api = simularApi(
      respostas(emSequencia(falha(500, { detail: 'KeyError: elemento_id' }), ok(PERTURBACOES))),
    )
    const { utilizador } = renderNaRota('/perturbacoes')

    expect(await screen.findByRole('alert')).toHaveTextContent(GENERICA)
    expect(document.body).not.toHaveTextContent('KeyError')

    await utilizador.click(screen.getByRole('button', { name: 'Tentar de novo' }))

    expect(await screen.findByText('Obras na Avenida')).toBeVisible()
  })

  it('a lista de linhas em baixo não impede a consulta', async () => {
    api = simularApi(respostas(ok(PERTURBACOES), { '/api/core/linhas': semRede() }))
    renderNaRota('/perturbacoes')

    const atraso = await cartao('Obras na Avenida')
    expect(campo(atraso, 'Afeta')).toHaveTextContent('Linha L1')
  })
})

describe('RF-12: filtros por linha e paragem', () => {
  it('escolher a linha filtra e carrega as paragens dessa linha', async () => {
    api = simularApi(respostas())
    const { utilizador } = renderNaRota('/perturbacoes')
    await cartao('Obras na Avenida')
    expect(screen.getByLabelText('Paragem')).toBeDisabled()

    await utilizador.selectOptions(screen.getByLabelText('Linha'), 'L1')

    await screen.findByRole('option', { name: 'Centro' })
    expect(pedidosDePerturbacoes()).toContain('/api/core/perturbacoes?linha=L1')
    expect(screen.getByLabelText('Paragem')).toBeEnabled()
  })

  it('escolher a paragem junta os dois filtros, e mudar de linha tira a paragem', async () => {
    api = simularApi(respostas(ok(PERTURBACOES), { '/api/core/linhas/L2/paragens': ok([]) }))
    const { utilizador } = renderNaRota('/perturbacoes?linha=L1')
    await screen.findByRole('option', { name: 'Centro' })

    await utilizador.selectOptions(screen.getByLabelText('Paragem'), 'P02')
    await cartao('Obras na Avenida')
    expect(pedidosDePerturbacoes()).toContain('/api/core/perturbacoes?linha=L1&paragem=P02')

    await utilizador.selectOptions(screen.getByLabelText('Linha'), 'L2')
    expect(screen.getByLabelText('Paragem')).toHaveValue('')
    expect(pedidosDePerturbacoes().at(-1)).toBe('/api/core/perturbacoes?linha=L2')
  })

  it('"Limpar filtros" volta à lista completa', async () => {
    api = simularApi(respostas())
    const { utilizador } = renderNaRota('/perturbacoes?linha=L1&paragem=P02')
    await cartao('Obras na Avenida')

    await utilizador.click(screen.getByRole('button', { name: 'Limpar filtros' }))

    await cartao('Obras na Avenida')
    expect(pedidosDePerturbacoes().at(-1)).toBe('/api/core/perturbacoes')
    expect(screen.getByLabelText('Linha')).toHaveValue('')
    expect(screen.queryByRole('button', { name: 'Limpar filtros' })).not.toBeInTheDocument()
  })

  it('a paragem vinda da página da paragem aparece com o nome', async () => {
    api = simularApi(respostas())
    renderNaRota('/perturbacoes?paragem=P02')

    expect(await screen.findByRole('option', { name: 'Centro' })).toBeVisible()
    expect(screen.getByLabelText('Paragem')).toHaveValue('P02')
    expect(screen.getByLabelText('Paragem')).toBeEnabled()
    expect(pedidosDePerturbacoes()).toEqual(['/api/core/perturbacoes?paragem=P02'])
  })

  it('sem resultados com filtros mostra uma mensagem própria', async () => {
    api = simularApi(respostas(ok([])))
    renderNaRota('/perturbacoes?linha=L1')

    expect(
      await screen.findByText('Não há perturbações ativas nem planeadas com estes filtros.'),
    ).toBeVisible()
  })

  it('422: filtro fora do formato mostra a mensagem do Core', async () => {
    api = simularApi(
      respostas(
        falha(422, { detail: 'Linha inválida: usar o ID de uma linha (até 20 caracteres)' }),
        { '/api/core/linhas/XXXXXXXXXXXXXXXXXXXXXXXXX/paragens': falha(404, {}) },
      ),
    )
    renderNaRota('/perturbacoes?linha=XXXXXXXXXXXXXXXXXXXXXXXXX')

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Linha inválida: usar o ID de uma linha (até 20 caracteres).',
    )
    // A linha do endereço continua escolhida, mesmo não estando na lista
    expect(screen.getByLabelText('Linha')).toHaveValue('XXXXXXXXXXXXXXXXXXXXXXXXX')
  })

  it('os filtros vão codificados na query do pedido', async () => {
    api = simularApi(
      respostas(ok([]), {
        '/api/core/linhas/L1%26paragem%3DP9/paragens': falha(404, {}),
      }),
    )
    renderNaRota('/perturbacoes?linha=L1%26paragem%3DP9')

    await screen.findByText('Não há perturbações ativas nem planeadas com estes filtros.')
    expect(pedidosDePerturbacoes()).toEqual(['/api/core/perturbacoes?linha=L1%26paragem%3DP9'])
  })
})

describe('RF-12: a descrição é texto do staff, nunca HTML', () => {
  it('<script> e <img onerror> aparecem como texto literal e não criam elementos', async () => {
    const maliciosa =
      '<script>window.atacado = true</script><img src=x onerror="window.atacado = true">'
    api = simularApi(respostas(ok([{ ...PERTURBACOES[0], descricao: maliciosa }])))
    const { container } = renderNaRota('/perturbacoes')

    const descricao = await screen.findByText(maliciosa)
    expect(descricao).toHaveClass('descricao')
    expect(descricao.textContent).toBe(maliciosa)
    expect(descricao.children).toHaveLength(0)
    expect(container.querySelector('script')).toBeNull()
    expect(container.querySelector('img')).toBeNull()
    expect(window.atacado).toBeUndefined()
  })
})
