// #70: lista de navegação do menu lateral. Funções puras: a sessão é um objeto simples.
import { describe, expect, it } from 'vitest'
import { createRoutesFromChildren, matchRoutes } from 'react-router'
import { NAVEGACAO, gruposVisiveis } from './navegacao.js'
import RotasApp from './rotas.jsx'

const sessao = (estado, papeis = []) => ({ estado, temPapel: (papel) => papeis.includes(papel) })

/** {grupo: [textos]} do que a sessão vê, para comparar de uma vez. */
const resumo = (s) =>
  Object.fromEntries(gruposVisiveis(s).map(({ titulo, entradas }) => [titulo, entradas.map(({ texto }) => texto)]))

const VIAJAR = ['Início', 'Linhas, paragens e horários', 'Pesquisar paragens','Perturbações']
const GESTAO = ['Gestão da rede', 'Atividade de validação', 'Gerir perturbações', 'Histórico de perturbações']

describe('#70: grupos e entradas do menu por sessão', () => {
  it('visitante: Viajar, Bilhetes sem "Os meus bilhetes", e Conta com Entrar e Criar conta', () => {
    expect(resumo(sessao('visitante'))).toEqual({
      Viajar: VIAJAR,
      Bilhetes: ['Bilhetes e preços'],
      Conta: ['Entrar', 'Criar conta'],
    })
  })

  it('passageiro: "Os meus bilhetes" e Sair', () => {
    expect(resumo(sessao('autenticado', ['passageiro']))).toEqual({
      Viajar: VIAJAR,
      Bilhetes: ['Bilhetes e preços', 'Os meus bilhetes'],
      Conta: ['As minhas subscrições', 'Notificações', 'Sair'],
    })
  })

  it('só staff: sem "Os meus bilhetes", com a Gestão', () => {
    expect(resumo(sessao('autenticado', ['staff']))).toEqual({
      Viajar: VIAJAR,
      Bilhetes: ['Bilhetes e preços'],
      Gestão: GESTAO,
      Conta: ['Sair'],
    })
  })

  it('staff que também é passageiro: "Os meus bilhetes" e a Gestão', () => {
    expect(resumo(sessao('autenticado', ['passageiro', 'staff']))).toEqual({
      Viajar: VIAJAR,
      Bilhetes: ['Bilhetes e preços', 'Os meus bilhetes'],
      Gestão: GESTAO,
      Conta: ['As minhas subscrições', 'Notificações', 'Sair'],
    })
  })

  it('o papel sem sessão autenticada não conta (p. ex. a sair)', () => {
    expect(resumo(sessao('a_sair', ['passageiro'])).Bilhetes).toEqual(['Bilhetes e preços'])
  })

  it.each(['a_verificar', 'a_sair', 'indisponivel'])(
    '%s: sem o grupo Conta (o cabeçalho mostra o aviso)',
    (estado) => {
      expect(resumo(sessao(estado))).toEqual({ Viajar: VIAJAR, Bilhetes: ['Bilhetes e preços'] })
    },
  )

  it('um grupo sem entradas para o papel atual não aparece; com entradas, aparece', () => {
    const lista = [
      { id: 'gestao', titulo: 'Gestão', entradas: [{ para: '/x', texto: 'X', papel: 'staff' }] },
    ]

    expect(gruposVisiveis(sessao('autenticado', ['passageiro']), lista)).toEqual([])
    expect(gruposVisiveis(sessao('autenticado', ['staff']), lista)).toHaveLength(1)
  })

  it('os grupos aparecem pela ordem Viajar, Bilhetes, Gestão, Conta', () => {
    expect(NAVEGACAO.map(({ titulo }) => titulo)).toEqual(['Viajar', 'Bilhetes', 'Gestão', 'Conta'])
  })
})

describe('#70: o menu só tem páginas que existem', () => {
  const rotas = createRoutesFromChildren(RotasApp().props.children)
  const paginas = NAVEGACAO.flatMap(({ entradas }) => entradas).filter(({ para }) => para)

  it.each(paginas.map(({ para, texto }) => [texto, para]))(
    '"%s" (%s) é uma rota do router, e não a "Página não encontrada"',
    (_texto, para) => {
      const encontradas = matchRoutes(rotas, para)
      expect(encontradas).not.toBeNull()
      expect(encontradas.at(-1).route.path).not.toBe('*')
    },
  )

  it('nenhuma entrada tem um parâmetro de rota por preencher', () => {
    expect(paginas.filter(({ para }) => para.includes(':'))).toEqual([])
  })

  it('a verificação das rotas apanha um caminho que não existe', () => {
    expect(matchRoutes(rotas, '/horarios').at(-1).route.path).toBe('*')
  })

  it('cada ação da conta é uma das da sessão', () => {
    const acoes = NAVEGACAO.flatMap(({ entradas }) => entradas)
      .filter(({ acao }) => acao)
      .map(({ acao }) => acao)
    expect(acoes).toEqual(['entrar', 'criarConta', 'sair'])
  })
})
