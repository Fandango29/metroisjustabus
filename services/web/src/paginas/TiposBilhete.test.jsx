import { describe, expect, it } from 'vitest'
import { screen, within } from '@testing-library/react'
import { falha, ok, simularApi } from '../testes/api.js'
import { TIPOS_BILHETE } from '../testes/dados.js'
import { renderNaRota } from '../testes/render.jsx'
import { passageiro, soStaff } from '../testes/sessao.js'

const TIPOS = '/api/bilhetes/tipos-bilhete'
// O Intl separa o valor do "€" com um espaço não separável (o \s do JavaScript inclui-o)
const normalizar = (texto) => texto.replace(/\s/g, ' ')
const cartao = (nome) => screen.getByRole('article', { name: nome })

describe('RF-20: tipos de bilhete', () => {
  it('sem conta, mostra cada tipo com o preço em euros, as viagens, a validade e as condições', async () => {
    const api = simularApi({ [TIPOS]: ok(TIPOS_BILHETE) })
    renderNaRota('/bilhetes')

    expect(screen.getByRole('heading', { level: 1, name: 'Bilhetes' })).toBeVisible()
    await screen.findByRole('article', { name: 'Bilhete simples' })

    const precos = Object.fromEntries(
      TIPOS_BILHETE.map(({ nome }) => [
        nome,
        normalizar(within(cartao(nome)).getByText(/€/).textContent),
      ]),
    )
    expect(precos).toEqual({
      'Bilhete simples': '1,50 €',
      'Passe diário': '4,50 €',
      'Cartão de 10 viagens': '12,00 €',
      'Passe mensal': '40,00 €',
    })

    const simples = within(cartao('Bilhete simples'))
    expect(simples.getByText('1 viagem')).toBeVisible()
    expect(simples.getByText('1 hora, a contar da compra')).toBeVisible()
    expect(
      simples.getByText('Válido para uma viagem numa linha, até 60 minutos após a compra.'),
    ).toBeVisible()
    const mensal = within(cartao('Passe mensal'))
    expect(mensal.getByText('Viagens ilimitadas')).toBeVisible()
    expect(mensal.getByText('Até ao fim do mês civil, a contar da 1.ª validação')).toBeVisible()
    expect(within(cartao('Passe diário')).getByText('1 dia, a contar da 1.ª validação')).toBeVisible()

    // Público: sem sessão, sem Authorization
    expect(api.pedidos[0].cabecalhos).not.toHaveProperty('Authorization')
  })

  it('cada tipo tem um "Comprar" que leva à compra desse tipo', async () => {
    simularApi({ [TIPOS]: ok(TIPOS_BILHETE) })
    renderNaRota('/bilhetes')

    const comprar = await screen.findByRole('link', { name: 'Comprar Passe diário' })
    expect(comprar).toHaveAttribute('href', '/bilhetes/comprar?tipo=DIARIO')
  })

  it('o passageiro também vê o "Comprar"', async () => {
    simularApi({ [TIPOS]: ok(TIPOS_BILHETE) })
    renderNaRota('/bilhetes', { sessao: passageiro() })

    expect(await screen.findByRole('link', { name: 'Comprar Bilhete simples' })).toBeVisible()
  })

  it('uma conta sem o papel passageiro não vê o "Comprar" e sabe porquê', async () => {
    simularApi({ [TIPOS]: ok(TIPOS_BILHETE) })
    renderNaRota('/bilhetes', { sessao: soStaff() })

    await screen.findByRole('article', { name: 'Bilhete simples' })
    expect(screen.queryByRole('link', { name: /^Comprar/ })).not.toBeInTheDocument()
    expect(screen.getByText('Só as contas de passageiro podem comprar bilhetes.')).toBeVisible()
  })

  it('o nome e as condições entram como texto, nunca como HTML', async () => {
    simularApi({
      [TIPOS]: ok([{ ...TIPOS_BILHETE[0], nome: '<b>X</b>', condicoes: '<img src=x onerror=alert(1)>' }]),
    })
    const { container } = renderNaRota('/bilhetes')

    expect(await screen.findByText('<img src=x onerror=alert(1)>')).toBeVisible()
    expect(screen.getByRole('heading', { level: 2, name: '<b>X</b>' })).toBeVisible()
    expect(container.querySelector('main img, main b')).toBeNull()
  })

  it('sem tipos à venda, diz que não há', async () => {
    simularApi({ [TIPOS]: ok([]) })
    renderNaRota('/bilhetes')

    expect(await screen.findByText('De momento não há bilhetes à venda.')).toBeVisible()
  })

  it('com o Bilhetes em baixo, mostra o erro sem detalhes e deixa tentar de novo', async () => {
    simularApi({ [TIPOS]: falha(502) })
    renderNaRota('/bilhetes')

    const alerta = await screen.findByRole('alert')
    expect(alerta).toHaveTextContent('Não foi possível obter a informação')
    expect(alerta).not.toHaveTextContent('502')
    expect(within(alerta).getByRole('button', { name: 'Tentar de novo' })).toBeVisible()
  })
})
