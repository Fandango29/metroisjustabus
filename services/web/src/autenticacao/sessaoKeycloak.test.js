// Testes da sessão com o keycloak-js real (sem rede): o Keycloak é simulado só nas fronteiras
// (o endpoint de token, por fetch, e as páginas dos iframes, por postMessage). O endpoint de
// token simulado verifica o PKCE como o Keycloak: SHA-256 do code_verifier = code_challenge.
import { Buffer } from 'node:buffer'
import { createHash } from 'node:crypto'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  CAMINHO_CHECK_SSO,
  MARGEM_RENOVACAO_S,
  NOVA_TENTATIVA_MS,
  TEMPO_LIMITE_ARRANQUE_MS,
  criarSessaoKeycloak,
} from './sessaoKeycloak.js'

const KEYCLOAK = 'http://localhost:8080'
const REALM = `${KEYCLOAK}/realms/metroisjustabus`
const OIDC = `${REALM}/protocol/openid-connect`
const CONFIGURACAO = { url: KEYCLOAK, realm: 'metroisjustabus', clientId: 'web' }
const VALIDADE_S = 300

const base64url = (objeto) => Buffer.from(JSON.stringify(objeto)).toString('base64url')
const jwt = (campos) => `${base64url({ alg: 'RS256', typ: 'JWT' })}.${base64url(campos)}.assinatura`
const conteudo = (token) => JSON.parse(Buffer.from(token.split('.')[1], 'base64url').toString())
const agoraS = () => Math.floor(Date.now() / 1000)

/** Tokens como os do realm (access token com azp, typ Bearer e realm_access.roles). */
function tokens({ nonce, serie, nome = 'Ana Passageira', papeis = ['passageiro'] }) {
  const iat = agoraS()
  const pessoa = { sub: 'id-ana', name: nome, email: 'ana@teste.local' }
  return {
    access_token: jwt({ ...pessoa, typ: 'Bearer', azp: 'web', iat, exp: iat + VALIDADE_S, serie, realm_access: { roles: papeis } }),
    refresh_token: jwt({ typ: 'Refresh', azp: 'web', iat, exp: iat + 1800, serie }),
    id_token: jwt({ ...pessoa, typ: 'ID', azp: 'web', iat, exp: iat + VALIDADE_S, nonce, serie }),
    token_type: 'Bearer',
    expires_in: VALIDADE_S,
  }
}

/**
 * Keycloak simulado. `sessao` diz se o browser tem sessão no Keycloak (para o check-sso),
 * `renovacao` o que o endpoint responde aos refresh tokens ('ok', 'recusada' ou 'sem_rede').
 */
function simularKeycloak() {
  const keycloak = {
    sessao: null,
    silencioso: 'responde',
    renovacao: ['ok'],
    pedidosSilenciosos: [],
    pedidosToken: [],
    codigos: new Map(),
    serie: 0,
  }

  /** O que o Keycloak faz a um pedido de autorização: devolve o URL de regresso. */
  keycloak.autorizar = (url, resultado = 'codigo') => {
    const p = url.searchParams
    if (resultado === 'erro') return `${p.get('redirect_uri')}#error=access_denied&state=${p.get('state')}`
    const codigo = `codigo-${keycloak.codigos.size + 1}`
    keycloak.codigos.set(codigo, {
      nonce: p.get('nonce'),
      desafio: p.get('code_challenge'),
      redirectUri: p.get('redirect_uri'),
    })
    return `${p.get('redirect_uri')}#state=${p.get('state')}&session_state=sessao-1&code=${codigo}`
  }

  const enviar = (iframe, data) =>
    window.dispatchEvent(
      new MessageEvent('message', { data, origin: window.location.origin, source: iframe.contentWindow }),
    )

  const observador = new MutationObserver((mudancas) => {
    for (const { addedNodes } of mudancas) {
      for (const no of addedNodes) {
        if (!(no instanceof HTMLIFrameElement)) continue
        const src = new URL(no.getAttribute('src'))
        if (no.title === 'keycloak-3p-check-iframe') {
          expect(src.href).toBe(`${OIDC}/3p-cookies/step1.html`)
          enviar(no, 'supported')
        } else if (no.title === 'keycloak-silent-check-sso') {
          keycloak.pedidosSilenciosos.push(src)
          if (keycloak.silencioso !== 'responde') continue
          const p = src.searchParams
          enviar(
            no,
            keycloak.sessao
              ? keycloak.autorizar(src)
              : `${p.get('redirect_uri')}#error=login_required&state=${p.get('state')}`,
          )
        }
      }
    }
  })
  observador.observe(document.body, { childList: true })
  keycloak.parar = () => observador.disconnect()

  const responder = (estado, corpo) =>
    new Response(JSON.stringify(corpo), { status: estado, headers: { 'Content-Type': 'application/json' } })

  vi.stubGlobal(
    'fetch',
    vi.fn(async (url, init = {}) => {
      if (url !== `${OIDC}/token`) throw new TypeError(`pedido inesperado: ${url}`)
      const corpo = new URLSearchParams(init.body)
      keycloak.pedidosToken.push(corpo)
      if (corpo.get('client_id') !== 'web') return responder(400, { error: 'invalid_client' })

      if (corpo.get('grant_type') === 'authorization_code') {
        const pedido = keycloak.codigos.get(corpo.get('code'))
        keycloak.codigos.delete(corpo.get('code'))
        const verificador = corpo.get('code_verifier') ?? ''
        const desafio = createHash('sha256').update(verificador).digest('base64url')
        if (!pedido || pedido.desafio !== desafio || pedido.redirectUri !== corpo.get('redirect_uri')) {
          return responder(400, { error: 'invalid_grant' })
        }
        keycloak.serie += 1
        return responder(200, tokens({ nonce: pedido.nonce, serie: keycloak.serie, ...keycloak.sessao }))
      }

      if (corpo.get('grant_type') === 'refresh_token') {
        const resultado = keycloak.renovacao.length > 1 ? keycloak.renovacao.shift() : keycloak.renovacao[0]
        if (resultado === 'sem_rede') throw new TypeError('Failed to fetch')
        if (resultado === 'recusada') return responder(400, { error: 'invalid_grant' })
        keycloak.serie += 1
        return responder(200, tokens({ serie: keycloak.serie, ...keycloak.sessao }))
      }
      return responder(400, { error: 'unsupported_grant_type' })
    }),
  )
  return keycloak
}

