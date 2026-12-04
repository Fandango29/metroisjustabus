// RF-15 a RF-17 (#94, sessão 2): gestão da rede e dos horários pelo staff. Só dentro de uma
// RotaProtegida papel="staff"; o Core valida sempre o token e o papel (RNF-09).
//
// As listas vêm das leituras do staff (/gestao/paragens, /gestao/tipos-dia e
// /gestao/viagens), que incluem o que está desativado. Depois de cada escrita, recarrega-se.
// O Core só diz se uma linha está desativada no horário (404): é daí que vem o estado.
import { useCallback, useState } from 'react'
import { obterHorario, obterLinhas, obterParagensDaLinha } from '../api/core.js'
import { obterParagensGestao, obterTiposDiaGestao } from '../api/gestao.js'
import { Erro, ResultadoPedido } from '../componentes/Estados.jsx'
import Linhas from '../componentes/gestao/Linhas.jsx'
import Paragens from '../componentes/gestao/Paragens.jsx'
import TiposDia from '../componentes/gestao/TiposDia.jsx'
import Viagens from '../componentes/gestao/Viagens.jsx'
import { usePedido } from '../hooks/usePedido.js'
import { hojeEmLisboa } from '../utils/horas.js'

async function carregarRede(sinal) {
  const hoje = hojeEmLisboa()
  const [linhas, paragens, tipos] = await Promise.all([
    obterLinhas({ sinal }),
    obterParagensGestao({ sinal }),
    obterTiposDiaGestao({ sinal }),
  ])
  const completas = await Promise.all(
    linhas.map(async (linha) => {
      const [sequencia, horario] = await Promise.all([
        obterParagensDaLinha(linha.id, { sinal }).catch((erro) => {
          if (sinal?.aborted) throw erro
          return null
        }),
        obterHorario(linha.id, hoje, { sinal }).then(
          () => true,
          (erro) => {
            if (sinal?.aborted) throw erro
            // 404: linha desativada (A-15); outro erro: não se sabe, e a linha conta como ativa
            return erro?.tipo !== 'nao_encontrado'
          },
        ),
      ])
      return { ...linha, paragens: sequencia, ativa: horario }
    }),
  )
  return { linhas: completas, paragens, tiposDia: tipos.tipos_dia, excecoes: tipos.excecoes }
}

export default function GestaoRede() {
  const carregar = useCallback((sinal) => carregarRede(sinal), [])
  const rede = usePedido(carregar)
  const [guardados, setGuardados] = useState(null)
  if (rede.dados && rede.dados !== guardados) setGuardados(rede.dados)
  const recarregar = () => rede.tentarDeNovo()

  return (
    <>
      <title>Gestão da rede · MetroIsJustABus</title>
      <h1>Gestão da rede</h1>
      <p>
        Paragens, linhas, tipos de dia, calendário e viagens. Cada alteração é publicada logo.
        Desativar é irreversível: nada se apaga nem se reativa.
      </p>
      {/* Depois da primeira carga, as recargas não desmontam os formulários nem as mensagens */}
      {guardados && rede.erro && <Erro erro={rede.erro} tentarDeNovo={rede.tentarDeNovo} />}
      <ResultadoPedido
        pedido={guardados ? { aCarregar: false, erro: null, dados: guardados } : rede}
        textoACarregar="A carregar a rede…"
      >
        {({ linhas, paragens, tiposDia, excecoes }) => (
          <>
            <Paragens paragens={paragens} aoEscrever={recarregar} />
            <Linhas
              linhas={linhas}
              paragensAtivas={paragens.filter((p) => p.ativa)}
              aoEscrever={recarregar}
            />
            <TiposDia tiposDia={tiposDia} excecoes={excecoes} aoEscrever={recarregar} />
            <Viagens linhas={linhas} tiposDia={tiposDia} />
          </>
        )}
      </ResultadoPedido>
    </>
  )
}
