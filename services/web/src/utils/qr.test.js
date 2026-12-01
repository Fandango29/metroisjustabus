import { describe, expect, it } from 'vitest'
import qrcode from 'qrcode-generator'
import { MARGEM_QR, modulosDoQR } from './qr.js'

const CODIGO = 'Qm9sZXRvLWRlLXRlc3RlMQ'

// Os módulos escuros que o caminho desenha, como "linha,coluna"
function escurosDoCaminho(caminho) {
  return new Set(
    [...caminho.matchAll(/M(\d+) (\d+)h1v1h-1z/g)].map(
      ([, x, y]) => `${Number(y) - MARGEM_QR},${Number(x) - MARGEM_QR}`,
    ),
  )
}

describe('RF-26: QR do código do bilhete', () => {
  it('desenha exatamente os módulos escuros do QR do código, com a margem', () => {
    const { caminho, tamanho } = modulosDoQR(CODIGO)

    const qr = qrcode(0, 'M')
    qr.addData(CODIGO)
    qr.make()
    const esperados = new Set()
    for (let l = 0; l < qr.getModuleCount(); l += 1) {
      for (let c = 0; c < qr.getModuleCount(); c += 1) if (qr.isDark(l, c)) esperados.add(`${l},${c}`)
    }

    expect(tamanho).toBe(qr.getModuleCount())
    // 22 caracteres cabem na versão 2 (25×25) com a correção M
    expect(tamanho).toBe(25)
    expect(escurosDoCaminho(caminho)).toEqual(esperados)
    // Os padrões de posição: o canto superior esquerdo é escuro, logo a seguir à margem
    expect(escurosDoCaminho(caminho).has('0,0')).toBe(true)
  })

  it('é sempre o mesmo para o mesmo código, e outro para outro código', () => {
    expect(modulosDoQR(CODIGO).caminho).toBe(modulosDoQR(CODIGO).caminho)
    expect(modulosDoQR('outro-codigo-de-teste_1').caminho).not.toBe(modulosDoQR(CODIGO).caminho)
  })
})
