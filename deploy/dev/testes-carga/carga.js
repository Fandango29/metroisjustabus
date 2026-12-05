// Prova de carga (#117): RNF-07 (horários, p95 < 500 ms, 50 utilizadores) e RNF-08 (validação,
// p95 < 300 ms). Corre com o k6, só em dev (ver testar.sh). Nunca imprime o segredo, o token nem
// os códigos dos bilhetes.
import http from 'k6/http';
import { check, fail, sleep } from 'k6';
import exec from 'k6/execution';
import { SharedArray } from 'k6/data';
import { Counter } from 'k6/metrics';

// uuid v4 local (sem importar nada da rede); só serve de chave de idempotência
function uuidv4() {
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (c) => {
    const r = Math.floor(Math.random() * 16);
    return (c === 'x' ? r : (r & 0x3) | 0x8).toString(16);
  });
}

const CORE = __ENV.CARGA_CORE_URL;
const BILHETES = __ENV.CARGA_BILHETES_URL;
const KEYCLOAK = __ENV.CARGA_KEYCLOAK_URL;
const VUS = Number(__ENV.CARGA_VUS || 50);
const DURACAO = Number(__ENV.CARGA_DURACAO || 60);
const RITMO = Number(__ENV.CARGA_RITMO || 20);
const PAUSA = Number(__ENV.CARGA_PAUSA || 0);
const SEGREDO = __ENV.VALIDADOR_CLIENT_SECRET;
const SO_ESTE = __ENV.CARGA_SO_CENARIO || '';

const CODIGOS = new SharedArray('codigos', () =>
  open('/dados/codigos.txt').split('\n').map((c) => c.trim()).filter((c) => c.length > 0));

const aceites = new Counter('validacoes_aceites_201');
const respostas200 = new Counter('validacoes_200');
const erros_validacao = new Counter('validacoes_erro');
const emissor_errado = new Counter('validacoes_401');

const cenarios = {};
if (SO_ESTE !== 'validacoes') {
  cenarios.horarios = {
    executor: 'constant-vus', vus: VUS, duration: `${DURACAO}s`, exec: 'horarios',
    tags: { cenario: 'horarios' },
  };
}
if (SO_ESTE !== 'horarios') {
  cenarios.validacoes = {
    executor: 'constant-arrival-rate', rate: RITMO, timeUnit: '1s', duration: `${DURACAO}s`,
    preAllocatedVUs: 20, maxVUs: 100, exec: 'validacoes',
    // depois dos horários, para os dois não competirem pela mesma máquina
    startTime: SO_ESTE === 'validacoes' ? '0s' : `${DURACAO + 5}s`,
    tags: { cenario: 'validacoes' },
  };
}

export const options = {
  scenarios: cenarios,
  thresholds: {
    'http_req_duration{cenario:horarios}': ['p(95)<500'],
    'http_req_failed{cenario:horarios}': ['rate<0.01'],
    'http_req_duration{cenario:validacoes}': ['p(95)<300'],
    // erro = 5xx, 401, 4xx de formato; as recusas de negócio (200) e as aceites (201) não contam
    // sem limite real: só para os submétricos existirem no resumo
    'http_reqs{cenario:horarios}': ['count>=0'],
    'http_reqs{cenario:validacoes}': ['count>=0'],
    'validacoes_erro': ['count<1'],
    'validacoes_401': ['count<1'],
  },
  summaryTrendStats: ['avg', 'p(95)', 'p(99)', 'max'],
};

function pedirToken() {
  const resposta = http.post(
    `${KEYCLOAK}/realms/metroisjustabus/protocol/openid-connect/token`,
    { grant_type: 'client_credentials', client_id: 'validador', client_secret: SEGREDO },
    { tags: { name: 'token' } });
  if (resposta.status !== 200) {
    fail(`não foi possível obter o token (estado ${resposta.status})`);
  }
  const corpo = resposta.json();
  return { valor: corpo.access_token, ate: Date.now() + (corpo.expires_in - 15) * 1000 };
}

