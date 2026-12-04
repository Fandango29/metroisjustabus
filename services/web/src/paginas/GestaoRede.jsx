// RF-15 a RF-17 (#94, sessão 2): gestão da rede e dos horários pelo staff. Só dentro de uma
// RotaProtegida papel="staff"; o Core valida sempre o token e o papel (RNF-09).
//
// O Core não tem listas de todas as paragens nem de todos os tipos de dia: a página mostra as
// paragens das linhas e o tipo de dia de hoje, e junta o que o staff cria ou muda nesta sessão
// (`locais`, que se perde ao recarregar a página). Depois de cada escrita, a lista é recarregada.
import { useCallback, useState } from 'react'
import { obterHorario, obterLinhas, obterParagensDaLinha } from '../api/core.js'
import { Erro, ResultadoPedido } from '../componentes/Estados.jsx'
import Linhas from '../componentes/gestao/Linhas.jsx'
import Paragens from '../componentes/gestao/Paragens.jsx'
import TiposDia from '../componentes/gestao/TiposDia.jsx'
import Viagens from '../componentes/gestao/Viagens.jsx'
import { usePedido } from '../hooks/usePedido.js'
import { hojeEmLisboa } from '../utils/horas.js'

async function carregarRede(sinal) {
  const linhas = await obterLinhas({ sinal })
  const completas = await Promise.all(
    linhas.map(async (linha) => ({
      ...linha,
      // Uma linha sem sequência legível (p. ex. desativada) continua na lista
      paragens: await obterParagensDaLinha(linha.id, { sinal }).catch((erro) => {
        if (sinal?.aborted) throw erro
        return null
      }),
    })),
  )
  const tipoHoje = linhas.length
    ? await obterHorario(linhas[0].id, hojeEmLisboa(), { sinal })
        .then((h) => h.tipo_dia)
        .catch(() => null)
    : null
  return { linhas: completas, tipoHoje }
}

// Junta por ID: o que se escreveu nesta sessão substitui o que veio do Core
function juntar(base, locais) {
  const porId = new Map(base.map((item) => [item.id, item]))
  for (const item of Object.values(locais)) porId.set(item.id, { ...porId.get(item.id), ...item })
  return [...porId.values()]
}

export default function GestaoRede() {
  const carregar = useCallback((sinal) => carregarRede(sinal), [])
  const rede = usePedido(carregar)
  const [locais, setLocais] = useState({ paragens: {}, linhas: {}, tiposDia: {} })

  const [guardados, setGuardados] = useState(null)
  if (rede.dados && rede.dados !== guardados) setGuardados(rede.dados)

  const registar = (tipo) => (item) => {
    setLocais((antes) => ({ ...antes, [tipo]: { ...antes[tipo], [item.id]: item } }))
    rede.tentarDeNovo()
  }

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
        {({ linhas, tipoHoje }) => {
          const daRede = new Map()
          for (const linha of linhas) {
            for (const p of linha.paragens ?? []) {
              daRede.set(p.id, { id: p.id, nome: p.nome, ativa: true })
            }
          }
          const paragens = juntar([...daRede.values()], locais.paragens).sort((a, b) =>
            a.id.localeCompare(b.id),
          )
          const linhasVisiveis = juntar(linhas, locais.linhas).map((l) => ({
            ...l,
            paragens: locais.linhas[l.id]?.paragens ?? l.paragens,
          }))
          const tiposDia = juntar(tipoHoje ? [tipoHoje] : [], locais.tiposDia)
          return (
            <>
              <Paragens paragens={paragens} aoEscrever={registar('paragens')} />
              <Linhas
                linhas={linhasVisiveis}
                paragensAtivas={paragens.filter((p) => p.ativa)}
                aoEscrever={registar('linhas')}
              />
              <TiposDia tiposDia={tiposDia} aoEscrever={registar('tiposDia')} />
              <Viagens linhas={linhasVisiveis} tiposDia={tiposDia} />
            </>
          )
        }}
      </ResultadoPedido>
    </>
  )
}
