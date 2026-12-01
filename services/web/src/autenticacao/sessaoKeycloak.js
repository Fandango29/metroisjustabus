// Sessão do passageiro (RF-50) com o Keycloak: o único sítio que usa o keycloak-js.
//
// - Authorization Code com PKCE S256, cliente público "web". A password só é escrita na
//   página do Keycloak; a Web App nunca a vê. Sem implicit flow.
// - Tokens só em memória (na instância do keycloak-js). O keycloak-js guarda no localStorage,
//   só durante o redirect, o estado do pedido de login (state, nonce, verificador PKCE) e
//   apaga-o quando processa o regresso. Nunca guarda tokens.
// - Ao abrir a página, recupera a sessão sem pedir a password (check-sso silencioso num iframe
//   que acaba em /silent-check-sso.html). Sem sessão, não há redirects: as páginas públicas
//   abrem como visitante (A-22).
// - O token renova-se MARGEM_RENOVACAO_S antes de expirar. Se a sessão acabar, volta-se ao
//   estado de visitante, sem erro.
// - O Web Crypto (SHA-256 do PKCE, UUIDs) só existe em contextos seguros: HTTPS ou localhost.
//   Fora disso o login fica indisponível (motivo "https") e as páginas públicas funcionam.
//
// Os estados que a interface vê (obterEstado/subscrever):
//   a_verificar    a ler a configuração ou a confirmar a sessão no Keycloak
//   visitante      sem sessão; "Entrar" e "Criar conta" disponíveis
//   autenticado    com sessão: nome e papéis (realm_access.roles do access token)
//   a_sair         a terminar a sessão no Keycloak (a página vai mudar)
//   indisponivel   sem login: motivo "https", "configuracao" ou "servico"
import Keycloak from 'keycloak-js'
import { lerConfiguracao } from './configuracao.js'

export const MARGEM_RENOVACAO_S = 30
// Uma renovação que falhou por rede tenta de novo ao fim deste tempo, enquanto o token valer
export const NOVA_TENTATIVA_MS = 10_000
// O check-sso silencioso não tem tempo limite no keycloak-js: um iframe que fique numa página
// de erro do Keycloak (p. ex. um redirect URI que não está no realm) prendia o arranque
export const TEMPO_LIMITE_ARRANQUE_MS = 10_000
export const CAMINHO_CHECK_SSO = '/silent-check-sso.html'

const VISITANTE = Object.freeze({ estado: 'visitante', nome: null, papeis: Object.freeze([]) })
const A_VERIFICAR = Object.freeze({ ...VISITANTE, estado: 'a_verificar' })
const A_SAIR = Object.freeze({ ...VISITANTE, estado: 'a_sair' })
const indisponivel = (motivo) => Object.freeze({ ...VISITANTE, estado: 'indisponivel', motivo })

function comTempoLimite(promessa, ms) {
  let temporizador
  const limite = new Promise((_resolver, rejeitar) => {
    temporizador = setTimeout(() => rejeitar(new Error('tempo limite')), ms)
  })
  return Promise.race([promessa, limite]).finally(() => clearTimeout(temporizador))
}

/** Um destino de regresso no próprio site; outro endereço volta à página inicial. */
function noSite(destino) {
  const origem = window.location.origin
  try {
    const url = new URL(destino, origem)
    return url.origin === origem ? url.href : `${origem}/`
  } catch {
    return `${origem}/`
  }
}

function texto(...valores) {
  return valores.find((valor) => typeof valor === 'string' && valor.trim() !== '') ?? null
}

/**
 * @param {object} [opcoes]
 * @param {() => Promise<{url: string, realm: string, clientId: string} | null>} [opcoes.lerConfig]
 * @param {(url: string) => void} [opcoes.navegar] muda de página (para o login ou o registo)
 */
