// Rotas da Web App, todas dentro do Layout comum. Uma página nova entra aqui (e, se for para
// o menu lateral, também em navegacao.js). Os links constroem-se com utils/caminhos.js.
import { Route, Routes } from 'react-router'
import RotaProtegida from './autenticacao/RotaProtegida.jsx'
import Layout from './componentes/Layout.jsx'
import AtividadeValidacao from './paginas/AtividadeValidacao.jsx'
import Bilhete from './paginas/Bilhete.jsx'
import Comprar from './paginas/Comprar.jsx'
import GerirPerturbacoes from './paginas/GerirPerturbacoes.jsx'
import GestaoRede from './paginas/GestaoRede.jsx'
import HistoricoPerturbacoes from './paginas/HistoricoPerturbacoes.jsx'
import Inicio from './paginas/Inicio.jsx'
import Linha from './paginas/Linha.jsx'
import Linhas from './paginas/Linhas.jsx'
import MeusBilhetes from './paginas/MeusBilhetes.jsx'
import Notificacoes from './paginas/Notificacoes.jsx'
import NaoEncontrada from './paginas/NaoEncontrada.jsx'
import Paragem from './paginas/Paragem.jsx'
import Paragens from './paginas/Paragens.jsx'
import Perturbacoes from './paginas/Perturbacoes.jsx'
import Subscricoes from './paginas/Subscricoes.jsx'
import TiposBilhete from './paginas/TiposBilhete.jsx'
import Viagem from './paginas/Viagem.jsx'

export default function RotasApp() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Inicio />} />
        {/* Consultas públicas, sem conta (A-22) */}
        <Route path="linhas" element={<Linhas />} />
        <Route path="linhas/:linhaId" element={<Linha />} />
        <Route path="paragens" element={<Paragens />} />
        <Route path="paragens/:paragemId" element={<Paragem />} />
        <Route path="viagens/:viagemId" element={<Viagem />} />
        <Route path="perturbacoes" element={<Perturbacoes />} />
        <Route path="bilhetes" element={<TiposBilhete />} />
        {/* Só para o passageiro (RF-51); os serviços validam sempre o token */}
        <Route element={<RotaProtegida papel="passageiro" />}>
          <Route path="bilhetes/comprar" element={<Comprar />} />
          <Route path="meus-bilhetes" element={<MeusBilhetes />} />
          <Route path="meus-bilhetes/:bilheteId" element={<Bilhete />} />
          <Route path="subscricoes" element={<Subscricoes />} />
          <Route path="notificacoes" element={<Notificacoes />} />
        </Route>
        {/* Só para o staff (RF-35, RF-15 a RF-17, RF-10 e RF-11); os serviços validam sempre o token e o papel */}
        <Route element={<RotaProtegida papel="staff" />}>
          <Route path="gestao/validacoes" element={<AtividadeValidacao />} />
          <Route path="gestao/rede" element={<GestaoRede />} />
          <Route path="gestao/perturbacoes" element={<GerirPerturbacoes />} />
          <Route path="gestao/perturbacoes/historico" element={<HistoricoPerturbacoes />} />
        </Route>
        <Route path="*" element={<NaoEncontrada />} />
      </Route>
    </Routes>
  )
}
