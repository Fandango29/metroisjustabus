// Contexto da sessão (RF-50), separado do ProvedorSessao para o hook não ficar num ficheiro de
// componentes (o Fast Refresh do Vite só recarrega ficheiros que exportam só componentes).
import { createContext, useContext } from 'react'

export const ContextoSessao = createContext(null)

/**
 * Estado da sessão para os componentes: {estado, nome, papeis, motivo?, temPapel(papel),
 * entrar(destino?), criarConta(), sair()}. Os estados estão em sessaoKeycloak.js.
 *
 * Esconder um botão não é segurança: os serviços validam sempre o token e o papel (RNF-09).
 */
export function useSessao() {
  const sessao = useContext(ContextoSessao)
  if (!sessao) throw new Error('useSessao só funciona dentro do ProvedorSessao')
  return sessao
}
