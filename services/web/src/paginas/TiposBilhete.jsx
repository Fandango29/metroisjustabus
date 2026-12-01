// RF-20: os tipos de bilhete à venda, para qualquer visitante (sem conta). O nome e as
// condições são texto do staff: entram sempre como texto, nunca como HTML.
import { useCallback } from 'react'
import { Link } from 'react-router'
import { obterTiposBilhete } from '../api/bilhetes.js'
import { useSessao } from '../autenticacao/contexto.js'
import { ResultadoPedido } from '../componentes/Estados.jsx'
import { usePedido } from '../hooks/usePedido.js'
import { precoEmEuros, textoValidade, textoViagens } from '../utils/bilhetes.js'
import { caminhos } from '../utils/caminhos.js'

export default function TiposBilhete() {
  const carregar = useCallback((sinal) => obterTiposBilhete({ sinal }), [])
  const tipos = usePedido(carregar)
  const sessao = useSessao()
  // Quem tem sessão sem o papel passageiro (p. ex. só staff) não compra; o visitante vê o
  // "Comprar", que o leva ao login (RotaProtegida)
  const podeComprar = sessao.estado !== 'autenticado' || sessao.temPapel('passageiro')

  return (
    <>
      <title>Bilhetes · MetroIsJustABus</title>
      <h1>Bilhetes</h1>
      <p>Tipos de bilhete à venda. Para comprar, é preciso entrar com uma conta de passageiro.</p>

      <ResultadoPedido pedido={tipos} vazio="De momento não há bilhetes à venda.">
        {(lista) => (
          <ul className="lista-cartoes">
            {lista.map((tipo) => (
              <li key={tipo.id}>
                <article className="cartao" aria-labelledby={`tipo-${tipo.id}`}>
                  <h2 id={`tipo-${tipo.id}`}>{tipo.nome}</h2>
                  <p className="preco">{precoEmEuros(tipo.preco_centimos)}</p>
                  <dl className="detalhes">
                    <dt>Viagens</dt>
                    <dd>{textoViagens(tipo.viagens)}</dd>
                    <dt>Validade</dt>
                    <dd>{textoValidade(tipo)}</dd>
                    <dt>Condições</dt>
                    <dd>{tipo.condicoes}</dd>
                  </dl>
                  {podeComprar && (
                    <p>
                      {/* O nome acessível começa pelo texto visível (WCAG 2.5.3) e diz o tipo */}
                      <Link
                        className="botao"
                        to={caminhos.comprar(tipo.id)}
                        aria-label={`Comprar ${tipo.nome}`}
                      >
                        Comprar
                      </Link>
                    </p>
                  )}
                </article>
              </li>
            ))}
          </ul>
        )}
      </ResultadoPedido>
      {!podeComprar && (
        <p className="ajuda">Só as contas de passageiro podem comprar bilhetes.</p>
      )}
    </>
  )
}
