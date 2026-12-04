// Frases para os erros dos pedidos de escrita (#94). Nunca se mostram detalhes técnicos.
export function mensagemDeErro(erro) {
  switch (erro?.tipo) {
    case 'invalido':
      return erro.mensagem ? `${erro.mensagem}.` : 'Os dados não são válidos.'
    case 'conflito':
      return erro.mensagem ? `${erro.mensagem}.` : 'O pedido choca com o estado atual. Atualize a página.'
    case 'nao_autenticado':
      return 'A sessão terminou. Use "Entrar" para continuar.'
    case 'sem_permissao':
      return 'A sua conta não tem permissão para esta operação.'
    case 'nao_encontrado':
      return 'Já não existe.'
    case 'tempo':
    case 'rede':
      return 'Sem ligação ao servidor. Tente de novo dentro de instantes.'
    default:
      return 'Não foi possível concluir a operação. Tente de novo dentro de instantes.'
  }
}
