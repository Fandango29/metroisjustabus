// Respostas do Core e do Bilhetes usadas nos testes das páginas, com a forma que os serviços
// devolvem.

// RF-20: os quatro tipos iniciais (A-01), como em deploy/dev/init-db-bilhetes
export const TIPOS_BILHETE = [
  {
    id: 'SIMPLES',
    nome: 'Bilhete simples',
    preco_centimos: 150,
    validade_tipo: 'minutos',
    validade_minutos: 60,
    viagens: 1,
    condicoes: 'Válido para uma viagem numa linha, até 60 minutos após a compra.',
  },
  {
    id: 'DIARIO',
    nome: 'Passe diário',
    preco_centimos: 450,
    validade_tipo: 'minutos',
    validade_minutos: 1440,
    viagens: null,
    condicoes: 'Viagens ilimitadas durante 24 horas após a primeira validação.',
  },
  {
    id: 'DEZ_VIAGENS',
    nome: 'Cartão de 10 viagens',
    preco_centimos: 1200,
    validade_tipo: 'minutos',
    validade_minutos: 43200,
    viagens: 10,
    condicoes: 'Dez viagens a usar no prazo de 30 dias após a compra.',
  },
  {
    id: 'MENSAL',
    nome: 'Passe mensal',
    preco_centimos: 4000,
    validade_tipo: 'mes_civil',
    validade_minutos: null,
    viagens: null,
    condicoes: 'Viagens ilimitadas até ao fim do mês civil da primeira validação.',
  },
]

// RF-22, RF-26: o bilhete devolvido pela compra (o código é o de um bilhete de teste)
export const BILHETE_COMPRADO = {
  id: 7,
  codigo: 'Qm9sZXRvLWRlLXRlc3RlMQ',
  tipo_id: 'SIMPLES',
  estado: 'emitido',
  viagens_restantes: 1,
  inicio_validade: '2026-12-04T12:00:00+00:00',
  fim_validade: '2026-12-04T13:00:00+00:00',
  preco_pago_centimos: 150,
}

// RF-24, RF-25: os meus bilhetes, um de cada estado, do mais recente para o mais antigo
export const MEUS_BILHETES = [
  {
    id: 12,
    codigo: 'cGFzc2UtbWVuc2FsLWVtaXQ',
    tipo_id: 'MENSAL',
    tipo_nome: 'Passe mensal',
    estado: 'emitido',
    viagens_restantes: null,
    inicio_validade: null,
    fim_validade: null,
    preco_pago_centimos: 4000,
  },
  {
    id: 11,
    codigo: 'ZGV6LXZpYWdlbnMtYXRpdm8',
    tipo_id: 'DEZ_VIAGENS',
    tipo_nome: 'Cartão de 10 viagens',
    estado: 'ativo',
    viagens_restantes: 7,
    inicio_validade: '2026-07-01T08:05:00+01:00',
    fim_validade: '2026-07-31T08:05:00+01:00',
    preco_pago_centimos: 1200,
  },
  {
    id: 10,
    codigo: 'c2ltcGxlcy1lc2dvdGFkb18',
    tipo_id: 'SIMPLES',
    tipo_nome: 'Bilhete simples',
    estado: 'esgotado',
    viagens_restantes: 0,
    inicio_validade: '2026-12-01T23:30:00+00:00',
    fim_validade: '2026-12-02T00:30:00+00:00',
    preco_pago_centimos: 150,
  },
  {
    id: 9,
    codigo: 'cGFzc2UtZGlhcmlvLWV4cGly',
    tipo_id: 'DIARIO',
    tipo_nome: 'Passe diário',
    estado: 'expirado',
    viagens_restantes: null,
    inicio_validade: '2026-11-20T09:00:00+00:00',
    fim_validade: '2026-11-21T09:00:00+00:00',
    preco_pago_centimos: 450,
  },
]

export const LINHAS = [
  { id: 'L1', nome: 'Hospital - Universidade' },
  { id: 'L2', nome: 'Estação - Universidade' },
]

export const PARAGENS_L1 = [
  { id: 'P01', nome: 'Hospital', ordem: 1 },
  { id: 'P02', nome: 'Centro', ordem: 2 },
  { id: 'P03', nome: 'Universidade', ordem: 3 },
]

