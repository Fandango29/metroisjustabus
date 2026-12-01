import { describe, expect, it, vi } from 'vitest'
import { screen, waitFor, within } from '@testing-library/react'
import {
  criado,
  emSequencia,
  falha,
  ok,
  pendente,
  semRede,
  simularApi,
} from '../testes/api.js'
import { BILHETE_COMPRADO, TIPOS_BILHETE } from '../testes/dados.js'
import { renderNaRota } from '../testes/render.jsx'
import { passageiro, sessaoFalsa, soStaff } from '../testes/sessao.js'

const TIPOS = '/api/bilhetes/tipos-bilhete'
const COMPRA = '/api/bilhetes/bilhetes'
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/

const compras = (api) => api.pedidos.filter(({ metodo }) => metodo === 'POST')
const chaves = (api) => compras(api).map(({ cabecalhos }) => cabecalhos['Idempotency-Key'])
const botaoConfirmar = () => screen.findByRole('button', { name: /^Confirmar compra/ })

function abrir(respostaCompra, { caminho = '/bilhetes/comprar?tipo=SIMPLES', sessao } = {}) {
  const api = simularApi({ [TIPOS]: ok(TIPOS_BILHETE), [COMPRA]: respostaCompra })
  const resultado = renderNaRota(caminho, { sessao: sessao ?? passageiro() })
  return { api, ...resultado }
}

describe('RF-22: comprar um bilhete', () => {
  it('escolhido o tipo, mostra o resumo e confirma pelo preço', async () => {
    abrir(criado(BILHETE_COMPRADO))

    expect(await screen.findByRole('radio', { name: /Bilhete simples/ })).toBeChecked()
    expect(screen.getByRole('heading', { level: 2, name: 'Resumo' })).toBeVisible()
    expect(screen.getByText('1 hora, a contar da compra')).toBeVisible()
    expect((await botaoConfirmar()).textContent.replace(/\s/g, ' ')).toBe(
      'Confirmar compra (1,50 €)',
    )
  })

  it('compra: 201 mostra "Bilhete comprado" e a ligação para o bilhete', async () => {
    const { api, utilizador } = abrir(criado(BILHETE_COMPRADO))

    await utilizador.click(await botaoConfirmar())

    const resultado = await screen.findByRole('status', { name: 'Bilhete comprado' })
    expect(resultado).toHaveFocus()
    expect(within(resultado).getByText('Bilhete simples')).toBeVisible()
    expect(within(resultado).getByText('Emitido (ainda não usado)')).toBeVisible()
    expect(within(resultado).getByText(/1,50/)).toBeVisible()
    expect(within(resultado).getByRole('link', { name: 'Ver o bilhete e o código' })).toHaveAttribute(
      'href',
      '/meus-bilhetes/7',
    )

    const [compra] = compras(api)
    expect(compra.url).toBe(COMPRA)
    // A-10: a Web App nunca pede a falha simulada do pagamento
    expect(compra.corpo).toEqual({ tipo_id: 'SIMPLES' })
    expect(compra.cabecalhos.Authorization).toBe('Bearer token-da-ana')
    expect(compra.cabecalhos['Idempotency-Key']).toMatch(UUID)
    // O código não aparece na página da compra
    expect(document.body).not.toHaveTextContent(BILHETE_COMPRADO.codigo)
  })

  it('mudar de tipo muda o resumo e o endereço (sem o código, só o tipo)', async () => {
    const { utilizador } = abrir(criado(BILHETE_COMPRADO))

    await utilizador.click(await screen.findByRole('radio', { name: /Passe mensal/ }))

    expect(screen.getByRole('radio', { name: /Passe mensal/ })).toBeChecked()
    expect((await botaoConfirmar()).textContent).toMatch(/40,00/)
    expect(screen.getByText('Até ao fim do mês civil, a contar da 1.ª validação')).toBeVisible()
  })

  it('sem tipo escolhido, pede para escolher e não mostra o botão', async () => {
    abrir(criado(BILHETE_COMPRADO), { caminho: '/bilhetes/comprar' })

    expect(await screen.findByText('Escolha um tipo de bilhete.')).toBeVisible()
    expect(screen.queryByRole('button', { name: /Confirmar compra/ })).not.toBeInTheDocument()
  })

  it('um tipo que já não está à venda (fora da lista) não se compra', async () => {
    const { api } = abrir(criado(BILHETE_COMPRADO), { caminho: '/bilhetes/comprar?tipo=ANTIGO' })

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'O tipo de bilhete escolhido não existe ou já não está à venda',
    )
    expect(screen.queryByRole('button', { name: /Confirmar compra/ })).not.toBeInTheDocument()
    expect(compras(api)).toHaveLength(0)
  })

  it('o botão fica desativado enquanto o pedido corre e um segundo clique não compra outra vez', async () => {
    const resposta = pendente()
    const { api, utilizador } = abrir(resposta)

    const botao = await botaoConfirmar()
    await utilizador.click(botao)

    const aComprar = screen.getByRole('button', { name: 'A comprar…' })
    expect(aComprar).toBeDisabled()
    expect(aComprar).toHaveAttribute('aria-busy', 'true')
    expect(screen.getByRole('radio', { name: /Passe mensal/ })).toBeDisabled()
    await utilizador.dblClick(aComprar)
    expect(compras(api)).toHaveLength(1)

    resposta.responder(criado(BILHETE_COMPRADO))
    expect(await screen.findByRole('status', { name: 'Bilhete comprado' })).toBeVisible()
    expect(compras(api)).toHaveLength(1)
  })

  it('um duplo clique rápido faz um só pedido', async () => {
    const { api, utilizador } = abrir(criado(BILHETE_COMPRADO))

    await utilizador.dblClick(await botaoConfirmar())

    await screen.findByRole('status', { name: 'Bilhete comprado' })
    expect(compras(api)).toHaveLength(1)
  })
})

