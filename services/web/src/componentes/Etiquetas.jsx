// Etiquetas de estado (RF-06, RF-08, RF-12, RF-25). O estado lê-se sempre pelo texto; o símbolo e a
// cor são só reforço (o símbolo fica escondido dos leitores de ecrã).

const ESTADOS_VIAGEM = {
  normal: { simbolo: '✓', texto: 'Normal' },
  prevista: { simbolo: '✓', texto: 'Prevista' },
  atrasada: { simbolo: '⚠', texto: 'Atrasada' },
  cancelada: { simbolo: '✕', texto: 'Cancelada' },
  desviada: { simbolo: '↷', texto: 'Desviada' },
}

const ESTADOS_PERTURBACAO = {
  ativa: { simbolo: '●', texto: 'Ativa' },
  planeada: { simbolo: '◷', texto: 'Planeada' },
}

// RF-25: o estado vem sempre calculado pelo Bilhetes no momento da resposta
const ESTADOS_BILHETE = {
  emitido: { simbolo: '○', texto: 'Emitido (ainda não usado)' },
  ativo: { simbolo: '✓', texto: 'Ativo' },
  esgotado: { simbolo: '⊘', texto: 'Esgotado' },
  expirado: { simbolo: '✕', texto: 'Expirado' },
}

function Etiqueta({ classe, simbolo, children }) {
  return (
    <span className={`etiqueta etiqueta-${classe}`}>
      <span aria-hidden="true">{simbolo} </span>
      {children}
    </span>
  )
}

/** Estado de uma viagem ou de uma passagem, com o atraso quando o houver. */
export function EstadoViagem({ estado, atrasoMinutos }) {
  const conhecido = Object.hasOwn(ESTADOS_VIAGEM, estado)
  const { simbolo, texto } = conhecido
    ? ESTADOS_VIAGEM[estado]
    : { simbolo: '?', texto: 'Estado desconhecido' }
  return (
    <Etiqueta classe={conhecido ? estado : 'desconhecido'} simbolo={simbolo}>
      {texto}
      {atrasoMinutos > 0 && `, ${atrasoMinutos} min de atraso`}
    </Etiqueta>
  )
}

/** Paragem que uma viagem desviada não serve (RF-08). */
export function ParagemNaoServida() {
  return (
    <Etiqueta classe="nao-servida" simbolo="⊘">
      Paragem não servida
    </Etiqueta>
  )
}

/** Estado de um bilhete (RF-25): emitido, ativo, esgotado ou expirado. */
export function EstadoBilhete({ estado }) {
  const conhecido = Object.hasOwn(ESTADOS_BILHETE, estado)
  const { simbolo, texto } = conhecido
    ? ESTADOS_BILHETE[estado]
    : { simbolo: '?', texto: 'Estado desconhecido' }
  return (
    <Etiqueta classe={conhecido ? `bilhete-${estado}` : 'desconhecido'} simbolo={simbolo}>
      {texto}
    </Etiqueta>
  )
}

// RF-43: o nível de lotação estimado, sempre em texto (o símbolo é só reforço)
const NIVEIS_LOTACAO = {
  baixa: { simbolo: '○', texto: 'Baixa' },
  media: { simbolo: '◐', texto: 'Média' },
  alta: { simbolo: '●', texto: 'Alta' },
}

/** Nível de lotação de uma viagem (RF-43); um valor desconhecido não mostra nada. */
export function NivelDeLotacao({ nivel }) {
  if (!Object.hasOwn(NIVEIS_LOTACAO, nivel)) return null
  const { simbolo, texto } = NIVEIS_LOTACAO[nivel]
  return (
    <Etiqueta classe={`lotacao-${nivel}`} simbolo={simbolo}>
      {texto}
    </Etiqueta>
  )
}

/** Perturbação ativa ou planeada (RF-12). */
export function EstadoPerturbacao({ estado }) {
  const conhecido = Object.hasOwn(ESTADOS_PERTURBACAO, estado)
  const { simbolo, texto } = conhecido
    ? ESTADOS_PERTURBACAO[estado]
    : { simbolo: '?', texto: 'Estado desconhecido' }
  return (
    <Etiqueta classe={conhecido ? estado : 'desconhecido'} simbolo={simbolo}>
      {texto}
    </Etiqueta>
  )
}
