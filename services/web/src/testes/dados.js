// Respostas do Core usadas nos testes das páginas, com a forma que o Core devolve.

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
