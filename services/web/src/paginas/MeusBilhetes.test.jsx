import { describe, expect, it } from 'vitest'
import { screen, within } from '@testing-library/react'
import { criado, falha, ok, simularApi } from '../testes/api.js'
import { BILHETE_COMPRADO, MEUS_BILHETES, TIPOS_BILHETE } from '../testes/dados.js'
import { renderNaRota } from '../testes/render.jsx'
import { passageiro, sessaoFalsa, soStaff } from '../testes/sessao.js'

const MEUS = '/api/bilhetes/bilhetes/meus'
const cartao = (nome) => screen.getByRole('article', { name: nome })
const normalizar = (texto) => texto.replace(/\s+/g, ' ')

describe('RF-24, RF-25: os meus bilhetes', () => {
  it('mostra cada bilhete pela ordem do serviço, com o estado, as viagens, a validade e o preço', async () => {
    const api = simularApi({ [MEUS]: ok(MEUS_BILHETES) })
    renderNaRota('/meus-bilhetes', { sessao: passageiro() })

    const titulos = await screen.findAllByRole('heading', { level: 2 })
    expect(titulos.map((titulo) => titulo.textContent)).toEqual([
      'Passe mensal',
      'Cartão de 10 viagens',
      'Bilhete simples',
      'Passe diário',
    ])

    // Passe por validar: emitido, viagens ilimitadas, a validade começa na 1.ª validação
    const mensal = within(cartao('Passe mensal'))
    expect(mensal.getByText('Emitido (ainda não usado)')).toBeVisible()
    expect(mensal.getByText('Viagens ilimitadas')).toBeVisible()
    expect(mensal.getByText('A partir da 1.ª validação')).toBeVisible()
    expect(normalizar(mensal.getByText(/€/).textContent)).toBe('40,00 €')

    // Verão (+01:00): a hora é a de Lisboa, lida do texto, não a de UTC nem a do browser
    const dez = within(cartao('Cartão de 10 viagens'))
    expect(dez.getByText('Ativo')).toBeVisible()
    expect(dez.getByText('7 viagens')).toBeVisible()
    expect(dez.getByText('De 01/07/2026, 08:05 até 31/07/2026, 08:05')).toBeVisible()

    // Inverno, a passar a meia-noite
    const simples = within(cartao('Bilhete simples'))
    expect(simples.getByText('Esgotado')).toBeVisible()
    expect(simples.getByText('0 viagens')).toBeVisible()
    expect(simples.getByText('De 01/12/2026, 23:30 até 02/12/2026, 00:30')).toBeVisible()

    const diario = within(cartao('Passe diário'))
    expect(diario.getByText('Expirado')).toBeVisible()
    expect(diario.getByText('De 20/11/2026, 09:00 até 21/11/2026, 09:00')).toBeVisible()

    expect(api.pedidos[0].cabecalhos.Authorization).toBe('Bearer token-da-ana')
  })

  it('o estado lê-se pelo texto; o símbolo é só reforço e fica escondido do leitor de ecrã', async () => {
    simularApi({ [MEUS]: ok(MEUS_BILHETES) })
    renderNaRota('/meus-bilhetes', { sessao: passageiro() })

    const etiqueta = within(await screen.findByRole('article', { name: 'Bilhete simples' })).getByText(
      'Esgotado',
    )
    expect(etiqueta).toHaveClass('etiqueta', 'etiqueta-bilhete-esgotado')
    expect(etiqueta.querySelector('[aria-hidden="true"]')).toHaveTextContent('⊘')
  })

  it('um estado desconhecido diz que é desconhecido', async () => {
    simularApi({ [MEUS]: ok([{ ...MEUS_BILHETES[1], estado: 'outro' }]) })
    renderNaRota('/meus-bilhetes', { sessao: passageiro() })

    expect(await screen.findByText('Estado desconhecido')).toBeVisible()
  })

  it('a lista não mostra o código; cada bilhete liga ao seu detalhe pelo ID', async () => {
    simularApi({ [MEUS]: ok(MEUS_BILHETES) })
    renderNaRota('/meus-bilhetes', { sessao: passageiro() })

    const ligacao = await screen.findByRole('link', {
      name: 'Ver o bilhete e o código: Cartão de 10 viagens',
    })
    expect(ligacao).toHaveAttribute('href', '/meus-bilhetes/11')
    for (const { codigo } of MEUS_BILHETES) {
      expect(document.body).not.toHaveTextContent(codigo)
      expect(document.body.innerHTML).not.toContain(codigo)
    }
  })

  it('sem bilhetes, diz que ainda não tem e liga à compra', async () => {
    simularApi({ [MEUS]: ok([]) })
    renderNaRota('/meus-bilhetes', { sessao: passageiro() })

    expect(await screen.findByText('Ainda não tem bilhetes.')).toBeVisible()
    expect(screen.getByRole('link', { name: 'Comprar um bilhete' })).toHaveAttribute(
      'href',
      '/bilhetes',
    )
  })

  it('com o Bilhetes em baixo, mostra o erro sem detalhes e deixa tentar de novo', async () => {
    simularApi({ [MEUS]: falha(503, { detail: 'Autenticação indisponível' }) })
    renderNaRota('/meus-bilhetes', { sessao: passageiro() })

    const alerta = await screen.findByRole('alert')
    expect(alerta).toHaveTextContent('Não foi possível obter a informação')
    expect(alerta).not.toHaveTextContent('503')
    expect(alerta).not.toHaveTextContent('Autenticação indisponível')
  })

  it('o serviço recusa o papel (403): diz que a conta não tem permissão', async () => {
    simularApi({ [MEUS]: falha(403) })
    renderNaRota('/meus-bilhetes', { sessao: passageiro() })

    expect(await screen.findByRole('alert')).toHaveTextContent('não tem permissão')
  })
})

