// RF-26, A-11: os módulos do QR do código de um bilhete (qrcode-generator, versão fixa, sem
// dependências nem rede). O componentes/CodigoQR.jsx desenha-os em SVG.
import qrcode from 'qrcode-generator'

// Margem (zona de silêncio) em módulos, à volta do símbolo, para os leitores o encontrarem
export const MARGEM_QR = 4

/**
 * Caminho SVG com um quadrado de 1×1 por módulo escuro do QR do texto, já com a margem, e o
 * número de módulos de cada lado do símbolo.
 */
export function modulosDoQR(texto) {
  // Tamanho automático (0) e correção de erros M (15%), o habitual para códigos num ecrã
  const qr = qrcode(0, 'M')
  qr.addData(texto)
  qr.make()
  const tamanho = qr.getModuleCount()
  const partes = []
  for (let linha = 0; linha < tamanho; linha += 1) {
    for (let coluna = 0; coluna < tamanho; coluna += 1) {
      if (qr.isDark(linha, coluna)) {
        partes.push(`M${coluna + MARGEM_QR} ${linha + MARGEM_QR}h1v1h-1z`)
      }
    }
  }
  return { caminho: partes.join(''), tamanho }
}
