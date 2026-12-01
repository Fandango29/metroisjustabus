// Configuração do login (RF-50): onde está o Keycloak, o realm e o cliente. Lê-se do
// /config.json quando a app arranca, para o mesmo build servir em todos os ambientes:
// - contentor: o nginx.conf gera-o a partir de WEB_KEYCLOAK_* (produção: /auth; metro-dev: :8080);
// - npm run dev: o vite.config.js serve-o com KEYCLOAK_URL (por omissão http://localhost:8080).
// Uma configuração que não chega ou é inválida deixa o login indisponível; as páginas
// públicas continuam a funcionar (A-22).
import { pedirJson } from '../api/cliente.js'

export const CAMINHO_CONFIGURACAO = '/config.json'

const NOME = /^[A-Za-z0-9._-]{1,100}$/
const PORTA = /^:\d{1,5}$/

/**
 * Endereço do Keycloak, absoluto e sem barra final, a partir do valor da configuração:
 * "/auth" (caminho no próprio site), ":8080" (o host da página, nessa porta) ou um URL
 * http(s) absoluto. Qualquer outra coisa (outro esquema, "//host", credenciais, query ou
 * fragmento) dá null.
 *
 * @param {unknown} valor
 * @param {Location | URL} pagina endereço da página (window.location)
 */
export function resolverUrlKeycloak(valor, pagina = window.location) {
  if (typeof valor !== 'string') return null
  let url
  try {
    if (PORTA.test(valor)) {
      url = new URL(`${pagina.protocol}//${pagina.hostname}${valor}`)
    } else if (valor.startsWith('/') && !valor.startsWith('//')) {
      url = new URL(valor, pagina.origin)
    } else if (/^https?:\/\//i.test(valor)) {
      url = new URL(valor)
    } else {
      return null
    }
  } catch {
    return null
  }
  if (url.username || url.password || url.search || url.hash) return null
  return url.href.replace(/\/+$/, '')
}

/**
 * {url, realm, clientId} pronto para o keycloak-js, ou null se a configuração não for válida.
 *
 * @param {unknown} corpo o JSON do /config.json
 * @param {Location | URL} [pagina]
 */
export function validarConfiguracao(corpo, pagina = window.location) {
  const keycloak = corpo?.keycloak
  const url = resolverUrlKeycloak(keycloak?.url, pagina)
  if (!url) return null
  if (typeof keycloak.realm !== 'string' || !NOME.test(keycloak.realm)) return null
  if (typeof keycloak.cliente !== 'string' || !NOME.test(keycloak.cliente)) return null
  return { url, realm: keycloak.realm, clientId: keycloak.cliente }
}

/** Lê e valida o /config.json. Nunca rejeita: sem configuração válida, devolve null. */
export async function lerConfiguracao() {
  try {
    return validarConfiguracao(await pedirJson(CAMINHO_CONFIGURACAO))
  } catch {
    return null
  }
}