describe('RF-24 a RF-26: o detalhe de um bilhete, com o código', () => {
  const DETALHE = { ...MEUS_BILHETES[1] }

  it('mostra os dados, o código em texto e o QR', async () => {
    const api = simularApi({ '/api/bilhetes/bilhetes/11': ok(DETALHE) })
    renderNaRota('/meus-bilhetes/11', { sessao: passageiro() })

    expect(await screen.findByRole('heading', { level: 1, name: 'Cartão de 10 viagens' })).toBeVisible()
    expect(screen.getByText('Ativo')).toBeVisible()
    expect(screen.getByText('7 viagens')).toBeVisible()
    expect(screen.getByRole('heading', { level: 2, name: 'Código do bilhete' })).toBeVisible()
    expect(screen.getByText(DETALHE.codigo)).toBeVisible()
    const qr = screen.getByRole('img', { name: 'Código QR do bilhete' })
    expect(qr.tagName.toLowerCase()).toBe('svg')
    expect(qr.querySelector('path').getAttribute('d')).toMatch(/^M\d+ \d+h1v1h-1z/)
    // Desenhado pelo React: sem imagens nem data URLs
    expect(document.querySelector('main img, main image, main foreignObject')).toBeNull()
    expect(document.body.innerHTML).not.toContain('data:')
    expect(api.urls()).toEqual(['/api/bilhetes/bilhetes/11'])
  })

  it('o título da página não leva o código', async () => {
    simularApi({ '/api/bilhetes/bilhetes/11': ok(DETALHE) })
    renderNaRota('/meus-bilhetes/11', { sessao: passageiro() })

    await screen.findByText(DETALHE.codigo)
    expect(document.title).not.toContain(DETALHE.codigo)
    for (const titulo of document.querySelectorAll('title')) {
      expect(titulo.textContent).not.toContain(DETALHE.codigo)
    }
  })

  it('o código entra como texto, nunca como HTML', async () => {
    simularApi({ '/api/bilhetes/bilhetes/11': ok({ ...DETALHE, codigo: '<img src=x>' }) })
    renderNaRota('/meus-bilhetes/11', { sessao: passageiro() })

    expect(await screen.findByText('<img src=x>')).toBeVisible()
    expect(document.querySelector('main img')).toBeNull()
  })

  it('um bilhete que não existe ou é de outro passageiro: 404 sem revelar qual', async () => {
    simularApi({ '/api/bilhetes/bilhetes/99': falha(404, { detail: 'Bilhete não encontrado' }) })
    renderNaRota('/meus-bilhetes/99', { sessao: passageiro() })

    const alerta = await screen.findByRole('alert')
    expect(alerta).toHaveTextContent('Este bilhete não existe ou não está na sua conta.')
    expect(within(alerta).getByRole('link', { name: 'Voltar aos meus bilhetes' })).toHaveAttribute(
      'href',
      '/meus-bilhetes',
    )
  })

  it('um ID com caracteres especiais vai num só segmento', async () => {
    const api = simularApi({ '/api/bilhetes/bilhetes/..%2Fmeus': falha(404) })
    renderNaRota('/meus-bilhetes/..%2Fmeus', { sessao: passageiro() })

    await screen.findByRole('alert')
    expect(api.urls()).toEqual(['/api/bilhetes/bilhetes/..%2Fmeus'])
  })
})

