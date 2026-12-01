import { describe, expect, it } from 'vitest'
import { render, screen } from '@testing-library/react'
import { ErroApi } from '../api/cliente.js'
import { Erro } from './Estados.jsx'

describe('RF-50: erros de sessão e de permissão', () => {
  it('nao_autenticado pede para entrar, sem detalhes técnicos nem "Tentar de novo"', () => {
    render(<Erro erro={new ErroApi('nao_autenticado')} tentarDeNovo={() => {}} />)

    const alerta = screen.getByRole('alert')
    expect(alerta).toHaveTextContent('A sessão terminou ou não tem sessão iniciada')
    expect(alerta).not.toHaveTextContent('401')
    expect(screen.queryByRole('button', { name: 'Tentar de novo' })).not.toBeInTheDocument()
  })

  it('sem_permissao diz que a conta não tem permissão', () => {
    render(<Erro erro={new ErroApi('sem_permissao')} tentarDeNovo={() => {}} />)

    const alerta = screen.getByRole('alert')
    expect(alerta).toHaveTextContent('A sua conta não tem permissão para ver esta informação.')
    expect(alerta).not.toHaveTextContent('403')
    expect(screen.queryByRole('button', { name: 'Tentar de novo' })).not.toBeInTheDocument()
  })
})
