// Acrescenta os matchers do jest-dom (toBeInTheDocument, ...) ao expect do Vitest
import '@testing-library/jest-dom/vitest'
import { afterEach, expect, vi } from 'vitest'
import { cleanup } from '@testing-library/react'
import { definirAutenticacao } from './api/cliente.js'
import { retirarPedidosInesperados } from './testes/api.js'

// #70: o jsdom tem o <dialog>, mas não o showModal() nem o close(). Este substituto mínimo só
// abre, fecha e dispara os eventos como o browser (o Esc dispara cancel e depois close). O foco
// preso no painel e o resto da página inerte são do browser e não se testam aqui.
if (!HTMLDialogElement.prototype.showModal) {
  HTMLDialogElement.prototype.showModal = function showModal() {
    if (this.open) throw new DOMException('O dialog já está aberto', 'InvalidStateError')
    this.setAttribute('open', '')
  }
  HTMLDialogElement.prototype.close = function close() {
    if (!this.open) return
    this.removeAttribute('open')
    this.dispatchEvent(new Event('close'))
  }
  document.addEventListener('keydown', (evento) => {
    const aberto = document.querySelector('dialog[open]')
    if (evento.key !== 'Escape' || !aberto) return
    if (aberto.dispatchEvent(new Event('cancel', { cancelable: true }))) aberto.close()
  })
}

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