function novaSessao(opcoes = {}) {
  const navegar = vi.fn()
  const lerConfig = vi.fn(async () => CONFIGURACAO)
  const sessao = criarSessaoKeycloak({ lerConfig, navegar, ...opcoes })
  return { sessao, navegar, lerConfig }
}

/** Entra pelo Keycloak e volta à Web App, como um browser: devolve a sessão "recarregada". */
async function entrarPeloKeycloak(keycloak, destino = '/bilhetes') {
  const antes = novaSessao()
  await antes.sessao.iniciar()
  await antes.sessao.entrar(`${window.location.origin}${destino}`)
  const regresso = new URL(keycloak.autorizar(new URL(antes.navegar.mock.calls[0][0])))
  keycloak.sessao = { nome: 'Ana Passageira' }
  window.history.replaceState(null, '', `${regresso.pathname}${regresso.search}${regresso.hash}`)
  const depois = novaSessao()
  await depois.sessao.iniciar()
  return depois
}

function storageVazio() {
  expect(localStorage.length).toBe(0)
  expect(sessionStorage.length).toBe(0)
}

let keycloak

beforeEach(() => {
  vi.stubGlobal('isSecureContext', true)
  window.history.replaceState(null, '', '/')
  keycloak = simularKeycloak()
})

afterEach(() => {
  keycloak.parar()
  document.body.replaceChildren()
  window.history.replaceState(null, '', '/')
  vi.useRealTimers()
  vi.restoreAllMocks()
})

