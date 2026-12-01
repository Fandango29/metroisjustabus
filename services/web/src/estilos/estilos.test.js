// #70: o tema é a única fonte das cores. O jsdom não aplica CSS, por isso estes testes leem os
// ficheiros como texto e confirmam as regras que o aspeto não pode perder. Leem-se do disco (a
// pasta do projeto é a raiz do Vitest): um import de CSS, mesmo com ?raw, chega vazio aos testes.
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { cwd } from 'node:process'
import { describe, expect, it } from 'vitest'

const ler = (nome) => readFileSync(join(cwd(), 'src', 'estilos', nome), 'utf8')
const semComentarios = (css) => css.replace(/\/\*[\s\S]*?\*\//g, '')

const tema = semComentarios(ler('tema.css'))
const app = semComentarios(ler('app.css'))

// O bloco do QR é a única exceção às cores literais (sempre preto sobre branco)
const BLOCO_QR = /(^|\n)\.qr\s*\{[^}]*\}/
const appSemQR = app.replace(BLOCO_QR, '')

const COR_LITERAL = /#[0-9a-f]{3,8}\b|\b(?:rgba?|hsla?|hwb|lab|lch|oklab|oklch|color)\(|(?<![\w-])(?:white|black|red|green|blue|gray|grey|orange|yellow)(?![\w-])/i

function valorNoTema(variavel) {
  const encontrado = tema.match(new RegExp(`${variavel}\\s*:\\s*([^;]+);`))
  return encontrado?.[1].trim().toLowerCase()
}

describe('#70: tema visual', () => {
  it('os ficheiros foram lidos (um texto vazio passaria as outras verificações)', () => {
    expect(tema).toMatch(/--cor-primaria/)
    expect(app).toMatch(/\.cabecalho/)
  })

  it.each([
    ['--cor-primaria', '#0b6e55'],
    ['--cor-primaria-escura', '#08503f'],
    ['--cor-primaria-clara', '#e1f3ec'],
    ['--cor-destaque', '#f2a900'],
    ['--cor-destaque-hover', '#d99700'],
    ['--texto-sobre-destaque', '#3a2700'],
    ['--fundo', '#f4f7f6'],
    ['--superficie', '#ffffff'],
    ['--borda', '#dce6e2'],
    ['--texto', '#13201c'],
    ['--texto-secundario', '#4a5a55'],
    ['--sucesso-texto', '#0b5040'],
    ['--aviso-texto', '#8a5a00'],
    ['--aviso-fundo', '#fff4dc'],
    ['--erro-texto', '#b42318'],
    ['--erro-fundo', '#fdecea'],
    ['--raio-cartao', '10px'],
    ['--raio-controlo', '8px'],
  ])('o tema define %s = %s', (variavel, valor) => {
    expect(valorNoTema(variavel)).toBe(valor)
  })

  it('o tema só tem variáveis em :root', () => {
    expect(tema.trim()).toMatch(/^:root\s*\{[^}]*\}$/)
  })

  it('o app.css não tem cores literais fora do QR', () => {
    const linhas = appSemQR.split('\n').filter((linha) => COR_LITERAL.test(linha))
    expect(linhas).toEqual([])
  })

  it('a verificação de cores literais apanha os formatos comuns', () => {
    for (const exemplo of ['color: #fff;', 'color: #13201C;', 'background: rgb(0 0 0);', 'color: white;']) {
      expect(exemplo).toMatch(COR_LITERAL)
    }
    expect('color: var(--texto);').not.toMatch(COR_LITERAL)
    expect('white-space: nowrap;').not.toMatch(COR_LITERAL)
  })

  it('todas as variáveis usadas no app.css existem no tema', () => {
    const usadas = new Set([...app.matchAll(/var\((--[\w-]+)/g)].map(([, nome]) => nome))
    const definidas = new Set([...tema.matchAll(/(--[\w-]+)\s*:/g)].map(([, nome]) => nome))
    expect(usadas.size).toBeGreaterThan(0)
    expect([...usadas].filter((nome) => !definidas.has(nome))).toEqual([])
  })

  it('RF-26: o QR é sempre preto sobre branco, sem as cores do tema', () => {
    const qr = app.match(BLOCO_QR)?.[0]
    expect(qr).toMatch(/background:\s*#ffffff;/i)
    expect(qr).not.toMatch(/var\(--(?:cor|texto|fundo|superficie)/)
  })

  it('o código do bilhete é monoespaçado e parte-se em linhas', () => {
    const codigo = app.match(/\.codigo-bilhete\s*\{[^}]*\}/)?.[0]
    expect(codigo).toMatch(/font-family:[^;]*monospace/)
    expect(codigo).toMatch(/word-break:\s*break-all/)
  })

  it('menu lateral: até 85% da largura e animação curta, desligada com prefers-reduced-motion', () => {
    const painel = app.match(/\.menu-lateral\s*\{[^}]*\}/)?.[0]
    expect(painel).toMatch(/max-width:\s*85vw/)
    expect(painel).toMatch(/transition:[^;]*var\(--duracao-menu\)/)
    expect(parseInt(valorNoTema('--duracao-menu'), 10)).toBeLessThanOrEqual(200)
    expect(valorNoTema('--duracao-menu')).toMatch(/^\d+ms$/)

    const reduzido = app.match(/@media \(prefers-reduced-motion: reduce\)\s*\{[\s\S]*?\}\s*\}/)?.[0]
    expect(reduzido).toMatch(/\.menu-lateral,\s*\.menu-lateral::backdrop\s*\{\s*transition:\s*none;/)
  })

  it('o fundo do menu aberto usa a variável do tema', () => {
    expect(app).toMatch(/\.menu-lateral::backdrop\s*\{[^}]*background:\s*var\(--fundo-sobreposicao\)/)
  })

  it('os tipos de bilhete estão numa grelha que passa a 1 coluna num ecrã estreito', () => {
    const grelha = app.match(/\.lista-cartoes\s*\{[^}]*\}/)?.[0]
    expect(grelha).toMatch(/display:\s*grid/)
    expect(grelha).toMatch(/minmax\(min\(100%,/)
  })
})
