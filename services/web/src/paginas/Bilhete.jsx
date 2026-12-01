// RF-24 a RF-26: um bilhete do passageiro, com o código em texto e em QR. Só dentro de uma
// RotaProtegida papel="passageiro"; o Bilhetes só devolve os bilhetes do sub do token (o de
// outro passageiro dá 404, como um inexistente).
//
// O código é uma credencial (A-11): só aparece no corpo da página. Nunca no título, no
// endereço, no storage, nem em logs.
import { useCallback } from 'react'
import { Link, useParams } from 'react-router'
import { obterBilhete } from '../api/bilhetes.js'
import CodigoQR from '../componentes/CodigoQR.jsx'
import { ResultadoPedido } from '../componentes/Estados.jsx'
import ResumoBilhete from '../componentes/ResumoBilhete.jsx'
import { usePedido } from '../hooks/usePedido.js'
import { caminhos } from '../utils/caminhos.js'

export default function Bilhete() {
  const { bilheteId } = useParams()
  const carregar = useCallback((sinal) => obterBilhete(bilheteId, { sinal }), [bilheteId])
  const bilhete = usePedido(carregar)

  return (
    <>
      <title>Bilhete · MetroIsJustABus</title>
      <p>
        <Link to={caminhos.meusBilhetes()}>Os meus bilhetes</Link>
      </p>
      <ResultadoPedido
        pedido={bilhete}
        textoACarregar="A carregar o bilhete…"
        naoEncontrado="Este bilhete não existe ou não está na sua conta."
        voltar={{ para: caminhos.meusBilhetes(), texto: 'Voltar aos meus bilhetes' }}
      >
        {(dados) => (
          <>
            <h1>{dados.tipo_nome}</h1>
            <ResumoBilhete bilhete={dados} />
            <h2>Código do bilhete</h2>
            <p>Mostre o QR ou o código no validador.</p>
            <CodigoQR codigo={dados.codigo} />
            <code className="codigo-bilhete">{dados.codigo}</code>
          </>
        )}
      </ResultadoPedido>
    </>
  )
}