describe('RF-50: arranque e check-sso silencioso', () => {
  it('sem sessão no Keycloak fica visitante, sem redirect, sem pedidos de token e sem storage', async () => {
    const { sessao, navegar } = novaSessao()
    expect(sessao.obterEstado().estado).toBe('a_verificar')

    await sessao.iniciar()

    expect(sessao.obterEstado()).toMatchObject({ estado: 'visitante', nome: null, papeis: [] })
    expect(navegar).not.toHaveBeenCalled()
    expect(keycloak.pedidosToken).toHaveLength(0)
    const [silencioso] = keycloak.pedidosSilenciosos
    expect(`${silencioso.origin}${silencioso.pathname}`).toBe(`${OIDC}/auth`)
    expect(silencioso.searchParams.get('prompt')).toBe('none')
    expect(silencioso.searchParams.get('response_type')).toBe('code')
    expect(silencioso.searchParams.get('code_challenge_method')).toBe('S256')
    expect(silencioso.searchParams.get('redirect_uri')).toBe(`${window.location.origin}${CAMINHO_CHECK_SSO}`)
    storageVazio()
    expect(await sessao.obterToken()).toBeNull()
  })

  it('ao recarregar a página, recupera a sessão pelo iframe, sem pedir a password', async () => {
    keycloak.sessao = { nome: 'Ana Passageira', papeis: ['passageiro', 'staff'] }
    const { sessao, navegar } = novaSessao()

    await sessao.iniciar()

    expect(sessao.obterEstado()).toMatchObject({
      estado: 'autenticado',
      nome: 'Ana Passageira',
      papeis: ['passageiro', 'staff'],
    })
    expect(navegar).not.toHaveBeenCalled()
    expect(keycloak.pedidosToken.map((p) => p.get('grant_type'))).toEqual(['authorization_code'])
    expect(conteudo(await sessao.obterToken())).toMatchObject({ typ: 'Bearer', azp: 'web' })
    storageVazio()
  })

  it('só arranca uma vez, mesmo chamado duas vezes (StrictMode)', async () => {
    const { sessao, lerConfig } = novaSessao()

    await Promise.all([sessao.iniciar(), sessao.iniciar()])

    expect(lerConfig).toHaveBeenCalledOnce()
    expect(keycloak.pedidosSilenciosos).toHaveLength(1)
  })

  it('avisa os subscritores quando o estado muda', async () => {
    const { sessao } = novaSessao()
    const ouvinte = vi.fn()
    const cancelar = sessao.subscrever(ouvinte)

    await sessao.iniciar()

    expect(ouvinte).toHaveBeenCalled()
    cancelar()
    ouvinte.mockClear()
    keycloak.sessao = { nome: 'Ana Passageira' }
    await entrarPeloKeycloak(keycloak)
    expect(ouvinte).not.toHaveBeenCalled()
  })

  it('fora de um contexto seguro (HTTP sem ser localhost) o login fica indisponível', async () => {
    vi.stubGlobal('isSecureContext', false)
    const { sessao, lerConfig } = novaSessao()

    await sessao.iniciar()

    expect(sessao.obterEstado()).toMatchObject({ estado: 'indisponivel', motivo: 'https' })
    expect(lerConfig).not.toHaveBeenCalled()
    expect(keycloak.pedidosSilenciosos).toHaveLength(0)
  })

  it('sem configuração válida o login fica indisponível', async () => {
    const { sessao } = novaSessao({ lerConfig: async () => null })

    await sessao.iniciar()

    expect(sessao.obterEstado()).toMatchObject({ estado: 'indisponivel', motivo: 'configuracao' })
    expect(keycloak.pedidosSilenciosos).toHaveLength(0)
  })

  it('com o iframe preso numa página do Keycloak, fica indisponível ao fim do tempo limite', async () => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
    keycloak.silencioso = 'sem_resposta'
    const { sessao } = novaSessao()

    const arranque = sessao.iniciar()
    await vi.advanceTimersByTimeAsync(TEMPO_LIMITE_ARRANQUE_MS - 1)
    expect(sessao.obterEstado().estado).toBe('a_verificar')
    await vi.advanceTimersByTimeAsync(1)
    await arranque

    expect(sessao.obterEstado()).toMatchObject({ estado: 'indisponivel', motivo: 'servico' })
    expect(await sessao.obterToken()).toBeNull()
  })
})

