#!/usr/bin/env bash
# Prova de carga (#117): RNF-07 (consultas de horários, p95 < 500 ms com 50 utilizadores
# simultâneos) e RNF-08 (p95 < 300 ms por validação).
#
# Uso, na metro-dev, com o ambiente de dev já a correr (ver README.md):
#   read -rsp "Segredo do cliente validador: " VALIDADOR_CLIENT_SECRET; echo
#   export VALIDADOR_CLIENT_SECRET
#   bash deploy/dev/testes-carga/testar.sh
#
# Variáveis (todas opcionais, exceto o segredo):
#   VALIDADOR_CLIENT_SECRET  segredo do cliente validador (só variável de ambiente; nunca impresso)
#   CARGA_CORE_URL           omissão http://localhost:8000
#   CARGA_BILHETES_URL       omissão http://localhost:8001
#   CARGA_KEYCLOAK_URL       omissão http://localhost:8080 (o issuer que os serviços esperam é
#                            http://localhost:8080/realms/metroisjustabus, ver docker-compose.yml)
#   CARGA_VUS (50), CARGA_DURACAO (60, segundos), CARGA_RITMO (20 validações/s)
#   CARGA_PAUSA=<segundos>   pausa entre pedidos de cada utilizador no cenário dos horários
#                            (omissão 0 = sem pausa, o pior caso); é uma medição à parte
#   CARGA_CENARIOS           horarios | validacoes | todos (omissão). Com "horarios" não é preciso
#                            o segredo e não se semeiam nem leem códigos
#   CARGA_CODIGOS            ficheiro com um código por linha; sem ele, lê-os (só leitura) da base
#                            do Bilhetes de dev
#   CARGA_SEMEAR=<N>         insere N bilhetes simples válidos na base do Bilhetes do DEV (passageiro
#                            'carga-teste') antes da carga e usa esses códigos; ficam lá depois
#   CARGA_IMAGEM_K6          omissão grafana/k6:1.5.0 (versão fixa; confirmar com
#                            "docker manifest inspect grafana/k6:<versão>")
#   CARGA_ETIQUETA           omissão carga (label metro.testes=<etiqueta>)
#
# Só em dev: recusa qualquer URL cujo host não seja localhost, 127.0.0.1 ou um IP desta máquina.
# Nunca contra produção. O contentor do k6 corre com --rm, sem o socket do Docker.

set -euo pipefail

ETIQUETA=${CARGA_ETIQUETA:-carga}
[[ "$ETIQUETA" =~ ^[a-z0-9-]+$ ]] || { echo "CARGA_ETIQUETA inválida: $ETIQUETA" >&2; exit 1; }
LABEL="metro.testes=${ETIQUETA}"
IMAGEM=${CARGA_IMAGEM_K6:-grafana/k6:1.5.0}
[[ "$IMAGEM" =~ ^grafana/k6:[0-9]+\.[0-9]+\.[0-9]+$ ]] ||
    { echo "CARGA_IMAGEM_K6 tem de ser grafana/k6:<versão exata>: $IMAGEM" >&2; exit 1; }
CORE_URL=${CARGA_CORE_URL:-http://localhost:8000}
BILHETES_URL=${CARGA_BILHETES_URL:-http://localhost:8001}
KEYCLOAK_URL=${CARGA_KEYCLOAK_URL:-http://localhost:8080}
VUS=${CARGA_VUS:-50}
DURACAO=${CARGA_DURACAO:-60}
RITMO=${CARGA_RITMO:-20}
PAUSA=${CARGA_PAUSA:-0}
[[ "$PAUSA" =~ ^[0-9]{1,3}(\.[0-9]{1,3})?$ ]] || { echo "CARGA_PAUSA inválida: $PAUSA" >&2; exit 1; }
CENARIOS=${CARGA_CENARIOS:-todos}
case "$CENARIOS" in
    horarios | validacoes) SO_CENARIO=$CENARIOS ;;
    todos) SO_CENARIO= ;;
    *) echo "CARGA_CENARIOS inválido (horarios, validacoes ou todos): $CENARIOS" >&2; exit 1 ;;
esac
if [[ "$CENARIOS" == horarios ]]; then
    [[ -z "${CARGA_SEMEAR:-}${CARGA_CODIGOS:-}" ]] ||
        { echo "CARGA_SEMEAR e CARGA_CODIGOS não se usam com CARGA_CENARIOS=horarios." >&2; exit 1; }
fi
for numero in "$VUS" "$DURACAO" "$RITMO"; do
    [[ "$numero" =~ ^[1-9][0-9]{0,3}$ ]] || { echo "Valor numérico inválido: $numero" >&2; exit 1; }
done

for comando in docker awk; do
    command -v "$comando" >/dev/null || { echo "Falta o comando '${comando}'." >&2; exit 1; }
