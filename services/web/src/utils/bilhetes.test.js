import { describe, expect, it } from 'vitest'
import { precoEmEuros, textoValidade, textoViagens, validadeDoBilhete } from './bilhetes.js'

// O Intl separa o valor do "€" (e os milhares) com espaços não separáveis (o \s do
// JavaScript inclui-os)
const normalizar = (texto) => texto.replace(/\s/g, ' ')

describe('RF-20: preços em euros a partir dos cêntimos', () => {
  it.each([
    [150, '1,50 €'],
    [450, '4,50 €'],
    [1200, '12,00 €'],
    [4000, '40,00 €'],
    [5, '0,05 €'],
    [1_000_000, '10 000,00 €'],
  ])('%i cêntimos → %s', (centimos, esperado) => {
    expect(normalizar(precoEmEuros(centimos))).toBe(esperado)
  })

  it('sem passar por um float: 0,10 + 0,20 continua a ser 0,30', () => {
    expect(normalizar(precoEmEuros(10 + 20))).toBe('0,30 €')
  })

  it('um valor que não é um inteiro de cêntimos fica vazio', () => {
    expect(precoEmEuros(1.5)).toBe('')
    expect(precoEmEuros('150')).toBe('')
    expect(precoEmEuros(null)).toBe('')
  })

  it('um valor negativo leva o sinal', () => {
    expect(normalizar(precoEmEuros(-150))).toBe('-1,50 €')
  })
})

describe('RF-20: viagens', () => {
  it.each([
    [1, '1 viagem'],
    [10, '10 viagens'],
    [0, '0 viagens'],
    [null, 'Viagens ilimitadas'],
    [undefined, 'Viagens ilimitadas'],
  ])('%s → %s', (viagens, esperado) => {
    expect(textoViagens(viagens)).toBe(esperado)
  })
})

describe('RF-20, A-01: validade dos tipos', () => {
  it.each([
    [{ validade_tipo: 'minutos', validade_minutos: 60, viagens: 1 }, '1 hora, a contar da compra'],
    [{ validade_tipo: 'minutos', validade_minutos: 90, viagens: 1 }, '90 minutos, a contar da compra'],
    [{ validade_tipo: 'minutos', validade_minutos: 1, viagens: 1 }, '1 minuto, a contar da compra'],
    [
      { validade_tipo: 'minutos', validade_minutos: 1440, viagens: null },
      '1 dia, a contar da 1.ª validação',
    ],
    [
      { validade_tipo: 'minutos', validade_minutos: 43200, viagens: 10 },
      '30 dias, a contar da compra',
    ],
    [{ validade_tipo: 'minutos', validade_minutos: 120, viagens: 2 }, '2 horas, a contar da compra'],
    [
      { validade_tipo: 'mes_civil', validade_minutos: null, viagens: null },
      'Até ao fim do mês civil, a contar da 1.ª validação',
    ],
  ])('%o → %s', (tipo, esperado) => {
    expect(textoValidade(tipo)).toBe(esperado)
  })

  it('uma validade desconhecida remete para as condições', () => {
    expect(textoValidade({ validade_tipo: 'outra', viagens: 1 })).toBe(
      'Validade indicada nas condições',
    )
  })
})

describe('RF-24, A-17: validade de um bilhete em hora de Lisboa', () => {
  it('lê a hora do texto, sem converter para o fuso do browser (inverno e verão)', () => {
    expect(
      validadeDoBilhete({
        inicio_validade: '2026-12-04T23:30:00+00:00',
        fim_validade: '2026-12-05T00:30:00+00:00',
      }),
    ).toBe('De 04/12/2026, 23:30 até 05/12/2026, 00:30')
    expect(
      validadeDoBilhete({
        inicio_validade: '2026-07-01T08:05:00+01:00',
        fim_validade: '2026-07-31T08:05:00+01:00',
      }),
    ).toBe('De 01/07/2026, 08:05 até 31/07/2026, 08:05')
  })

  it('um passe ainda não validado começa na 1.ª validação', () => {
    expect(validadeDoBilhete({ inicio_validade: null, fim_validade: null })).toBe(
      'A partir da 1.ª validação',
    )
  })
})
