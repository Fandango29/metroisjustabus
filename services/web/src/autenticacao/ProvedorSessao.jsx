// Dá a sessão (RF-50) a toda a app. A sessão vem de fora (main.jsx cria a do Keycloak; os
// testes passam uma simulada); sem nenhuma, o login fica indisponível e as páginas públicas
// funcionam como antes (A-22).
import { useEffect, useMemo, useSyncExternalStore } from 'react'
import { ContextoSessao } from './contexto.js'

const SEM_LOGIN = Object.freeze({
  estado: 'indisponivel',
  motivo: 'configuracao',
  nome: null,
  papeis: Object.freeze([]),
})

const SESSAO_INDISPONIVEL = Object.freeze({
  iniciar() {},
  obterEstado: () => SEM_LOGIN,
  subscrever: () => () => {},
  entrar() {},
  criarConta() {},
  sair() {},
})

export default function ProvedorSessao({ sessao = SESSAO_INDISPONIVEL, children }) {
  const estado = useSyncExternalStore(sessao.subscrever, sessao.obterEstado)

  useEffect(() => {
    sessao.iniciar()
  }, [sessao])

  const valor = useMemo(
    () => ({
      ...estado,
      temPapel: (papel) => estado.papeis.includes(papel),
      entrar: (destino) => sessao.entrar(destino),
      criarConta: () => sessao.criarConta(),
      sair: () => sessao.sair(),
    }),
    [estado, sessao],
  )

  return <ContextoSessao value={valor}>{children}</ContextoSessao>
}
