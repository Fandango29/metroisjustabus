// Zona da conta no cabeçalho (RF-50): "Entrar" e "Criar conta" para o visitante; o nome e
// "Sair" com sessão. O nome vem do token e entra como texto (nunca como HTML).
import { useSessao } from '../autenticacao/contexto.js'

export default function Conta() {
  const sessao = useSessao()

  if (sessao.estado === 'autenticado') {
    return (
      <div className="conta" role="group" aria-label="Conta">
        <span className="conta-nome">
          <span className="so-leitor">Sessão iniciada como </span>
          {sessao.nome}
        </span>
        <button type="button" className="botao botao-secundario" onClick={() => sessao.sair()}>
          Sair
        </button>
      </div>
    )
  }

  if (sessao.estado === 'visitante') {
    return (
      <div className="conta" role="group" aria-label="Conta">
        <button type="button" className="botao" onClick={() => sessao.entrar()}>
          Entrar
        </button>
        <button type="button" className="botao botao-secundario" onClick={() => sessao.criarConta()}>
          Criar conta
        </button>
      </div>
    )
  }

  let aviso = 'A verificar a sessão…'
  if (sessao.estado === 'a_sair') aviso = 'A sair…'
  if (sessao.estado === 'indisponivel') {
    aviso = sessao.motivo === 'https' ? 'Entrar indisponível (é preciso HTTPS)' : 'Entrar indisponível'
  }
  return (
    <div className="conta" role="group" aria-label="Conta">
      <span className="conta-aviso">{aviso}</span>
    </div>
  )
}
