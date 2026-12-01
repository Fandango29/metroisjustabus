// Sessão simulada para os testes dos componentes (sem Keycloak nem rede). Tem a mesma forma que
// a de autenticacao/sessaoKeycloak.js; os testes da sessão real estão em sessaoKeycloak.test.js.
import { act } from '@testing-library/react'
import { vi } from 'vitest'

function congelar({ estado, nome = null, papeis = [], motivo }) {
  return Object.freeze({
    estado,
    nome,
    papeis: Object.freeze([...papeis]),
    ...(motivo ? { motivo } : {}),
  })
}

/**
 * @param {object} [inicial] {estado, nome, papeis, motivo}; por omissão, visitante
 * @param {string | null} [token] o que obterToken dá com sessão
 */
export function sessaoFalsa(inicial = { estado: 'visitante' }, token = 'token-de-teste') {
  let atual = congelar(inicial)
  const ouvintes = new Set()
  return {
    iniciar: vi.fn(),
    obterEstado: () => atual,
    subscrever(ouvinte) {
      ouvintes.add(ouvinte)
      return () => ouvintes.delete(ouvinte)
    },
    entrar: vi.fn(async () => {}),
    criarConta: vi.fn(async () => {}),
    sair: vi.fn(async () => {}),
    obterToken: vi.fn(async () => (atual.estado === 'autenticado' ? token : null)),
    renovar: vi.fn(async () => null),
    /** Muda o estado como a sessão real (p. ex. a sessão acabou no Keycloak). */
    mudar(novo) {
      act(() => {
        atual = congelar(novo)
        for (const ouvinte of ouvintes) ouvinte()
      })
    },
  }
}

/** Passageiro com sessão iniciada. */
export const passageiro = (nome = 'Ana Passageira') =>
  sessaoFalsa({ estado: 'autenticado', nome, papeis: ['passageiro'] }, 'token-da-ana')

/** Conta só com o papel staff, sem passageiro (#61: não compra nem tem bilhetes). */
export const soStaff = () =>
  sessaoFalsa({ estado: 'autenticado', nome: 'Sara Staff', papeis: ['staff'] }, 'token-da-sara')

/** Staff com sessão iniciada (o staff de teste do realm também é passageiro). */
export const staff = () =>
  sessaoFalsa({ estado: 'autenticado', nome: 'Rui Staff', papeis: ['passageiro', 'staff'] }, 'token-do-rui')