done

# Só dev: o host tem de ser localhost, 127.0.0.1 ou um IP da própria máquina
IPS_LOCAIS=" $(hostname -I 2>/dev/null || true) "
verificar_url() {
    local nome=$1 url=$2 host
    [[ "$url" =~ ^https?://([A-Za-z0-9.-]+)(:[0-9]{1,5})?(/[A-Za-z0-9._/-]*)?$ ]] ||
        { echo "${nome} inválido (esperado http://host:porta)." >&2; exit 1; }
    host=${BASH_REMATCH[1]}
    if [[ "$host" != "localhost" && "$host" != "127.0.0.1" && "$IPS_LOCAIS" != *" ${host} "* ]]; then
        echo "Recusado: ${nome} aponta para '${host}'. Esta prova só corre contra o dev local, nunca contra produção." >&2
        exit 1
    fi
}
verificar_url CARGA_CORE_URL "$CORE_URL"
verificar_url CARGA_BILHETES_URL "$BILHETES_URL"
verificar_url CARGA_KEYCLOAK_URL "$KEYCLOAK_URL"

[[ "$CENARIOS" == horarios || -n "${VALIDADOR_CLIENT_SECRET:-}" ]] ||
    { echo "Falta a variável de ambiente VALIDADOR_CLIENT_SECRET (ver README.md)." >&2; exit 1; }

DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
TMP=$(mktemp -d)
chmod 700 "$TMP"
mkdir "$TMP/dados" "$TMP/saida"
chmod 777 "$TMP/saida" # o k6 do contentor escreve aqui o resumo (sem códigos nem segredos)
limpar() {
    docker ps -aq --filter "label=$LABEL" | xargs -r docker rm -fv >/dev/null 2>&1 || true
    rm -rf "$TMP"
}
trap limpar EXIT

# Restos de execuções anteriores com esta label
docker ps -aq --filter "label=$LABEL" | xargs -r docker rm -fv >/dev/null

# --- Códigos dos bilhetes (nunca impressos) ---
CODIGOS="$TMP/dados/codigos.txt"
(umask 077; : >"$CODIGOS")
if [[ "$CENARIOS" == horarios ]]; then
    : # sem validações: não há códigos nem segredo
elif [[ -n "${CARGA_SEMEAR:-}" ]]; then
    # Semeadura explícita (só dev): imita a compra (bilhetes.gerar_codigo: secrets.token_urlsafe(16),
    # 22 caracteres [A-Za-z0-9_-]; colunas do repositorio._SQL_EMITIR) numa só transação
    [[ "$CARGA_SEMEAR" =~ ^[1-9][0-9]{0,5}$ ]] || { echo "CARGA_SEMEAR inválido: $CARGA_SEMEAR" >&2; exit 1; }
    [[ -z "${CARGA_CODIGOS:-}" ]] || { echo "CARGA_SEMEAR e CARGA_CODIGOS não se combinam." >&2; exit 1; }
    command -v base64 >/dev/null || { echo "Falta o comando 'base64'." >&2; exit 1; }
    CONTENTOR=$(docker ps -q \
        --filter "label=com.docker.compose.project=metroisjustabus-dev" \
        --filter "label=com.docker.compose.service=bilhetes-db" | head -n 1)
    [[ -n "$CONTENTOR" ]] || { echo "Não encontrei o contentor bilhetes-db do dev (projeto metroisjustabus-dev)." >&2; exit 1; }
    NOVOS="$TMP/novos.txt"
    (umask 077; : >"$NOVOS")
    while (( $(wc -l <"$NOVOS") < CARGA_SEMEAR )); do
        head -c 16 /dev/urandom | base64 | tr '+/' '-_' | tr -d '=\n' >>"$NOVOS"
        echo >>"$NOVOS"
    done
    [[ $(grep -cvxE '[A-Za-z0-9_-]{22}' "$NOVOS" || true) == 0 ]] ||
        { echo "Códigos gerados com formato inesperado." >&2; exit 1; }
    SEMEADOS=$(
        {
            echo "WITH i AS (INSERT INTO bilhetes (codigo, tipo_id, passageiro_id, estado, viagens_restantes,"
            echo " preco_pago_centimos, chave_idempotencia, comprado_em, inicio_validade, fim_validade,"
            echo " primeira_validacao_em)"
            echo " SELECT c, t.id, 'carga-teste', 'emitido', t.viagens, t.preco_centimos, 'carga-' || c, now(), now(),"
            echo " now() + make_interval(mins => t.validade_minutos), NULL"
            echo " FROM tipos_bilhete t, unnest(ARRAY["
            sed "s/.*/'&'/" "$NOVOS" | paste -sd, -
            echo " ]) AS c WHERE t.id = 'SIMPLES' AND t.ativo RETURNING 1) SELECT count(*) FROM i;"
        } | timeout 60 docker exec -i "$CONTENTOR" sh -c \
            'exec psql -X -q -At --single-transaction -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' 2>/dev/null
    ) || { echo "A semeadura falhou (nada ficou gravado)." >&2; exit 1; }
    [[ "$SEMEADOS" == "$CARGA_SEMEAR" ]] || { echo "Semeados ${SEMEADOS:-0} de ${CARGA_SEMEAR} (falta o tipo SIMPLES ativo?)." >&2; exit 1; }
    mv "$NOVOS" "$CODIGOS"
    echo "Bilhetes semeados no dev: ${SEMEADOS} (passageiro carga-teste; ficam na base de dev)."
elif [[ -n "${CARGA_CODIGOS:-}" ]]; then
    [[ -f "$CARGA_CODIGOS" ]] || { echo "CARGA_CODIGOS não é um ficheiro." >&2; exit 1; }
    tr -d '\r' <"$CARGA_CODIGOS" | grep -E '^[A-Za-z0-9_-]{22}$' >"$CODIGOS" || true
else
    # Consulta só de leitura à base do Bilhetes do dev: o contentor vem do label do compose e as
    # credenciais do ambiente do próprio contentor (sh -c; nunca se imprimem)
    CONTENTOR=$(docker ps -q \
        --filter "label=com.docker.compose.project=metroisjustabus-dev" \
        --filter "label=com.docker.compose.service=bilhetes-db" | head -n 1)
    [[ -n "$CONTENTOR" ]] || { echo "Não encontrei o contentor bilhetes-db do dev (projeto metroisjustabus-dev)." >&2; exit 1; }
    # shellcheck disable=SC2016
    timeout 30 docker exec -i "$CONTENTOR" sh -c \
        'exec psql -X -q -At -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SET default_transaction_read_only = on" -f -' \
        >"$TMP/consulta.saida" <<'SQL' 2>/dev/null || { echo "A leitura dos códigos falhou." >&2; exit 1; }
SELECT codigo
FROM bilhetes
WHERE (fim_validade IS NULL OR fim_validade > now())
  AND (viagens_restantes IS NULL OR viagens_restantes > 0)
ORDER BY id
LIMIT 500;
SQL
    # a linha do SET não tem 22 caracteres [A-Za-z0-9_-]; o filtro deixa só os códigos
    tr -d '\r' <"$TMP/consulta.saida" | grep -E '^[A-Za-z0-9_-]{22}$' >"$CODIGOS" || true
    rm -f "$TMP/consulta.saida"
fi
QUANTOS=$(wc -l <"$CODIGOS" | tr -d ' ')
if [[ "$CENARIOS" == horarios ]]; then
    :
elif (( QUANTOS < 20 )); then
    echo "Só há ${QUANTOS} códigos de bilhetes válidos (mínimo 20). Compra bilhetes em dev (Web App), usa CARGA_CODIGOS ou CARGA_SEMEAR=<N>." >&2
    exit 1
fi
if [[ "$CENARIOS" != horarios ]]; then
    echo "Códigos de bilhetes carregados: ${QUANTOS} (não são mostrados)."
fi
if [[ "$CENARIOS" != horarios ]] && (( QUANTOS < RITMO * DURACAO )); then
    echo "AVISO: há ${QUANTOS} códigos para ${RITMO} x ${DURACAO} = $((RITMO * DURACAO)) validações: alguns códigos repetem-se (revalidação, 200) e deixam de medir só primeiras validações aceites. Usa CARGA_SEMEAR>=$((RITMO * DURACAO))." >&2
fi

# --- Carga ---
echo "Imagem do k6: ${IMAGEM}"
case "$CENARIOS" in
    horarios) echo "A correr: ${VUS} VUs x ${DURACAO}s nos horários (pausa ${PAUSA}s)." ;;
    validacoes) echo "A correr: ${RITMO} validações/s x ${DURACAO}s." ;;
    *) echo "A correr: ${VUS} VUs x ${DURACAO}s nos horários (pausa ${PAUSA}s), depois ${RITMO} validações/s x ${DURACAO}s." ;;
