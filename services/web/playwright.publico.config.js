// Conjunto "publico" (sem login). No CI corre contra a Web App da metro-dev (E2E_URL);
// por omissão, contra o npm run dev.
import { configurar } from './playwright.base.js'

export default configurar({ testMatch: /publico\.spec\.js$/, urlPorOmissao: 'http://localhost:5173' })
