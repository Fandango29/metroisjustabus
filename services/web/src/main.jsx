import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import App from './App.jsx'
import { definirAutenticacao } from './api/cliente.js'
import { criarSessaoKeycloak } from './autenticacao/sessaoKeycloak.js'
// O tema (variáveis) antes dos estilos que as usam
import './estilos/tema.css'
import './estilos/app.css'

// Sessão do Keycloak (RF-50), ligada ao cliente da API antes de qualquer pedido: os pedidos às
// APIs do site passam a levar o token quando há sessão
const sessao = criarSessaoKeycloak()
definirAutenticacao(sessao)

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <App sessao={sessao} />
  </StrictMode>,
)
