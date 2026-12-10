// Lista de navegação do menu lateral (#70): a única fonte das entradas do menu. Só tem páginas
// que já existem em rotas.jsx (as rotas com um ID, como /linhas/:linhaId, não entram) e as
// ações da conta (RF-50).
//
// Esconder uma entrada por papel é só conforto visual: as páginas continuam protegidas pela
// RotaProtegida e os serviços validam sempre o token e o papel (RNF-09).
import { caminhos } from './utils/caminhos.js'

/**
 * Cada grupo tem `entradas`. Uma entrada é uma página (`para`, com `papel` opcional) ou uma
 * ação da conta (`acao`: entrar, criarConta ou sair, com o `estado` da sessão em que aparece).
 * O NavLink do "/" só fica marcado como página atual no próprio "/".
 */
export const NAVEGACAO = Object.freeze([
  {
    id: 'viajar',
    titulo: 'Viajar',
    entradas: [
      { para: caminhos.inicio(), texto: 'Início' },
      { para: caminhos.linhas(), texto: 'Linhas, paragens e horários' },
      { para: caminhos.paragens(), texto: 'Pesquisar paragens' },
      { para: caminhos.perturbacoes(), texto: 'Perturbações' },
    ],
  },
  {
    id: 'bilhetes',
    titulo: 'Bilhetes',
    entradas: [
      { para: caminhos.tiposBilhete(), texto: 'Bilhetes e preços' },
      { para: caminhos.meusBilhetes(), texto: 'Os meus bilhetes', papel: 'passageiro' },
    ],
  },
  {
    // As páginas de staff entram aqui, com papel: 'staff'; sem staff o grupo não aparece.
    id: 'gestao',
    titulo: 'Gestão',
    entradas: [
      { para: caminhos.gestaoRede(), texto: 'Gestão da rede', papel: 'staff' },
      { para: caminhos.atividadeValidacao(), texto: 'Atividade de validação', papel: 'staff' },
      { para: caminhos.gestaoPerturbacoes(), texto: 'Gerir perturbações', papel: 'staff' },
      {
        para: caminhos.historicoPerturbacoes(),
        texto: 'Histórico de perturbações',
        papel: 'staff',
      },
    ],
  },
  {
    id: 'conta',
    titulo: 'Conta',
    entradas: [
      { para: caminhos.subscricoes(), texto: 'As minhas subscrições', papel: 'passageiro' },
      { para: caminhos.notificacoes(), texto: 'Notificações', papel: 'passageiro' },
      { acao: 'entrar', texto: 'Entrar', estado: 'visitante' },
      { acao: 'criarConta', texto: 'Criar conta', estado: 'visitante' },
      { acao: 'sair', texto: 'Sair', estado: 'autenticado' },
    ],
  },
])

function visivel(entrada, sessao) {
  if (entrada.estado && sessao.estado !== entrada.estado) return false
  if (entrada.papel) return sessao.estado === 'autenticado' && sessao.temPapel(entrada.papel)
  return true
}

/**
 * Os grupos e as entradas que esta sessão vê. Um grupo sem entradas não aparece.
 *
 * @param {{estado: string, temPapel: (papel: string) => boolean}} sessao a do useSessao()
 * @param {readonly object[]} [navegacao] outra lista (só nos testes)
 */
export function gruposVisiveis(sessao, navegacao = NAVEGACAO) {
  return navegacao
    .map((grupo) => ({ ...grupo, entradas: grupo.entradas.filter((e) => visivel(e, sessao)) }))
    .filter((grupo) => grupo.entradas.length > 0)
}