export function setup() {
  const dados = { linhas: [], datas: [], par: null, inicio: Date.now() };
  const linhas = http.get(`${CORE}/linhas`, { tags: { name: 'setup' } });
  if (linhas.status !== 200) fail(`GET /linhas devolveu ${linhas.status}`);
  dados.linhas = linhas.json().map((l) => l.id);
  if (dados.linhas.length === 0) fail('não há linhas para consultar');
  const dia = 24 * 3600 * 1000;
  for (let i = 0; i < 7; i++) {
    dados.datas.push(new Date(Date.now() + i * dia).toISOString().slice(0, 10));
  }
  if (SO_ESTE !== 'horarios') {
    if (!SEGREDO) fail('falta VALIDADOR_CLIENT_SECRET');
    if (CODIGOS.length === 0) fail('sem códigos de bilhete');
    // uma viagem real de hoje (a validação guarda os IDs sem os confirmar, mas queremos pares válidos)
    for (const linha of dados.linhas) {
      const h = http.get(`${CORE}/linhas/${linha}/horario`, { tags: { name: 'setup' } });
      if (h.status !== 200) continue;
      // forma real (repositorio._viagem_publica): viagens[] com id e passagens[].paragem_id
      const viagem = (h.json().viagens || []).find((v) => v.id && (v.passagens || []).length > 0);
      if (viagem) {
        dados.par = {
          linha_id: linha, viagem_id: viagem.id,
          paragem_id: viagem.passagens[0].paragem_id,
          // data de serviço de hoje (o horário sem ?data= usa hoje em Lisboa; aqui, data UTC)
          data_servico: new Date().toISOString().slice(0, 10),
        };
        break;
      }
    }
    if (!dados.par) fail('não encontrei nenhuma viagem de hoje nos horários');
  }
  return dados;
}

export function horarios(dados) {
  const linha = dados.linhas[Math.floor(Math.random() * dados.linhas.length)];
  const data = dados.datas[Math.floor(Math.random() * dados.datas.length)];
  const r = http.get(`${CORE}/linhas/${linha}/horario?data=${data}`, { tags: { name: 'horario' } });
  check(r, { 'horário 200': (x) => x.status === 200 });
  if (PAUSA > 0) sleep(PAUSA);
}

let token = null; // por VU

export function validacoes(dados) {
  if (token === null || Date.now() >= token.ate) token = pedirToken();
  const corpo = {
    // um código por pedido (sequencial na carga toda): com códigos que cheguem, cada validação é a primeira aceite
    codigo: CODIGOS[exec.scenario.iterationInTest % CODIGOS.length],
    linha_id: dados.par.linha_id, viagem_id: dados.par.viagem_id,
    data_servico: dados.par.data_servico, paragem_id: dados.par.paragem_id,
    instante: new Date().toISOString().slice(0, 19) + 'Z',
  };
  const r = http.post(`${BILHETES}/validacoes`, JSON.stringify(corpo), {
    headers: {
      'Content-Type': 'application/json',
      'Idempotency-Key': uuidv4(),
      Authorization: `Bearer ${token.valor}`,
    },
    tags: { name: 'validacao' },
  });
  if (r.status === 201) aceites.add(1);
  else if (r.status === 200) respostas200.add(1);
  else if (r.status === 401) {
    emissor_errado.add(1);
    token = null;
  } else erros_validacao.add(1);
}

export function teardown() {}

// Só a síntese; nunca corpos, tokens nem códigos
export function handleSummary(dados) {
  const m = dados.metrics;
  const v = (nome, chave) => (m[nome] && m[nome].values[chave] !== undefined ? m[nome].values[chave] : 'NA');
  const linha = [
    `horarios_p95=${v('http_req_duration{cenario:horarios}', 'p(95)')}`,
    `horarios_p99=${v('http_req_duration{cenario:horarios}', 'p(99)')}`,
    `horarios_pedidos=${v('http_reqs{cenario:horarios}', 'count')}`,
    `horarios_erros=${v('http_req_failed{cenario:horarios}', 'rate')}`,
    `validacoes_p95=${v('http_req_duration{cenario:validacoes}', 'p(95)')}`,
    `validacoes_p99=${v('http_req_duration{cenario:validacoes}', 'p(99)')}`,
    `validacoes_pedidos=${v('http_reqs{cenario:validacoes}', 'count')}`,
    `validacoes_201=${v('validacoes_aceites_201', 'count')}`,
    `validacoes_200=${v('validacoes_200', 'count')}`,
    `validacoes_erro=${v('validacoes_erro', 'count')}`,
    `validacoes_401=${v('validacoes_401', 'count')}`,
  ].join(' ');
  return { '/saida/resultado.txt': linha + '\n' };
}
