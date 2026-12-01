import { afterEach, describe, expect, it } from 'vitest'
import { screen } from '@testing-library/react'
import { falha, simularApi } from './testes/api.js'

afterEach(() => {
  document.body.innerHTML = ''
})

describe('arranque da aplicação', () => {
  it('monta a App dentro do elemento #root', async () => {
    const raiz = document.createElement('div')
    raiz.id = 'root'
    document.body.appendChild(raiz)
    // A sessão lê o /config.json ao arrancar: sem ele, o login fica indisponível (sem rede)
    simularApi({ '/config.json': falha(404) })

    await import('./main.jsx')

    const titulo = await screen.findByRole('heading', { level: 1, name: 'MetroIsJustABus' })
    expect(raiz).toContainElement(titulo)
    // RF-50: a sessão do Keycloak arrancou e, sem configuração, deixou só o aviso
    expect(await screen.findByText(/Entrar indisponível/)).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Entrar' })).not.toBeInTheDocument()
  })
})
