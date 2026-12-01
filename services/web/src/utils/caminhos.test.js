import { describe, expect, it } from 'vitest'
import { caminhos } from './caminhos.js'

describe('caminhos das páginas', () => {
  it('páginas com IDs simples', () => {
    expect(caminhos.inicio()).toBe('/')
    expect(caminhos.linhas()).toBe('/linhas')
    expect(caminhos.linha('L1')).toBe('/linhas/L1')
    expect(caminhos.linha('L1', '2026-12-02')).toBe('/linhas/L1?data=2026-12-02')
    expect(caminhos.paragem('P02')).toBe('/paragens/P02')
    expect(caminhos.viagem('L1-U-2430', '2026-12-04')).toBe('/viagens/L1-U-2430?data=2026-12-04')
    expect(caminhos.perturbacoes()).toBe('/perturbacoes')
    expect(caminhos.perturbacoes({ linha: 'L1' })).toBe('/perturbacoes?linha=L1')
    expect(caminhos.perturbacoes({ paragem: 'P02' })).toBe('/perturbacoes?paragem=P02')
  })

  it('#61: bilhetes', () => {
    expect(caminhos.tiposBilhete()).toBe('/bilhetes')
    expect(caminhos.comprar()).toBe('/bilhetes/comprar')
    expect(caminhos.comprar('SIMPLES')).toBe('/bilhetes/comprar?tipo=SIMPLES')
    expect(caminhos.meusBilhetes()).toBe('/meus-bilhetes')
    expect(caminhos.bilhete(7)).toBe('/meus-bilhetes/7')
    expect(caminhos.bilhete('../x')).toBe('/meus-bilhetes/..%2Fx')
    expect(caminhos.comprar('A&b=c')).toBe('/bilhetes/comprar?tipo=A%26b%3Dc')
  })

  it('IDs com caracteres especiais ficam codificados num só segmento', () => {
    expect(caminhos.linha('../x')).toBe('/linhas/..%2Fx')
    expect(caminhos.paragem('L1?a=b')).toBe('/paragens/L1%3Fa%3Db')
    expect(caminhos.viagem('..', '2026-12-02')).toBe('/viagens/%2E%2E?data=2026-12-02')
    expect(caminhos.perturbacoes({ linha: 'L1&x=1' })).toBe('/perturbacoes?linha=L1%26x%3D1')
  })
})
