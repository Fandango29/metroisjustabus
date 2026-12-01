// Acrescenta os matchers do jest-dom (toBeInTheDocument, ...) ao expect do Vitest
import '@testing-library/jest-dom/vitest'
import { afterEach, expect, vi } from 'vitest'
import { cleanup } from '@testing-library/react'
import { definirAutenticacao } from './api/cliente.js'
import { retirarPedidosInesperados } from './testes/api.js'

// Cada teste começa sem o DOM, o fetch simulado, a sessão, o storage e o relógio fixo do
// anterior. A limpeza vem antes da verificação, para um teste que falhe aqui não estragar o
// seguinte.
afterEach(() => {
  const inesperados = retirarPedidosInesperados()
  cleanup()
  definirAutenticacao(null)
  localStorage.clear()
  sessionStorage.clear()
  vi.unstubAllGlobals()
  vi.useRealTimers()
  expect(inesperados, 'pedidos à API sem resposta simulada').toEqual([])
})