describe('RF-23: chave de idempotência por tentativa de compra', () => {
  it('depois de uma falha de rede, "Tentar de novo" usa o mesmo Idempotency-Key', async () => {
    const { api, utilizador } = abrir(emSequencia(semRede(), criado(BILHETE_COMPRADO)))

    await utilizador.click(await botaoConfirmar())

    const alerta = await screen.findByRole('alert')
    expect(alerta).toHaveTextContent('Não foi possível confirmar a compra')
    expect(alerta).toHaveTextContent('não é comprado um segundo bilhete')
    // #70: sem resposta é um aviso (a compra pode ter sido feita), com as cores de aviso
    expect(alerta).toHaveClass('estado', 'estado-aviso')
    await utilizador.click(screen.getByRole('button', { name: 'Tentar de novo' }))

    expect(await screen.findByRole('status', { name: 'Bilhete comprado' })).toBeVisible()
    const [primeira, segunda] = chaves(api)
    expect(primeira).toMatch(UUID)
    expect(segunda).toBe(primeira)
  })

  it('depois de um erro do servidor, também repete com a mesma chave (o pedido pode ter chegado)', async () => {
    const { api, utilizador } = abrir(emSequencia(falha(500), ok(BILHETE_COMPRADO)))

    await utilizador.click(await botaoConfirmar())
    await utilizador.click(await screen.findByRole('button', { name: 'Tentar de novo' }))

    expect(
      await screen.findByRole('status', { name: 'Esta compra já tinha sido feita' }),
    ).toBeVisible()
    expect(new Set(chaves(api)).size).toBe(1)
  })

  it('200 (a mesma chave já tinha comprado): é o mesmo bilhete, sem cobrar outra vez', async () => {
    const { utilizador } = abrir(ok(BILHETE_COMPRADO))

    await utilizador.click(await botaoConfirmar())

    const resultado = await screen.findByRole('status', { name: 'Esta compra já tinha sido feita' })
    expect(resultado).toHaveTextContent('não foi comprado outro bilhete nem cobrado outra vez')
    expect(within(resultado).getByRole('link', { name: 'Ver o bilhete e o código' })).toHaveAttribute(
      'href',
      '/meus-bilhetes/7',
    )
  })

  it('"Comprar outro bilhete" é uma compra nova, com chave nova', async () => {
    const { api, utilizador } = abrir(criado(BILHETE_COMPRADO))

    await utilizador.click(await botaoConfirmar())
    await utilizador.click(await screen.findByRole('button', { name: 'Comprar outro bilhete' }))
    await utilizador.click(await botaoConfirmar())
    await screen.findByRole('status', { name: 'Bilhete comprado' })

    const [primeira, segunda] = chaves(api)
    expect(primeira).toMatch(UUID)
    expect(segunda).toMatch(UUID)
    expect(segunda).not.toBe(primeira)
  })

  it('mudar de tipo depois de uma falha de rede começa uma compra nova, com chave nova', async () => {
    const { api, utilizador } = abrir(emSequencia(semRede(), criado(BILHETE_COMPRADO)))

    await utilizador.click(await botaoConfirmar())
    await screen.findByRole('button', { name: 'Tentar de novo' })
    await utilizador.click(screen.getByRole('radio', { name: /Passe diário/ }))
    await utilizador.click(await botaoConfirmar())
    await screen.findByRole('status', { name: 'Bilhete comprado' })

    const [primeira, segunda] = chaves(api)
    expect(segunda).not.toBe(primeira)
    expect(compras(api)[1].corpo).toEqual({ tipo_id: 'DIARIO' })
  })

  it('a chave fica só em memória: nem no storage nem no endereço', async () => {
    const { api, utilizador } = abrir(emSequencia(semRede(), criado(BILHETE_COMPRADO)))

    await utilizador.click(await botaoConfirmar())
    await screen.findByRole('button', { name: 'Tentar de novo' })

    const [chave] = chaves(api)
    expect(localStorage.length).toBe(0)
    expect(sessionStorage.length).toBe(0)
    for (const url of api.urls()) expect(url).not.toContain(chave)
    expect(window.location.href).not.toContain(chave)
  })

  it('cada tentativa usa o crypto.randomUUID', async () => {
    const randomUUID = vi.spyOn(crypto, 'randomUUID')
    const { utilizador } = abrir(criado(BILHETE_COMPRADO))

    await utilizador.click(await botaoConfirmar())
    await screen.findByRole('status', { name: 'Bilhete comprado' })

    expect(randomUUID).toHaveBeenCalledOnce()
    randomUUID.mockRestore()
  })
})