describe('RF-50: entrar e criar conta (Authorization Code com PKCE S256)', () => {
  it('"Entrar" leva ao login do Keycloak com PKCE S256 e regresso à página', async () => {
    const { sessao, navegar } = novaSessao()
    await sessao.iniciar()

    await sessao.entrar(`${window.location.origin}/bilhetes?pagina=2`)

    expect(navegar).toHaveBeenCalledOnce()
    const url = new URL(navegar.mock.calls[0][0])
    expect(`${url.origin}${url.pathname}`).toBe(`${OIDC}/auth`)
    const p = url.searchParams
    expect(p.get('client_id')).toBe('web')
    expect(p.get('response_type')).toBe('code')
    expect(p.get('response_mode')).toBe('fragment')
    expect(p.get('code_challenge_method')).toBe('S256')
    expect(p.get('code_challenge')).toMatch(/^[A-Za-z0-9_-]{43}$/)
    expect(p.get('scope').split(' ')).toContain('openid')
    expect(p.get('redirect_uri')).toBe(`${window.location.origin}/bilhetes?pagina=2`)
    expect(p.has('prompt')).toBe(false)
    // Nada de password nem de tokens no pedido
    expect([...p.keys()].sort()).toEqual(
      ['client_id', 'code_challenge', 'code_challenge_method', 'nonce', 'redirect_uri', 'response_mode', 'response_type', 'scope', 'state'],
    )
  })

  it('um segundo clique enquanto muda de página não faz outro pedido de login', async () => {
    const { sessao, navegar } = novaSessao()
    await sessao.iniciar()

    await Promise.all([sessao.entrar(), sessao.entrar()])

    expect(navegar).toHaveBeenCalledOnce()
  })

  it('um destino de outro site volta à página inicial', async () => {
    const { sessao, navegar } = novaSessao()
    await sessao.iniciar()

    await sessao.entrar('https://outro.exemplo/roubar')

    const url = new URL(navegar.mock.calls[0][0])
    expect(url.searchParams.get('redirect_uri')).toBe(`${window.location.origin}/`)
  })

  it('"Criar conta" leva ao registo do Keycloak, também com PKCE, e de volta à página', async () => {
    window.history.replaceState(null, '', '/linhas')
    const { sessao, navegar } = novaSessao()
    await sessao.iniciar()

    await sessao.criarConta()

    const url = new URL(navegar.mock.calls[0][0])
    expect(`${url.origin}${url.pathname}`).toBe(`${OIDC}/registrations`)
    expect(url.searchParams.get('response_type')).toBe('code')
    expect(url.searchParams.get('code_challenge_method')).toBe('S256')
    expect(url.searchParams.get('redirect_uri')).toBe(`${window.location.origin}/linhas`)
  })

  it('o regresso troca o código com o verificador PKCE; tokens só em memória', async () => {
    const { sessao, navegar } = await entrarPeloKeycloak(keycloak, '/bilhetes')

    expect(sessao.obterEstado()).toMatchObject({
      estado: 'autenticado',
      nome: 'Ana Passageira',
      papeis: ['passageiro'],
    })
    expect(navegar).not.toHaveBeenCalled()
    const [troca] = keycloak.pedidosToken
    expect(troca.get('grant_type')).toBe('authorization_code')
    expect(troca.get('code_verifier')).toMatch(/^[A-Za-z0-9]{96}$/)
    expect(troca.get('redirect_uri')).toBe(`${window.location.origin}/bilhetes`)
    // O código sai do endereço e não fica nada no storage nem nos cookies
    expect(window.location.pathname).toBe('/bilhetes')
    expect(window.location.hash).toBe('')
    storageVazio()
    expect(document.cookie).toBe('')
    expect(conteudo(await sessao.obterToken())).toMatchObject({ typ: 'Bearer', azp: 'web' })
  })

  it('um código trocado com outro verificador é recusado pelo Keycloak e fica sem sessão', async () => {
    const antes = novaSessao()
    await antes.sessao.iniciar()
    await antes.sessao.entrar()
    const pedido = new URL(antes.navegar.mock.calls[0][0])
    // Outro pedido (outro challenge): o verificador guardado já não corresponde
    pedido.searchParams.set('code_challenge', createHash('sha256').update('outro').digest('base64url'))
    const regresso = new URL(keycloak.autorizar(pedido))
    window.history.replaceState(null, '', `${regresso.pathname}${regresso.hash}`)

    const depois = novaSessao()
    await depois.sessao.iniciar()

    expect(depois.sessao.obterEstado().estado).not.toBe('autenticado')
    expect(await depois.sessao.obterToken()).toBeNull()
  })

  it('o regresso com o login recusado (erro no fragmento) fica visitante, sem erro', async () => {
    const antes = novaSessao()
    await antes.sessao.iniciar()
    await antes.sessao.entrar()
    const regresso = new URL(keycloak.autorizar(new URL(antes.navegar.mock.calls[0][0]), 'erro'))
    window.history.replaceState(null, '', `${regresso.pathname}${regresso.hash}`)

    const depois = novaSessao()
    await depois.sessao.iniciar()

    expect(depois.sessao.obterEstado().estado).toBe('visitante')
    expect(window.location.hash).toBe('')
    storageVazio()
  })
})