esac

set +e
docker run --rm --label "$LABEL" --network host --read-only --cap-drop ALL \
    --user "$(id -u):$(id -g)" --security-opt no-new-privileges --tmpfs /tmp \
    -v "$DIR/carga.js:/carga.js:ro" -v "$TMP/dados:/dados:ro" -v "$TMP/saida:/saida" \
    -e CARGA_CORE_URL="$CORE_URL" -e CARGA_BILHETES_URL="$BILHETES_URL" \
    -e CARGA_KEYCLOAK_URL="$KEYCLOAK_URL" -e CARGA_VUS="$VUS" -e CARGA_DURACAO="$DURACAO" \
    -e CARGA_RITMO="$RITMO" -e CARGA_PAUSA="$PAUSA" -e CARGA_SO_CENARIO="$SO_CENARIO"     -e VALIDADOR_CLIENT_SECRET \
    "$IMAGEM" run --quiet --no-color /carga.js >"$TMP/k6.log" 2>&1
RC=$?
set -e

# O log do k6 não leva o segredo (vem só por ambiente); mostra-se só o essencial
grep -E 'thresholds|✓|✗|ERRO|ERROR|level=(error|fatal)' "$TMP/k6.log" | grep -viE 'secret' | tail -n 30 || true

if [[ ! -s "$TMP/saida/resultado.txt" ]]; then
    echo "O k6 não produziu resultados (código ${RC}). Últimas linhas do log:" >&2
    tail -n 15 "$TMP/k6.log" | grep -viE 'secret' >&2 || true
    exit 1
