// #70: as pastilhas de estado mudaram de cor, mas o estado continua a ler-se pelo texto e por um
// símbolo; a cor nunca é a única forma de o distinguir (WCAG 1.4.1).
import { describe, expect, it } from 'vitest'
import { render } from '@testing-library/react'
import { EstadoBilhete, EstadoPerturbacao, EstadoViagem, ParagemNaoServida } from './Etiquetas.jsx'

function pastilha(elemento) {
  const { container } = render(elemento)
  const etiqueta = container.querySelector('.etiqueta')
  const simbolo = etiqueta.querySelector('[aria-hidden="true"]')
  return { etiqueta, simbolo }
}

describe('#70, RF-25: pastilhas do estado do bilhete', () => {
  it.each([
    ['emitido', '○', 'Emitido (ainda não usado)'],
    ['ativo', '✓', 'Ativo'],
    ['esgotado', '⊘', 'Esgotado'],
    ['expirado', '✕', 'Expirado'],
  ])('%s: texto "%s" + símbolo, com a classe do estado', (estado, simboloEsperado, texto) => {
    const { etiqueta, simbolo } = pastilha(<EstadoBilhete estado={estado} />)

    expect(etiqueta).toHaveClass('etiqueta', `etiqueta-bilhete-${estado}`)
    expect(simbolo).toHaveTextContent(simboloEsperado)
    expect(etiqueta).toHaveTextContent(`${simboloEsperado} ${texto}`)
  })

  it('cada estado tem um símbolo e um texto diferentes (não só a cor)', () => {
    const vistos = ['emitido', 'ativo', 'esgotado', 'expirado'].map((estado) => {
      const { etiqueta, simbolo } = pastilha(<EstadoBilhete estado={estado} />)
      return { simbolo: simbolo.textContent, texto: etiqueta.textContent }
    })

    expect(new Set(vistos.map(({ simbolo }) => simbolo)).size).toBe(4)
    expect(new Set(vistos.map(({ texto }) => texto)).size).toBe(4)
  })

  it('um estado desconhecido diz que é desconhecido, com a pastilha neutra', () => {
    const { etiqueta } = pastilha(<EstadoBilhete estado="outro" />)

    expect(etiqueta).toHaveClass('etiqueta-desconhecido')
    expect(etiqueta).toHaveTextContent('Estado desconhecido')
  })
})

describe('#70: pastilhas das viagens e das perturbações mantêm texto e símbolo', () => {
  it.each([
    [<EstadoViagem key="n" estado="normal" />, '✓', 'Normal'],
    [<EstadoViagem key="a" estado="atrasada" atrasoMinutos={5} />, '⚠', 'Atrasada, 5 min de atraso'],
    [<EstadoViagem key="c" estado="cancelada" />, '✕', 'Cancelada'],
    [<EstadoViagem key="d" estado="desviada" />, '↷', 'Desviada'],
    [<ParagemNaoServida key="ns" />, '⊘', 'Paragem não servida'],
    [<EstadoPerturbacao key="pa" estado="ativa" />, '●', 'Ativa'],
    [<EstadoPerturbacao key="pp" estado="planeada" />, '◷', 'Planeada'],
  ])('%#: "%s %s"', (elemento, simboloEsperado, texto) => {
    const { etiqueta, simbolo } = pastilha(elemento)

    expect(simbolo).toHaveTextContent(simboloEsperado)
    expect(etiqueta).toHaveTextContent(texto)
  })
})