describe('RF-26: o código nunca vai para URLs nem para o storage', () => {
  it('depois da compra, da lista e do detalhe, nenhum URL nem o storage o tem', async () => {
    const api = simularApi({
      '/api/bilhetes/tipos-bilhete': ok(TIPOS_BILHETE),
      '/api/bilhetes/bilhetes': criado(BILHETE_COMPRADO),
      [MEUS]: ok([{ ...BILHETE_COMPRADO, tipo_nome: 'Bilhete simples' }, ...MEUS_BILHETES]),
      '/api/bilhetes/bilhetes/7': ok({ ...BILHETE_COMPRADO, tipo_nome: 'Bilhete simples' }),
    })
    const { utilizador } = renderNaRota('/bilhetes/comprar?tipo=SIMPLES', { sessao: passageiro() })

    await utilizador.click(await screen.findByRole('button', { name: /^Confirmar compra/ }))
    const resultado = await screen.findByRole('status', { name: 'Bilhete comprado' })
    await utilizador.click(within(resultado).getByRole('link', { name: 'Os meus bilhetes' }))
    await screen.findByRole('heading', { level: 1, name: 'Os meus bilhetes' })
    // O bilhete comprado é o primeiro da lista (o mais recente); há outro simples mais abaixo
    const [doComprado] = await screen.findAllByRole('link', {
      name: 'Ver o bilhete e o código: Bilhete simples',
    })
    expect(doComprado).toHaveAttribute('href', '/meus-bilhetes/7')
    await utilizador.click(doComprado)
    expect(await screen.findByText(BILHETE_COMPRADO.codigo)).toBeVisible()

    const codigos = [BILHETE_COMPRADO, ...MEUS_BILHETES].map(({ codigo }) => codigo)
    const urls = api.urls()
    expect(urls).toEqual([
      '/api/bilhetes/tipos-bilhete',
      '/api/bilhetes/bilhetes',
      MEUS,
      '/api/bilhetes/bilhetes/7',
    ])
    const ligacoes = [...document.querySelectorAll('a[href]')].map((a) => a.getAttribute('href'))
    for (const codigo of codigos) {
      for (const texto of [...urls, ...ligacoes, window.location.href, document.title]) {
        expect(texto).not.toContain(codigo)
      }
      for (const { cabecalhos } of api.pedidos) {
        expect(JSON.stringify(cabecalhos)).not.toContain(codigo)
      }
    }
    expect(localStorage.length).toBe(0)
    expect(sessionStorage.length).toBe(0)
  })
})

describe('RF-51: os meus bilhetes só para o passageiro', () => {
  it.each(['/meus-bilhetes', '/meus-bilhetes/7'])('%s sem sessão leva ao login', (caminho) => {
    const sessao = sessaoFalsa()
    const api = simularApi({})
    renderNaRota(caminho, { sessao })

    expect(sessao.entrar).toHaveBeenCalledWith(`${window.location.origin}${caminho}`)
    expect(api.fetch).not.toHaveBeenCalled()
  })

  it.each(['/meus-bilhetes', '/meus-bilhetes/7'])('%s só com staff: "Sem permissão"', (caminho) => {
    const api = simularApi({})
    renderNaRota(caminho, { sessao: soStaff() })

    expect(screen.getByRole('heading', { level: 1, name: 'Sem permissão' })).toBeVisible()
    expect(api.fetch).not.toHaveBeenCalled()
  })
})