fi

valor() { tr ' ' '\n' <"$TMP/saida/resultado.txt" | awk -F= -v k="$1" '$1 == k { print $2 }'; }
ms() { awk -v v="$1" 'BEGIN { if (v == "NA") print "NA"; else printf "%.1f", v }'; }
H_P95=$(valor horarios_p95); H_P99=$(valor horarios_p99); H_N=$(valor horarios_pedidos); H_E=$(valor horarios_erros)
V_P95=$(valor validacoes_p95); V_P99=$(valor validacoes_p99); V_N=$(valor validacoes_pedidos)
V_201=$(valor validacoes_201); V_200=$(valor validacoes_200); V_ERRO=$(valor validacoes_erro); V_401=$(valor validacoes_401)

if [[ "$CENARIOS" != horarios ]]; then
    # um contador que nunca foi incrementado não aparece no resumo do k6: é 0
    [[ -n "$V_201" && "$V_201" != NA ]] || V_201=0
    [[ -n "$V_200" && "$V_200" != NA ]] || V_200=0
    [[ -n "$V_ERRO" && "$V_ERRO" != NA ]] || V_ERRO=0
    [[ -n "$V_401" && "$V_401" != NA ]] || V_401=0
fi

if [[ "${V_401:-0}" != "0" && "${V_401:-NA}" != "NA" ]]; then
    echo "Validações com 401: token com emissor diferente do esperado (o issuer dos serviços tem de ser igual ao do token; ver CARGA_KEYCLOAK_URL)." >&2
fi

rps() { awk -v n="$1" -v d="$DURACAO" 'BEGIN { if (n == "NA" || n == "") print "NA"; else printf "%.1f", n / d }'; }
taxa() { awk -v v="$1" 'BEGIN { if (v == "NA" || v == "") print "NA"; else printf "%.2f%%", v * 100 }'; }
verificar() { # limite, p95, erros (0/1)
    awk -v p="$2" -v l="$1" -v e="$3" 'BEGIN { exit !(p != "NA" && p != "" && p + 0 < l && e == 0) }'
}

H_ERRO_MAU=$(awk -v e="${H_E:-NA}" 'BEGIN { print (e == "NA" || e == "" || e + 0 >= 0.01) ? 1 : 0 }')
V_ERRO_MAU=0
{ [[ "${V_ERRO:-NA}" == "0" ]] && [[ "${V_401:-NA}" == "0" ]]; } || V_ERRO_MAU=1

R7=FALHA; R8=FALHA
verificar 500 "${H_P95:-NA}" "$H_ERRO_MAU" && R7=OK
verificar 300 "${V_P95:-NA}" "$V_ERRO_MAU" && R8=OK
[[ "$CENARIOS" == validacoes ]] && R7="não medido"
[[ "$CENARIOS" == horarios ]] && R8="não medido"

PARTE_H="horarios pausa=${PAUSA}s p95=$(ms "${H_P95:-NA}")ms p99=$(ms "${H_P99:-NA}")ms pedidos/s=$(rps "${H_N:-NA}") erros=$(taxa "${H_E:-NA}")"
PARTE_V="validacoes p95=$(ms "${V_P95:-NA}")ms p99=$(ms "${V_P99:-NA}")ms pedidos/s=$(rps "${V_N:-NA}") erros=${V_ERRO:-NA} (aceites 201=${V_201:-NA}, 200 revalidação/recusada=${V_200:-NA})"
case "$CENARIOS" in
    horarios) echo "Resumo: ${PARTE_H}" ;;
    validacoes) echo "Resumo: ${PARTE_V}" ;;
    *) echo "Resumo: ${PARTE_H} | ${PARTE_V}" ;;
esac
echo "RNF-07 (p95 < 500 ms, erros < 1%): ${R7}"
echo "RNF-08 (p95 < 300 ms, sem erros): ${R8}"

if [[ "$R7" == FALHA || "$R8" == FALHA ]]; then exit 1; fi
