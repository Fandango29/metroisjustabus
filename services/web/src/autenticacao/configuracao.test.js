import { describe, expect, it } from 'vitest'
import {
  CAMINHO_CONFIGURACAO,
  lerConfiguracao,
  resolverUrlKeycloak,
  validarConfiguracao,
} from './configuracao.js'
import { falha, ok, semRede, simularApi } from '../testes/api.js'

const METRO_DEV = new URL('http://10.0.0.7:8003/linhas')
const PRODUCAO = new URL('https://metro.exemplo/perturbacoes')

const valida = (url) => ({ keycloak: { url, realm: 'metroisjustabus', cliente: 'web' } })

describe('RF-50:endereço do Keycloak na configuração', () => {
  it.each([
    ['/auth', PRODUCAO, 'https://metro.exemplo/auth'],
    ['/auth/', PRODUCAO, 'https://metro.exemplo/auth'],
    [':8080', METRO_DEV, 'http://10.0.0.7:8080'],
    [':8080', PRODUCAO, 'https://metro.exemplo:8080'],
    ['http://localhost:8080', METRO_DEV, 'http://localhost:8080'],
    ['https://contas.exemplo/auth', METRO_DEV, 'https://contas.exemplo/auth'],
  ])('%s na página %s dá %s', (valor, pagina, esperado) => {
    expect(resolverUrlKeycloak(valor, pagina)).toBe(esperado)
  })

  it.each([
    ['javascript:alert(1)'],
    ['data:text/html,x'],
    ['//outro.exemplo/auth'],
    ['ftp://outro.exemplo'],
    ['http://utilizador:segredo@outro.exemplo'],
    ['http://outro.exemplo/auth?x=1'],
    ['http://outro.exemplo/auth#x'],
    [':porta'],
    [':99999'],
    ['auth'],
    [''],
    [null],
    [8080],
  ])('recusa %s', (valor) => {
    expect(resolverUrlKeycloak(valor, METRO_DEV)).toBeNull()
  })
})

describe('RF-50:validação da configuração', () => {
  it('devolve a configuração do keycloak-js', () => {
    expect(validarConfiguracao(valida(':8080'), METRO_DEV)).toEqual({
      url: 'http://10.0.0.7:8080',
      realm: 'metroisjustabus',
      clientId: 'web',
    })
  })

  it.each([
    ['sem keycloak', {}],
    ['corpo nulo', null],
    ['sem realm', { keycloak: { url: '/auth', cliente: 'web' } }],
    ['sem cliente', { keycloak: { url: '/auth', realm: 'metroisjustabus' } }],
    ['realm com barra', { keycloak: { url: '/auth', realm: 'a/b', cliente: 'web' } }],
    ['cliente vazio', { keycloak: { url: '/auth', realm: 'metroisjustabus', cliente: '' } }],
    ['url inválido', valida('javascript:x')],
  ])('%s dá null', (_nome, corpo) => {
    expect(validarConfiguracao(corpo, METRO_DEV)).toBeNull()
  })
})

describe('RF-50:leitura do /config.json', () => {
  it('lê a configuração do próprio site', async () => {
    const api = simularApi({ [CAMINHO_CONFIGURACAO]: ok(valida('/auth')) })

    const configuracao = await lerConfiguracao()

    expect(configuracao).toEqual({
      url: `${window.location.origin}/auth`,
      realm: 'metroisjustabus',
      clientId: 'web',
    })
    expect(api.urls()).toEqual(['/config.json'])
  })

  it('sem o ficheiro, o login fica indisponível (null), sem rejeitar', async () => {
    simularApi({ [CAMINHO_CONFIGURACAO]: falha(404) })

    expect(await lerConfiguracao()).toBeNull()
  })

  it('sem rede, null', async () => {
    simularApi({ [CAMINHO_CONFIGURACAO]: semRede() })

    expect(await lerConfiguracao()).toBeNull()
  })

  it('com valores inválidos, null', async () => {
    simularApi({ [CAMINHO_CONFIGURACAO]: ok(valida('//outro.exemplo')) })

    expect(await lerConfiguracao()).toBeNull()
  })
})
