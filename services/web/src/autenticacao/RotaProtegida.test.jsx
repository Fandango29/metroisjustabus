import { describe, expect, it } from 'vitest'
import { screen } from '@testing-library/react'
import { Route, Routes } from 'react-router'
import RotaProtegida from './RotaProtegida.jsx'
import { renderNaRota } from '../testes/render.jsx'
import { passageiro, sessaoFalsa, staff } from '../testes/sessao.js'

// Rotas de teste, independentes das da app (as do passageiro, da #61, testam-se nas suas
// páginas; as do staff vêm com o backoffice)
const rotas = (
  <Routes>
    <Route path="/" element={<h1>Início</h1>} />
    <Route
      path="/bilhetes"
      element={
        <RotaProtegida papel="passageiro">
          <h1>Os meus bilhetes</h1>
        </RotaProtegida>
      }
    />
    <Route path="/conta" element={<RotaProtegida><h1>A minha conta</h1></RotaProtegida>} />
    <Route element={<RotaProtegida papel="staff" />}>
      <Route path="/backoffice/perturbacoes" element={<h1>Gerir perturbações</h1>} />
    </Route>
  </Routes>
)

const abrir = (caminho, sessao) => renderNaRota(caminho, { sessao, rotas })

describe('RF-50, RF-51: rotas protegidas', () => {
  it('sem sessão, leva ao login e volta a esta página, sem mostrar o conteúdo', () => {
    const sessao = sessaoFalsa()
    abrir('/bilhetes?ordem=recentes', sessao)

    expect(screen.getByRole('status')).toHaveTextContent('A abrir a página de entrada…')
    expect(screen.queryByRole('heading', { name: 'Os meus bilhetes' })).not.toBeInTheDocument()
    expect(sessao.entrar).toHaveBeenCalledOnce()
    expect(sessao.entrar).toHaveBeenCalledWith(`${window.location.origin}/bilhetes?ordem=recentes`)
  })

  it('enquanto confirma a sessão, espera, sem levar ao login', () => {
    const sessao = sessaoFalsa({ estado: 'a_verificar' })
    abrir('/bilhetes', sessao)

    expect(screen.getByRole('status')).toHaveTextContent('A verificar a sessão…')
    expect(sessao.entrar).not.toHaveBeenCalled()
  })

  it('a confirmação acaba sem sessão: aí leva ao login', () => {
    const sessao = sessaoFalsa({ estado: 'a_verificar' })
    abrir('/bilhetes', sessao)

    sessao.mudar({ estado: 'visitante' })

    expect(sessao.entrar).toHaveBeenCalledOnce()
  })

  it('a sair, não volta a levar ao login', () => {
    const sessao = sessaoFalsa({ estado: 'a_sair' })
    abrir('/bilhetes', sessao)

    expect(screen.getByRole('status')).toHaveTextContent('A sair…')
    expect(sessao.entrar).not.toHaveBeenCalled()
  })

  it('com sessão e o papel, mostra a página', () => {
    const sessao = passageiro()
    abrir('/bilhetes', sessao)

    expect(screen.getByRole('heading', { level: 1, name: 'Os meus bilhetes' })).toBeVisible()
    expect(sessao.entrar).not.toHaveBeenCalled()
  })

  it('sem papel exigido, basta ter sessão', () => {
    abrir('/conta', passageiro())

    expect(screen.getByRole('heading', { level: 1, name: 'A minha conta' })).toBeVisible()
  })

  it('sem o papel, "Sem permissão" (o passageiro no backoffice)', () => {
    const sessao = passageiro()
    abrir('/backoffice/perturbacoes', sessao)

    expect(screen.getByRole('heading', { level: 1, name: 'Sem permissão' })).toBeVisible()
    expect(screen.queryByRole('heading', { name: 'Gerir perturbações' })).not.toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Voltar à página inicial' })).toHaveAttribute('href', '/')
    expect(sessao.entrar).not.toHaveBeenCalled()
  })

  it('com o papel staff, mostra as rotas filhas (Outlet)', () => {
    abrir('/backoffice/perturbacoes', staff())

    expect(screen.getByRole('heading', { level: 1, name: 'Gerir perturbações' })).toBeVisible()
  })

  it('a sessão acaba numa página protegida: leva ao login', () => {
    const sessao = passageiro()
    abrir('/bilhetes', sessao)

    sessao.mudar({ estado: 'visitante' })

    expect(screen.queryByRole('heading', { name: 'Os meus bilhetes' })).not.toBeInTheDocument()
    expect(sessao.entrar).toHaveBeenCalledWith(`${window.location.origin}/bilhetes`)
  })

  it.each([
    ['https', 'A entrada só funciona com ligação segura (HTTPS).'],
    ['configuracao', null],
  ])('sem login disponível (%s), explica e não mostra a página', (motivo, explicacao) => {
    const sessao = sessaoFalsa({ estado: 'indisponivel', motivo })
    abrir('/bilhetes', sessao)

    expect(screen.getByRole('heading', { level: 1, name: 'Entrada indisponível' })).toBeVisible()
    expect(screen.queryByRole('heading', { name: 'Os meus bilhetes' })).not.toBeInTheDocument()
    if (explicacao) expect(screen.getByText(explicacao)).toBeVisible()
    else expect(screen.queryByText(/HTTPS/)).not.toBeInTheDocument()
    expect(sessao.entrar).not.toHaveBeenCalled()
  })
})
