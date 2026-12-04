// Conjunto "sessao" (com login): só no portátil, contra o npm run dev e o Keycloak local.
// O login só funciona em HTTPS ou localhost, por isso não corre no CI.
import { configurar } from './playwright.base.js'

export default configurar({ testMatch: /sessao-.*\.spec\.js$/, urlPorOmissao: 'http://localhost:5173' })
