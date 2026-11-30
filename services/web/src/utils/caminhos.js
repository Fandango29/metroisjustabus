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
  paragem: (paragemId) => `/paragens/${segmento(paragemId)}`,
  viagem: (viagemId, data) => comQuery(`/viagens/${segmento(viagemId)}`, { data }),
  perturbacoes: ({ linha, paragem } = {}) => comQuery('/perturbacoes', { linha, paragem }),
}