const passagens = (horas, naoServida) =>
  PARAGENS_L1.map(({ id, nome }, i) => ({
    paragem_id: id,
    nome,
    hora_prevista: horas[i],
    ...(id === naoServida ? { servida: false } : {}),
  }))

// Sexta-feira, 4/12/2026: um dia útil com uma viagem de cada estado e uma depois da meia-noite
export const HORARIO_L1 = {
  linha_id: 'L1',
  data: '2026-12-04',
  tipo_dia: { id: 'util', nome: 'Dia útil' },
  viagens: [
    {
      id: 'L1-U-0700',
      partida: '07:00',
      estado: 'normal',
      passagens: passagens(['07:00', '07:10', '07:25']),
    },
    {
      id: 'L1-U-1230',
      partida: '12:30',
      estado: 'atrasada',
      atraso_minutos: 10,
      passagens: passagens(['12:40', '12:50', '13:05']),
    },
    {
      id: 'L1-U-1800',
      partida: '18:00',
      estado: 'cancelada',
      passagens: passagens(['18:00', '18:10', '18:25']),
    },
    {
      id: 'L1-U-2000',
      partida: '20:00',
      estado: 'desviada',
      passagens: passagens(['20:00', '20:10', '20:25'], 'P02'),
    },
    {
      id: 'L1-U-2430',
      partida: '24:30',
      estado: 'normal',
      passagens: passagens(['24:30', '24:40', '24:55']),
    },
  ],
}

export const PARAGEM_P02 = { id: 'P02', nome: 'Centro', linhas: LINHAS }

export const PROXIMAS_P02 = [
  {
    viagem_id: 'L1-U-1230',
    linha_id: 'L1',
    hora_prevista: '2026-12-04T12:50:00+00:00',
    data_servico: '2026-12-04',
    estado: 'atrasada',
    atraso_minutos: 10,
  },
  {
    viagem_id: 'L2-U-1300',
    linha_id: 'L2',
    hora_prevista: '2026-12-04T13:12:00+00:00',
    data_servico: '2026-12-04',
    estado: 'prevista',
  },
  {
    viagem_id: 'L1-U-1800',
    linha_id: 'L1',
    hora_prevista: '2026-12-04T18:10:00+00:00',
    data_servico: '2026-12-04',
    estado: 'cancelada',
  },
  {
    viagem_id: 'L1-U-2000',
    linha_id: 'L1',
    hora_prevista: '2026-12-04T20:10:00+00:00',
    data_servico: '2026-12-04',
    estado: 'desviada',
    servida: false,
  },
  {
    viagem_id: 'L1-U-2430',
    linha_id: 'L1',
    hora_prevista: '2026-12-05T00:40:00+00:00',
    data_servico: '2026-12-04',
    estado: 'prevista',
  },
]

export const PERTURBACOES = [
  {
    id: 1,
    tipo: 'atraso',
    ambito: 'linha',
    elemento_id: 'L1',
    descricao: 'Obras na Avenida',
    estado: 'ativa',
    inicio: '2026-12-04T07:00:00+00:00',
    fim_previsto: '2026-12-04T20:00:00+00:00',
    atraso_minutos: 10,
    paragens_nao_servidas: [],
  },
  {
    id: 2,
    tipo: 'desvio',
    ambito: 'paragem',
    elemento_id: 'P02',
    descricao: 'Feira no Centro',
    estado: 'planeada',
    inicio: '2026-12-06T08:00:00+00:00',
    fim_previsto: null,
    atraso_minutos: null,
    paragens_nao_servidas: ['P02'],
  },
  {
    id: 3,
    tipo: 'cancelamento',
    ambito: 'periodo',
    elemento_id: null,
    descricao: 'Greve geral',
    estado: 'planeada',
    inicio: '2027-07-01T00:00:00+01:00',
    fim_previsto: '2027-07-01T23:59:00+01:00',
    atraso_minutos: null,
    paragens_nao_servidas: [],
  },
  {
    id: 4,
    tipo: 'outro',
    ambito: 'viagem',
    elemento_id: 'L1-U-0700',
    descricao: 'Autocarro de substituição',
    estado: 'ativa',
    inicio: '2026-12-04T06:00:00+00:00',
    fim_previsto: null,
    atraso_minutos: null,
    paragens_nao_servidas: [],
  },
]
