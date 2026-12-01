// RF-26, A-11: o código do bilhete como QR, gerado no browser. O React desenha o <svg> a
// partir dos módulos (utils/qr.js): sem innerHTML, sem data URLs e sem imagens externas. O
// código nunca sai da página.
import { useMemo } from 'react'
import { MARGEM_QR, modulosDoQR } from '../utils/qr.js'

export default function CodigoQR({ codigo }) {
  const { caminho, tamanho } = useMemo(() => modulosDoQR(codigo), [codigo])
  const lado = tamanho + 2 * MARGEM_QR
  return (
    <svg
      className="qr"
      role="img"
      aria-label="Código QR do bilhete"
      viewBox={`0 0 ${lado} ${lado}`}
      shapeRendering="crispEdges"
    >
      <rect width={lado} height={lado} fill="#ffffff" />
      <path d={caminho} fill="#000000" />
    </svg>
  )
}