describe('RF-22: erros da compra, sem detalhes técnicos', () => {
  it('402: o pagamento foi recusado; pode tentar de novo, com chave nova', async () => {
    const { api, utilizador } = abrir(
      emSequencia(falha(402, { detail: 'Pagamento recusado: o bilhete não foi emitido' }), criado(BILHETE_COMPRADO)),
    )

    await utilizador.click(await botaoConfirmar())

    const alerta = await screen.findByRole('alert')
    expect(alerta).toHaveTextContent(
      'O pagamento foi recusado e o bilhete não foi emitido. Pode tentar de novo.',
    )
    expect(alerta).toHaveFocus()
    expect(alerta).toHaveClass('estado', 'estado-erro')
    expect(alerta).not.toHaveTextContent('402')
    await utilizador.click(await botaoConfirmar())
    await screen.findByRole('status', { name: 'Bilhete comprado' })
    const [primeira, segunda] = chaves(api)
    expect(segunda).not.toBe(primeira)
  })

  it('409: tipo desativado ou pedido já usado; a lista de tipos é recarregada', async () => {
    const api = simularApi({
      [TIPOS]: emSequencia(ok(TIPOS_BILHETE), ok(TIPOS_BILHETE.slice(1))),
      [COMPRA]: falha(409, { detail: 'Este tipo de bilhete já não está à venda' }),
    })
    const { utilizador } = renderNaRota('/bilhetes/comprar?tipo=SIMPLES', { sessao: passageiro() })

    await utilizador.click(await botaoConfirmar())

    // Depois de a lista ser recarregada, o tipo desativado já não aparece e o aviso fica
    await waitFor(() =>
      expect(screen.queryByRole('radio', { name: /Bilhete simples/ })).not.toBeInTheDocument(),
    )
    const alerta = screen.getByRole('alert')
    expect(alerta).toHaveTextContent(
      'este tipo de bilhete já não está à venda, ou este pedido já tinha sido usado noutra compra',
    )
    expect(document.body).not.toHaveTextContent('409')
    expect(screen.queryByRole('button', { name: /Confirmar compra/ })).not.toBeInTheDocument()
    expect(api.urls().filter((url) => url === TIPOS)).toHaveLength(2)
  })

  it('404: o tipo não existe', async () => {
    const { utilizador } = abrir(falha(404, { detail: 'Tipo de bilhete não encontrado' }))

    await utilizador.click(await botaoConfirmar())

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Este tipo de bilhete não existe ou já não está à venda.',
    )
    expect(screen.getByRole('button', { name: /^Confirmar compra/ })).toBeEnabled()
  })

  it('um 422 não mostra a mensagem técnica do serviço', async () => {
    const { utilizador } = abrir(falha(422, { detail: [{ msg: 'field required' }] }))

    await utilizador.click(await botaoConfirmar())

    const alerta = await screen.findByRole('alert')
    expect(alerta).toHaveTextContent('O pedido não é válido.')
    expect(alerta).not.toHaveTextContent('field required')
  })

  it('a sessão terminou a meio: pede para entrar', async () => {
    const { utilizador } = abrir(falha(401))

    await utilizador.click(await botaoConfirmar())

    expect(await screen.findByRole('alert')).toHaveTextContent('A sessão terminou')
  })

  it('com o Bilhetes em baixo ao abrir, mostra o erro e deixa tentar de novo', async () => {
    simularApi({ [TIPOS]: falha(502) })
    renderNaRota('/bilhetes/comprar?tipo=SIMPLES', { sessao: passageiro() })

    expect(await screen.findByRole('alert')).toHaveTextContent('Não foi possível obter a informação')
    expect(screen.getByRole('button', { name: 'Tentar de novo' })).toBeVisible()
  })
})

describe('RF-51: só o passageiro compra', () => {
  it('sem sessão, leva ao login e volta à compra do mesmo tipo', () => {
    const sessao = sessaoFalsa()
    const api = simularApi({})
    renderNaRota('/bilhetes/comprar?tipo=SIMPLES', { sessao })

    expect(sessao.entrar).toHaveBeenCalledWith(
      `${window.location.origin}/bilhetes/comprar?tipo=SIMPLES`,
    )
    expect(api.fetch).not.toHaveBeenCalled()
  })

  it('uma conta só de staff vê "Sem permissão" e não faz pedidos', () => {
    const api = simularApi({})
    renderNaRota('/bilhetes/comprar?tipo=SIMPLES', { sessao: soStaff() })

    expect(screen.getByRole('heading', { level: 1, name: 'Sem permissão' })).toBeVisible()
    expect(api.fetch).not.toHaveBeenCalled()
  })
})
