import { describe, expect, it } from 'vitest'
import {
  dataHoraDeInstante,
  dataLegivel,
  dataValida,
  hojeEmLisboa,
  horaDeInstante,
  horaDeServico,
} from './horas.js'

describe('A-17: data de hoje em Lisboa', () => {
  it.each([
    // Inverno: Lisboa = UTC
    ['2026-12-02T23:59:00Z', '2026-12-02'],
    ['2026-12-03T00:00:00Z', '2026-12-03'],
    // Verão: Lisboa = UTC+1, por isso 23:30 UTC já é o dia seguinte em Lisboa
    ['2026-07-01T23:30:00Z', '2026-07-02'],
    ['2026-07-01T22:59:00Z', '2026-07-01'],
    // Mudanças de hora (último domingo de março e de outubro)
    ['2026-03-29T00:30:00Z', '2026-03-29'],
    ['2026-10-24T23:30:00Z', '2026-10-25'],
  ])('às %s é %s', (instante, esperado) => {
    expect(hojeEmLisboa(new Date(instante))).toBe(esperado)
  })

  it('sem argumento usa o relógio', () => {
    expect(hojeEmLisboa()).toMatch(/^\d{4}-\d{2}-\d{2}$/)
  })
})

describe('A-17: horas do dia de serviço', () => {
  it.each([
    ['07:00', '07:00', 0],
    ['23:59', '23:59', 0],
    ['24:00', '00:00', 1],
    ['24:40', '00:40', 1],
    ['25:05', '01:05', 1],
    ['48:10', '00:10', 2],
  ])('%s mostra-se como %s com %i dia(s) depois', (hora, texto, diasDepois) => {
    expect(horaDeServico(hora)).toEqual({ texto, diasDepois })
  })

  it('um texto inesperado fica como está', () => {
    expect(horaDeServico('7h')).toEqual({ texto: '7h', diasDepois: 0 })
    expect(horaDeServico(undefined)).toEqual({ texto: '', diasDepois: 0 })
  })
})

describe('A-17: instantes das próximas passagens, sem converter de fuso', () => {
  it('lê a hora do texto, em inverno e em verão', () => {
    expect(horaDeInstante('2026-12-02T07:10:00+00:00', '2026-12-02')).toEqual({
      texto: '07:10',
      diasDepois: 0,
    })
    // Em verão o Core devolve +01:00: a hora é a de Lisboa, não a de UTC (06:10)
    expect(horaDeInstante('2026-07-01T07:10:00+01:00', '2026-07-01')).toEqual({
      texto: '07:10',
      diasDepois: 0,
    })
  })

  it('a passagem das 00:40 de sábado da viagem de sexta é (+1)', () => {
    expect(horaDeInstante('2026-12-05T00:40:00+00:00', '2026-12-04')).toEqual({
      texto: '00:40',
      diasDepois: 1,
    })
  })

  it('mudança de mês e de ano', () => {
    expect(horaDeInstante('2027-01-01T00:20:00+00:00', '2026-12-31').diasDepois).toBe(1)
  })

  it('sem data de serviço não marca o dia seguinte', () => {
    expect(horaDeInstante('2026-12-05T00:40:00+00:00')).toEqual({ texto: '00:40', diasDepois: 0 })
    expect(horaDeInstante('2026-12-05T00:40:00+00:00', 'ontem').diasDepois).toBe(0)
  })

  it('um texto inesperado fica como está', () => {
    expect(horaDeInstante('agora', '2026-12-05')).toEqual({ texto: 'agora', diasDepois: 0 })
    expect(horaDeInstante(null)).toEqual({ texto: '', diasDepois: 0 })
  })
})

describe('datas legíveis', () => {
  it('data e data com hora em formato português', () => {
    expect(dataLegivel('2026-12-04')).toBe('04/12/2026')
    expect(dataHoraDeInstante('2026-07-01T08:05:00+01:00')).toBe('01/07/2026, 08:05')
  })

  it('textos inesperados ficam como estão', () => {
    expect(dataLegivel('amanhã')).toBe('amanhã')
    expect(dataLegivel(undefined)).toBe('')
    expect(dataHoraDeInstante('depois')).toBe('depois')
    expect(dataHoraDeInstante(null)).toBe('')
  })

  it('dataValida só aceita AAAA-MM-DD', () => {
    expect(dataValida('2026-12-02')).toBe(true)
    expect(dataValida('02/12/2026')).toBe(false)
    expect(dataValida('')).toBe(false)
    expect(dataValida(null)).toBe(false)
  })
})
