// Caminhos das páginas da Web App. Os links constroem-se só aqui, com os IDs passados por
// segmento() (encodeURIComponent): um ID nunca muda de rota nem acrescenta uma query.
import { segmento } from '../api/cliente.js'

function comQuery(caminho, parametros) {
  const query = new URLSearchParams()
  for (const [nome, valor] of Object.entries(parametros)) {
    if (valor) query.set(nome, valor)
  }
  const texto = query.toString()
  return texto ? `${caminho}?${texto}` : caminho
}

export const caminhos = {
  inicio: () => '/',
  linhas: () => '/linhas',
  linha: (linhaId, data) => comQuery(`/linhas/${segmento(linhaId)}`, { data }),
  paragens: () => '/paragens',
  paragem: (paragemId) => `/paragens/${segmento(paragemId)}`,
  viagem: (viagemId, data) => comQuery(`/viagens/${segmento(viagemId)}`, { data }),
  perturbacoes: ({ linha, paragem } = {}) => comQuery('/perturbacoes', { linha, paragem }),
  // #61. O detalhe de um bilhete usa o ID numérico: o código (RF-26) nunca entra num caminho
  tiposBilhete: () => '/bilhetes',
  comprar: (tipoId) => comQuery('/bilhetes/comprar', { tipo: tipoId }),
  meusBilhetes: () => '/meus-bilhetes',
  bilhete: (bilheteId) => `/meus-bilhetes/${segmento(bilheteId)}`,
  // #94 (só passageiro)
  subscricoes: () => '/subscricoes',
  notificacoes: () => '/notificacoes',
  // #88 (só staff)
  atividadeValidacao: () => '/gestao/validacoes',
  // #94, sessão 2 (só staff)
  gestaoRede: () => '/gestao/rede',
  // #161 (só staff)
  gestaoPerturbacoes: () => '/gestao/perturbacoes',
  // #113 (só staff)
  historicoPerturbacoes: () => '/gestao/perturbacoes/historico',
}