export function criarSessaoKeycloak({
  lerConfig = lerConfiguracao,
  navegar = (url) => window.location.assign(url),
} = {}) {
  let keycloak = null
  let arranque = null
  let temporizador
  let aNavegar = false
  let aSair = false
  let estado = A_VERIFICAR
  const ouvintes = new Set()

  // Voltar a esta página com o botão "anterior" (bfcache) repõe os botões
  window.addEventListener('pageshow', () => {
    aNavegar = false
  })

  function publicar(novo) {
    estado = novo
    for (const ouvinte of ouvintes) ouvinte()
  }

  function expirado() {
    try {
      return keycloak.isTokenExpired()
    } catch {
      return true
    }
  }

  function estadoAutenticado() {
    const acesso = keycloak.tokenParsed ?? {}
    const identidade = keycloak.idTokenParsed ?? {}
    const papeis = Array.isArray(acesso.realm_access?.roles)
      ? acesso.realm_access.roles.filter((papel) => typeof papel === 'string')
      : []
    return Object.freeze({
      estado: 'autenticado',
      nome: texto(identidade.name, acesso.name, identidade.email, acesso.email) ?? 'Conta',
      papeis: Object.freeze(papeis),
    })
  }

  // Chamado pelo keycloak-js quando os tokens mudam (login, renovação, fim da sessão)
  function atualizar() {
    if (aSair) return
    if (keycloak?.authenticated && keycloak.token) {
      publicar(estadoAutenticado())
      agendarRenovacao()
    } else {
      clearTimeout(temporizador)
      if (estado.estado !== 'indisponivel') publicar(VISITANTE)
    }
  }

  function agendarRenovacao(atrasoMs) {
    clearTimeout(temporizador)
    let ms = atrasoMs
    if (ms === undefined) {
      const exp = keycloak.tokenParsed?.exp
      if (typeof exp !== 'number' || typeof keycloak.timeSkew !== 'number') return
      ms = (exp - Date.now() / 1000 + keycloak.timeSkew - MARGEM_RENOVACAO_S) * 1000
    }
    temporizador = setTimeout(renovarAntesDeExpirar, Math.max(0, ms))
  }

  async function renovarAntesDeExpirar() {
    try {
      // Com sucesso, o onAuthRefreshSuccess volta a agendar
      const renovado = await keycloak.updateToken(MARGEM_RENOVACAO_S)
      if (!renovado) agendarRenovacao()
    } catch {
      // O Keycloak recusou (sessão terminada): o keycloak-js já limpou os tokens
      if (!keycloak.authenticated) atualizar()
      else if (expirado()) await terminar()
      else agendarRenovacao(NOVA_TENTATIVA_MS)
    }
  }

  // Esquece os tokens (memória) e volta a visitante
  async function terminar() {
    clearTimeout(temporizador)
    if (keycloak?.token) await keycloak.clearToken()
    if (!aSair && estado.estado === 'autenticado') publicar(VISITANTE)
  }

  async function arrancar() {
    if (!window.isSecureContext) {
      publicar(indisponivel('https'))
      return
    }
    const configuracao = await lerConfig()
    if (!configuracao) {
      publicar(indisponivel('configuracao'))
      return
    }
    try {
      keycloak = new Keycloak(configuracao)
      keycloak.onAuthSuccess = atualizar
      keycloak.onAuthRefreshSuccess = atualizar
      keycloak.onAuthLogout = atualizar
      await comTempoLimite(
        keycloak.init({
          onLoad: 'check-sso',
          flow: 'standard',
          pkceMethod: 'S256',
          responseMode: 'fragment',
          // Sem o iframe de estado da sessão (precisa de cookies de terceiros): a sessão
          // confirma-se nas renovações
          checkLoginIframe: false,
          silentCheckSsoRedirectUri: `${window.location.origin}${CAMINHO_CHECK_SSO}`,
          // Sem o fallback, nunca se redireciona para o Keycloak só por abrir uma página
          silentCheckSsoFallback: false,
          // O logout vai num POST: o ID token nunca fica numa query string (RNF-11)
          logoutMethod: 'POST',
          messageReceiveTimeout: 5_000,
          enableLogging: false,
        }),
        TEMPO_LIMITE_ARRANQUE_MS,
      )
      atualizar()
    } catch (erro) {
      // Um erro de OAuth no regresso (p. ex. o pedido de login foi recusado) deixa só como
      // visitante; o resto (Keycloak sem resposta, configuração errada) deixa sem login
      if (typeof erro?.error === 'string') publicar(VISITANTE)
      else publicar(indisponivel('servico'))
    }
  }

  async function irPara(criarUrl) {
    if (!keycloak || aNavegar) return
    aNavegar = true
    try {
      navegar(await criarUrl())
    } catch {
      aNavegar = false
    }
  }

  return {
    /** Lê a configuração e confirma a sessão. Só arranca uma vez (StrictMode incluído). */
    iniciar() {
      arranque ??= arrancar()
      return arranque
    },

    obterEstado: () => estado,

    subscrever(ouvinte) {
      ouvintes.add(ouvinte)
      return () => ouvintes.delete(ouvinte)
    },

    /** Leva ao login do Keycloak e, depois, de volta ao destino (por omissão, esta página). */
    entrar(destino = window.location.href) {
      return irPara(() => keycloak.createLoginUrl({ redirectUri: noSite(destino) }))
    },

    /** RF-50: leva ao registo do Keycloak (conta nova com o papel passageiro) e de volta. */
    criarConta() {
      return irPara(() => keycloak.createRegisterUrl({ redirectUri: noSite(window.location.href) }))
    },

    /** Termina a sessão no Keycloak e esquece os tokens. */
    async sair() {
      if (!keycloak?.authenticated || aSair) return
      aSair = true
      clearTimeout(temporizador)
      publicar(A_SAIR)
      try {
        await keycloak.logout({ redirectUri: `${window.location.origin}/` })
      } finally {
        await keycloak.clearToken()
      }
    },

    /** Token atual para o cliente da API, renovado se estiver quase a expirar; ou null. */
    async obterToken() {
      if (!keycloak?.authenticated || aSair) return null
      try {
        await keycloak.updateToken(MARGEM_RENOVACAO_S)
      } catch {
        // Sem rede, o token atual ainda serve se não tiver expirado
      }
      if (keycloak.authenticated && !expirado()) return keycloak.token
      await terminar()
      return null
    },

    /** Depois de um 401: renova à força. Sem sessão no Keycloak, volta a visitante e dá null. */
    async renovar() {
      if (!keycloak?.authenticated || aSair) return null
      try {
        await keycloak.updateToken(-1)
        return keycloak.token ?? null
      } catch {
        await terminar()
        return null
      }
    },
  }
}