describe('RF-50: renovação do token', () => {
  async function comSessao() {
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout', 'Date'] })
    keycloak.sessao = { nome: 'Ana Passageira' }
    const { sessao } = novaSessao()
    await sessao.iniciar()
    expect(sessao.obterEstado().estado).toBe('autenticado')
    return sessao
  }

  const pedidosDeRenovacao = () =>
    keycloak.pedidosToken.filter((p) => p.get('grant_type') === 'refresh_token')

  it(`renova ${MARGEM_RENOVACAO_S} s antes de expirar, sem esperar por um pedido`, async () => {
    const sessao = await comSessao()
    const primeiro = await sessao.obterToken()

    await vi.advanceTimersByTimeAsync((VALIDADE_S - MARGEM_RENOVACAO_S - 2) * 1000)
    expect(pedidosDeRenovacao()).toHaveLength(0)
    await vi.advanceTimersByTimeAsync(3000)

    expect(pedidosDeRenovacao()).toHaveLength(1)
    const novo = await sessao.obterToken()
    expect(novo).not.toBe(primeiro)
    expect(conteudo(novo).exp).toBeGreaterThan(conteudo(primeiro).exp)
    expect(sessao.obterEstado().estado).toBe('autenticado')
    storageVazio()
  })

  it('se o Keycloak recusar a renovação (sessão terminada), volta a visitante sem erro', async () => {
    const sessao = await comSessao()
    keycloak.renovacao = ['recusada']

    await vi.advanceTimersByTimeAsync((VALIDADE_S - MARGEM_RENOVACAO_S + 1) * 1000)

    expect(sessao.obterEstado().estado).toBe('visitante')
    expect(await sessao.obterToken()).toBeNull()
  })

  it('sem rede, mantém o token enquanto vale e tenta de novo', async () => {
    const sessao = await comSessao()
    keycloak.renovacao = ['sem_rede', 'ok']

    await vi.advanceTimersByTimeAsync((VALIDADE_S - MARGEM_RENOVACAO_S + 1) * 1000)
    expect(pedidosDeRenovacao()).toHaveLength(1)
    expect(sessao.obterEstado().estado).toBe('autenticado')

    await vi.advanceTimersByTimeAsync(NOVA_TENTATIVA_MS)
    expect(pedidosDeRenovacao()).toHaveLength(2)
    expect(sessao.obterEstado().estado).toBe('autenticado')
  })

  it('sem rede até o token expirar, volta a visitante', async () => {
    const sessao = await comSessao()
    keycloak.renovacao = ['sem_rede']

    await vi.advanceTimersByTimeAsync((VALIDADE_S + 1) * 1000 + NOVA_TENTATIVA_MS)

    expect(sessao.obterEstado().estado).toBe('visitante')
    expect(await sessao.obterToken()).toBeNull()
  })

  it('obterToken renova um token quase a expirar antes de o dar', async () => {
    const sessao = await comSessao()
    // Sem o temporizador (p. ex. o separador esteve suspenso): o pedido renova
    vi.setSystemTime(Date.now() + (VALIDADE_S - 10) * 1000)

    const token = await sessao.obterToken()

    expect(pedidosDeRenovacao()).toHaveLength(1)
    expect(conteudo(token).serie).toBe(keycloak.serie)
  })

  it('renovar() depois de um 401 força a renovação e dá o token novo', async () => {
    const sessao = await comSessao()
    const antigo = await sessao.obterToken()

    const novo = await sessao.renovar()

    expect(pedidosDeRenovacao()).toHaveLength(1)
    expect(novo).not.toBe(antigo)
  })

  it('renovar() recusado pelo Keycloak dá null e volta a visitante', async () => {
    const sessao = await comSessao()
    keycloak.renovacao = ['recusada']

    expect(await sessao.renovar()).toBeNull()
    expect(sessao.obterEstado().estado).toBe('visitante')
  })
})

describe('RF-50: sair', () => {
  it('termina a sessão no Keycloak por POST (sem o ID token no URL) e esquece os tokens', async () => {
    const submeter = vi.spyOn(HTMLFormElement.prototype, 'submit').mockImplementation(() => {})
    keycloak.sessao = { nome: 'Ana Passageira' }
    const { sessao } = novaSessao()
    await sessao.iniciar()
    const idToken = keycloak.serie

    await sessao.sair()

    expect(submeter).toHaveBeenCalledOnce()
    const formulario = submeter.mock.contexts[0]
    expect(formulario.method).toBe('post')
    expect(formulario.getAttribute('action')).toBe(`${OIDC}/logout`)
    const campos = Object.fromEntries(new FormData(formulario))
    expect(campos.client_id).toBe('web')
    expect(campos.post_logout_redirect_uri).toBe(`${window.location.origin}/`)
    expect(conteudo(campos.id_token_hint)).toMatchObject({ typ: 'ID', serie: idToken })
    expect(sessao.obterEstado().estado).toBe('a_sair')
    expect(await sessao.obterToken()).toBeNull()
    expect(await sessao.renovar()).toBeNull()
    storageVazio()
  })

  it('sem sessão, sair não faz nada', async () => {
    const submeter = vi.spyOn(HTMLFormElement.prototype, 'submit').mockImplementation(() => {})
    const { sessao } = novaSessao()
    await sessao.iniciar()

    await sessao.sair()

    expect(submeter).not.toHaveBeenCalled()
    expect(sessao.obterEstado().estado).toBe('visitante')
  })
})
