// Utilitário dos testes das páginas: mostra a Web App num caminho, com as rotas reais e uma
// sessão simulada (por omissão, um visitante).
import { render } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { definirAutenticacao } from '../api/cliente.js'
import ProvedorSessao from '../autenticacao/ProvedorSessao.jsx'
import RotasApp from '../rotas.jsx'
import { sessaoFalsa } from './sessao.js'

/**
 * Mostra a Web App no caminho dado, como se o visitante o tivesse aberto. A sessão fica ligada
 * ao cliente da API, como em main.jsx.
 *
 * @param {string} caminho
 * @param {object} [opcoes]
 * @param {object} [opcoes.sessao] de testes/sessao.js
 * @param {import('react').ReactNode} [opcoes.rotas] outras rotas em vez das da app
 */
export function renderNaRota(caminho, { sessao = sessaoFalsa(), rotas = <RotasApp /> } = {}) {
  const utilizador = userEvent.setup()
  definirAutenticacao(sessao)
  const resultado = render(
    <ProvedorSessao sessao={sessao}>
      <MemoryRouter initialEntries={[caminho]}>{rotas}</MemoryRouter>
    </ProvedorSessao>,
  )
  return { utilizador, sessao, ...resultado }
}
