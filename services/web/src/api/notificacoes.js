// Pedidos às Notificações (#94). Os IDs entram no caminho só por segmento(). Com sessão, o
// Authorization vai sozinho (cliente.js); todas as rotas são do passageiro e validam o token.
import { apagar, enviarJson, pedirJson, segmento, substituirJson } from './cliente.js'

const BASE = '/api/notificacoes'

/** RF-53: as minhas subscrições, [{id, tipo, alvo_id, ativa, criada_em}] */
export function obterSubscricoes({ sinal } = {}) {
  return pedirJson(`${BASE}/subscricoes`, { sinal })
}

/** RF-52: subscreve uma linha, paragem ou viagem. 201 se nova, 200 se já existia. */
export function subscrever(tipo, alvoId, { sinal } = {}) {
  return enviarJson(`${BASE}/subscricoes`, { tipo, alvo_id: alvoId }, { sinal })
}

/** RF-53: remove uma subscrição minha (204) */
export function removerSubscricao(subscricaoId, { sinal } = {}) {
  return apagar(`${BASE}/subscricoes/${segmento(subscricaoId)}`, { sinal })
}

/** RF-54: {canais, tipos_evento}; sem registo, os valores por omissão da API */
export function obterPreferencias({ sinal } = {}) {
  return pedirJson(`${BASE}/preferencias`, { sinal })
}

/** RF-54: substitui as preferências */
export function guardarPreferencias(canais, tiposEvento, { sinal } = {}) {
  return substituirJson(
    `${BASE}/preferencias`,
    { canais, tipos_evento: tiposEvento },
    { sinal },
  )
}

/** RF-61: a caixa de entrada, {notificacoes, pagina, limite, tem_seguinte} */
export function obterNotificacoes({ limite, pagina } = {}, { sinal } = {}) {
  return pedirJson(`${BASE}/notificacoes`, { parametros: { limite, pagina }, sinal })
}
