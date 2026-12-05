#!/usr/bin/env bash
# Prova do blue-green (bluegreen.sh, RNF-16, issue #77) fora de produção.
#
# Uso, em qualquer pasta (Linux ou Git Bash no Windows; precisa de docker, jq, curl e openssl):
#   bash deploy/prod/testes-bluegreen/testar.sh
#   BLUEGREEN_ETIQUETA=bluegreen-metrodev bash deploy/prod/testes-bluegreen/testar.sh
#
# Copia os ficheiros de deploy/prod para uma pasta temporária, que faz de pasta fixa da
# produção (lá, o destinos-bluegreen.conf passa a destinos.conf), com um .env falso e passwords
# geradas aqui. Sobe só o nginx, o core-db, o rabbitmq e as duas cores do Core, num projeto
# próprio (-p metro-testes-bluegreen-<pid>) com a sobreposição teste.yml: label
# metro.testes=<BLUEGREEN_ETIQUETA>, nginx só em 127.0.0.1 e bases em tmpfs. Nunca usa o
# projeto de dev nem a produção, e não lê nenhum .env real.
#
# Imagens locais do Core (nunca enviadas para nenhum registo): A e B são o mesmo código com
# SHAs falsos diferentes; C arranca mas nunca responde, por isso nunca fica saudável.
#
# Casos, sempre com tráfego contínuo pelo nginx (/api/core/health e /api/core/linhas):
#   (a)  troca A -> B, com linhas novas no outbox durante a troca;
#   (b1) troca para C: falha antes da troca e o nginx não muda;
#   (b2) troca com --simular-falha: rollback automático depois da troca;
#   (c)  rollback manual para a outra cor.
#
# Limpeza no fim, também quando falha: "down -v" do projeto, as imagens A, B e C e a pasta
# temporária. No início, apaga os restos de execuções anteriores com a mesma label.
#
# Saída: uma linha por caso com os totais do tráfego, e "OK n/n" (ou as falhas).

set -euo pipefail

DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
PROD=$(cd "$DIR/.." && pwd)
REPO=$(cd "$PROD/../.." && pwd)
BLUEGREEN="$PROD/bluegreen.sh"
ETIQUETA=${BLUEGREEN_ETIQUETA:-bluegreen-local}
[[ "$ETIQUETA" =~ ^[a-z0-9-]+$ ]] || { echo "BLUEGREEN_ETIQUETA inválida: $ETIQUETA" >&2; exit 1; }
LABEL="metro.testes=${ETIQUETA}"
OBSERVAR=${BLUEGREEN_OBSERVAR:-10}
[[ "$OBSERVAR" =~ ^[0-9]+$ ]] || { echo "BLUEGREEN_OBSERVAR inválido: $OBSERVAR" >&2; exit 1; }
MINIMO_PEDIDOS=100

for comando in docker jq curl openssl awk; do
    command -v "$comando" >/dev/null || { echo "Falta o comando '${comando}'." >&2; exit 1; }
done

PROJETO="metro-testes-bluegreen-$$"
REGISTO="${PROJETO}/metroisjustabus"
TMP=$(mktemp -d)
PASTA="$TMP/prod"
AMBIENTE="$PASTA/.env"
COMPOSE=(-p "$PROJETO" --env-file "$AMBIENTE" -f "$PASTA/docker-compose.yml"
    -f "$PASTA/docker-compose.cores.yml" -f "$DIR/teste.yml")
SHA_A=$(openssl rand -hex 20)
SHA_B=$(openssl rand -hex 20)
SHA_C=$(openssl rand -hex 20)
IMAGEM_A="${REGISTO}-core:${SHA_A}"
IMAGEM_B="${REGISTO}-core:${SHA_B}"
IMAGEM_C="${REGISTO}-core:${SHA_C}"
PID_TRAFEGO=""
PID_OUTBOX=""

compose() {
    docker compose "${COMPOSE[@]}" "$@"
}

parar_fundo() {
    : >"$TMP/parar" 2>/dev/null || true
    [[ -z "$PID_TRAFEGO" ]] || wait "$PID_TRAFEGO" 2>/dev/null || true
    [[ -z "$PID_OUTBOX" ]] || wait "$PID_OUTBOX" 2>/dev/null || true
    PID_TRAFEGO=""
    PID_OUTBOX=""
    rm -f "$TMP/parar"
}

limpar() {
    parar_fundo
    [[ ! -f "$AMBIENTE" ]] || compose down -v --remove-orphans >/dev/null 2>&1 || true
    docker image rm -f "$IMAGEM_A" "$IMAGEM_B" "$IMAGEM_C" >/dev/null 2>&1 || true
    rm -rf "$TMP"
}
trap limpar EXIT

# Restos de execuções anteriores com esta label (só contentores, redes e imagens dos testes)
docker ps -aq --filter "label=$LABEL" | xargs -r docker rm -fv >/dev/null
docker network ls -q --filter "label=$LABEL" | xargs -r docker network rm >/dev/null
docker image ls -q --filter "label=$LABEL" | sort -u | xargs -r docker image rm -f >/dev/null 2>&1 || true

# --- Pasta fixa falsa ---
mkdir -p "$PASTA/nginx" "$TMP/migracoes"
cp "$PROD/docker-compose.yml" "$PROD/docker-compose.cores.yml" "$PASTA/"
cp -r "$PROD/nginx/conf.d" "$PASTA/nginx/"
# Sem certificados (a prova é em HTTP): o metro_https.conf não se carrega, como o arrancar.sh com http:// (#106)
rm -f "$PASTA/nginx/conf.d/metro_https.conf"
cp "$PROD/nginx/rotas.conf" "$PROD/nginx/proxy-comum.conf" "$PASTA/nginx/"
cp "$PROD/nginx/destinos-bluegreen.conf" "$PASTA/nginx/destinos.conf"
cp "$REPO/deploy/dev/init-db/"*.sql "$TMP/migracoes/"
chmod -R a+rX "$PASTA/nginx"

# .env falso (600): as imagens que não sobem nunca são descarregadas
(
    umask 077
    {
        printf 'BLUEGREEN_ETIQUETA=%s\nURL_PUBLICO=http://127.0.0.1\nNGINX_USER=101:0\n' "$ETIQUETA"
        for s in CORE BILHETES NOTIFICACOES WEB; do
            printf '%s_IMAGE=metro-testes-nao-usada:%s\n' "$s" "$ETIQUETA"
            if [[ "$s" == CORE ]]; then
                printf 'CORE_BLUE_IMAGE=%s\nCORE_GREEN_IMAGE=%s\n' "$IMAGEM_A" "$IMAGEM_A"
            else
                printf '%s_BLUE_IMAGE=metro-testes-nao-usada:%s\n%s_GREEN_IMAGE=metro-testes-nao-usada:%s\n' \
                    "$s" "$ETIQUETA" "$s" "$ETIQUETA"
            fi
        done
        for base in CORE_DB BILHETES_DB NOTIFICACOES_DB KEYCLOAK_DB; do
            printf '%s_USER=metro\n%s_NAME=metro\n%s_PASSWORD=%s\n' "$base" "$base" "$base" "$(openssl rand -hex 24)"
        done
        printf 'RABBITMQ_DEFAULT_USER=metro\nRABBITMQ_DEFAULT_PASS=%s\n' "$(openssl rand -hex 24)"
        printf 'KEYCLOAK_ADMIN_USER=admin\nKEYCLOAK_ADMIN_PASSWORD=%s\n' "$(openssl rand -hex 24)"
    } >"$AMBIENTE"
)

# --- Imagens A, B e C ---
falha_preparacao() {
    cat "$TMP/preparacao.log" >&2 2>/dev/null || true
    echo "Preparação: $*" >&2
    exit 1
}

docker build -q --target final --label "$LABEL" --build-arg "APP_COMMIT_SHA=$SHA_A" \
    -t "$IMAGEM_A" "$REPO/services/core" >"$TMP/preparacao.log" 2>&1 ||
    falha_preparacao "não foi possível construir a imagem A."
printf 'FROM %s\nENV APP_COMMIT_SHA=%s\n' "$IMAGEM_A" "$SHA_B" |
    docker build -q --label "$LABEL" -t "$IMAGEM_B" - >"$TMP/preparacao.log" 2>&1 ||
    falha_preparacao "não foi possível construir a imagem B."
# C arranca mas nunca responde (como uma versão que encrava no arranque): o healthcheck nunca
# passa e o "up --wait" do bluegreen.sh esgota a espera, com tráfego a passar durante esse tempo
printf 'FROM %s\nCMD ["python", "-c", "import time; time.sleep(3600)"]\n' "$IMAGEM_B" |
    docker build -q --label "$LABEL" -t "$IMAGEM_C" - >"$TMP/preparacao.log" 2>&1 ||
    falha_preparacao "não foi possível construir a imagem C."

# --- Ambiente inicial: core-blue com A ativo ---
bash "$BLUEGREEN" --gerar-inicial --pasta "$PASTA" >"$TMP/preparacao.log" 2>&1 ||
    falha_preparacao "o --gerar-inicial falhou."
timeout 240 docker compose "${COMPOSE[@]}" up -d --wait --wait-timeout 120 nginx core-db rabbitmq \
    >"$TMP/preparacao.log" 2>&1 || falha_preparacao "o nginx, o core-db ou o rabbitmq não ficaram prontos."
timeout 120 bash "$REPO/deploy/dev/migrar.sh" --servico core --pasta "$TMP/migracoes" -- "${COMPOSE[@]}" \
    >"$TMP/preparacao.log" 2>&1 || falha_preparacao "as migrações iniciais falharam."
timeout 180 docker compose "${COMPOSE[@]}" up -d --no-deps --wait --wait-timeout 120 core-blue \
    >"$TMP/preparacao.log" 2>&1 || falha_preparacao "o core-blue não ficou pronto."
PORTA=$(compose port nginx 8080 | tr -d '\r' | awk -F: 'END { print $NF }')
[[ "$PORTA" =~ ^[0-9]+$ ]] || falha_preparacao "não encontrei a porta do nginx."
URL="http://127.0.0.1:${PORTA}"
for ((i = 1; i <= 30; i++)); do
    if curl -fsS --max-time 5 "$URL/api/core/version" 2>/dev/null | jq -e ".commit == \"$SHA_A\"" >/dev/null 2>&1; then
        break
    fi
    ((i < 30)) || falha_preparacao "o nginx não chegou ao core-blue com a versão A."
    sleep 1
done

# --- Auxiliares ---
: >"$TMP/falhas"

falhar() {
    {
        echo "Caso ${CASO}: $*"
        echo "  Saída do bluegreen.sh:"
        sed 's/^/    /' "$TMP/saida" 2>/dev/null || true
    } >>"$TMP/falhas"
}

igual() {
    local descricao=$1 esperado=$2 obtido=$3
    [[ "$esperado" == "$obtido" ]] || falhar "${descricao}: esperado '${esperado}', obtido '${obtido}'"
}

psql_core() {
    # As variáveis expandem-se dentro do contentor (as dele), não aqui
    # shellcheck disable=SC2016
    timeout 15 docker compose "${COMPOSE[@]}" exec -T core-db \
        sh -c 'exec psql -X -q -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At'
}

# Python dentro de uma cor do Core (tem o pika e o RABBITMQ_URL, que nunca sai do contentor).
# Sem o aviso de obsoleto do BlockingConnection no pika 1.5.0 (ver CLAUDE.md, "pika").
python_core() {
    timeout 30 docker compose "${COMPOSE[@]}" exec -T "$1" python -W ignore::DeprecationWarning -
}

# Tráfego contínuo pelo nginx até haver o ficheiro "parar". Uma linha por pedido: o código
# HTTP, ou "ligacao_<código do curl>" sem resposta (ligação recusada, tempo esgotado, ...).
trafego() {
    local caminho n=0 codigo rc
    while [[ ! -f "$TMP/parar" ]]; do
        if ((n % 2 == 0)); then caminho=/api/core/health; else caminho=/api/core/linhas; fi
        n=$((n + 1))
        rc=0
        codigo=$(curl -s -o /dev/null -w '%{http_code}' --max-time 5 "${URL}${caminho}") || rc=$?
        if [[ "$rc" -ne 0 || "$codigo" == 000 ]]; then
            echo "ligacao_${rc}"
        else
            echo "$codigo"
        fi
    done >"$TMP/trafego"
}

# Linhas novas no outbox enquanto a troca corre (10 de cada vez)
inserir_outbox() {
    while [[ ! -f "$TMP/parar" ]]; do
        psql_core >/dev/null 2>>"$TMP/outbox.erros" <<'SQL' || true
INSERT INTO outbox (tipo, conteudo)
SELECT 'PerturbacaoAlterada',
       jsonb_build_object('tipo', 'PerturbacaoAlterada', 'correlation_id', gen_random_uuid()::text,
                          'dados', jsonb_build_object('teste', 'bluegreen'))
FROM generate_series(1, 10);
SQL
        sleep 1
    done
}

# Corre o bluegreen.sh com tráfego contínuo; $RC é o código de saída e $TRAFEGO o resumo
correr_com_trafego() {
    rm -f "$TMP/parar"
    trafego &
    PID_TRAFEGO=$!
    RC=0
    timeout 400 bash "$BLUEGREEN" --pasta "$PASTA" --projeto "$PROJETO" --compose-extra "$DIR/teste.yml" \
        --registo "$REGISTO" --imagem-local --quem testes --url-local "$URL" \
        --tentativas 5 --intervalo 1 --espera 60 --observar "$OBSERVAR" "$@" >"$TMP/saida" 2>&1 || RC=$?
    parar_fundo
    local total erros detalhe
    total=$(wc -l <"$TMP/trafego" | tr -d ' ')
    erros=$(grep -cv '^2[0-9][0-9]$' "$TMP/trafego" || true)
    detalhe=$(sort "$TMP/trafego" | uniq -c | awk '{ printf "%s%s: %s", (NR > 1 ? ", " : ""), $2, $1 }')
    TRAFEGO="${total} pedidos, ${erros} erros (${detalhe})"
    [[ "$total" -ge "$MINIMO_PEDIDOS" ]] ||
        falhar "só ${total} pedidos durante a operação (mínimo ${MINIMO_PEDIDOS}): o '0 erros' não teria significado"
    igual "erros no tráfego (${detalhe})" "0" "$erros"
}

cor_ativa() {
    awk '/^    server core-(blue|green):8000 resolve;$/ { sub(/^    server core-/, ""); sub(/:8000 resolve;$/, ""); print }' \
        "$PASTA/nginx/cores/ativas.conf"
}

versao_pela_frente() {
    curl -fsS --max-time 5 "$URL/api/core/version" 2>/dev/null | jq -r '.commit' 2>/dev/null || echo "sem resposta"
}

a_correr() {
    compose ps --status running --format '{{.Service}}' core-blue core-green 2>/dev/null |
        tr -d '\r' | sort | paste -sd, -
}

linha_do_historico() {
    tail -n 1 "$PASTA/historico-promocoes.jsonl" 2>/dev/null |
        jq -r '[.acao, .resultado, .cor_anterior, .cor_nova, .sha_anterior, .sha_novo] | join(" ")' 2>/dev/null ||
        echo "sem linha"
}

linhas_do_historico() {
    if [[ -f "$PASTA/historico-promocoes.jsonl" ]]; then
        wc -l <"$PASTA/historico-promocoes.jsonl" | tr -d ' '
    else
        echo 0
    fi
}

estado_final() {
    local cor=$1 sha=$2 correr=$3
    igual "cor ativa no ativas.conf" "$cor" "$(cor_ativa)"
    igual "versão pelo nginx" "$sha" "$(versao_pela_frente)"
    igual "cores a correr" "$correr" "$(a_correr)"
}

# --- Casos ---

caso_a() {
    local fila=metro-testes-bluegreen linhas publicadas mensagens unicas em_falta
    python_core core-blue >/dev/null <<PY
import os, pika
ligacao = pika.BlockingConnection(pika.URLParameters(os.environ["RABBITMQ_URL"]))
canal = ligacao.channel()
canal.exchange_declare("metro.eventos", "topic", durable=True)
canal.queue_declare("$fila")
canal.queue_bind("$fila", "metro.eventos", "core.#")
ligacao.close()
PY
    rm -f "$TMP/parar"
    inserir_outbox &
    PID_OUTBOX=$!
    correr_com_trafego --servico core --sha "$SHA_B" --migracoes "$TMP/migracoes"
    igual "código de saída" "0" "$RC"
    estado_final green "$SHA_B" core-green
    igual "histórico" "troca sucesso blue green $SHA_A $SHA_B" "$(linha_do_historico)"

    # Outbox: tudo publicado, e cada linha chegou à fila pelo menos uma vez
    for ((i = 1; i <= 30; i++)); do
        [[ "$(psql_core <<<"SELECT count(*) FROM outbox WHERE publicado_em IS NULL;")" != 0 ]] || break
        sleep 1
    done
    linhas=$(psql_core <<<"SELECT count(*) FROM outbox;")
    publicadas=$(psql_core <<<"SELECT count(*) FROM outbox WHERE publicado_em IS NOT NULL;")
    [[ "$linhas" -gt 0 ]] || falhar "nenhuma linha inserida no outbox durante a troca"
    igual "linhas do outbox publicadas" "$linhas" "$publicadas"
    python_core core-green >"$TMP/mensagens" <<PY
import os, pika
ligacao = pika.BlockingConnection(pika.URLParameters(os.environ["RABBITMQ_URL"]))
canal = ligacao.channel()
while True:
    metodo, propriedades, _ = canal.basic_get("$fila", auto_ack=True)
    if metodo is None:
        break
    print(propriedades.message_id)
canal.queue_delete("$fila")
ligacao.close()
PY
    tr -d '\r' <"$TMP/mensagens" | sort >"$TMP/mensagens.ord"
    psql_core <<<"SELECT evento_id FROM outbox ORDER BY 1;" | tr -d '\r' | sort >"$TMP/linhas.ord"
    mensagens=$(wc -l <"$TMP/mensagens.ord" | tr -d ' ')
    unicas=$(sort -u "$TMP/mensagens.ord" | wc -l | tr -d ' ')
    em_falta=$(comm -23 "$TMP/linhas.ord" <(sort -u "$TMP/mensagens.ord") | wc -l | tr -d ' ')
    igual "linhas do outbox sem mensagem na fila" "0" "$em_falta"
    OUTBOX="outbox: ${linhas} linhas, ${mensagens} mensagens na fila, $((mensagens - unicas)) duplicados"
}

caso_b1() {
    correr_com_trafego --servico core --sha "$SHA_C" --migracoes "$TMP/migracoes"
    igual "código de saída" "1" "$RC"
    estado_final green "$SHA_B" core-green
    igual "histórico" "troca falhou_antes_da_troca green blue $SHA_B $SHA_C" "$(linha_do_historico)"
    igual "linha CORE_BLUE_IMAGE reposta" "$IMAGEM_A" \
        "$(awk 'index($0, "CORE_BLUE_IMAGE=") == 1 { print substr($0, 17) }' "$AMBIENTE")"
}

caso_b2() {
    correr_com_trafego --servico core --sha "$SHA_A" --migracoes "$TMP/migracoes" --simular-falha
    igual "código de saída" "1" "$RC"
    estado_final green "$SHA_B" core-green
    igual "histórico" "troca rollback green blue $SHA_B $SHA_A" "$(linha_do_historico)"
    grep -q "nginx: core -> core-blue" "$TMP/saida" || falhar "a troca para core-blue não chegou a acontecer"
    grep -q "nginx: core -> core-green" "$TMP/saida" || falhar "o rollback não voltou o nginx para core-green"
}

caso_c() {
    correr_com_trafego --servico core --rollback
    igual "código de saída" "0" "$RC"
    estado_final blue "$SHA_A" core-blue
    igual "histórico" "rollback_manual sucesso green blue $SHA_B $SHA_A" "$(linha_do_historico)"
}

CASOS=(a b1 b2 c)
OK=0
for CASO in "${CASOS[@]}"; do
    antes=$(wc -l <"$TMP/falhas")
    historico_antes=$(linhas_do_historico)
    : >"$TMP/saida"
    TRAFEGO="sem tráfego"
    OUTBOX=""
    set +e
    "caso_${CASO}"
    rc=$?
    set -e
    parar_fundo
    [[ $rc -eq 0 ]] || falhar "erro inesperado no próprio teste (código ${rc})"
    igual "linhas novas no histórico" "1" "$(($(linhas_do_historico) - historico_antes))"
    echo "Caso ${CASO}: ${TRAFEGO}${OUTBOX:+; ${OUTBOX}}"
    depois=$(wc -l <"$TMP/falhas")
    [[ "$antes" -ne "$depois" ]] || OK=$((OK + 1))
done

if [[ -s "$TMP/falhas" ]]; then
    cat "$TMP/falhas" >&2
    echo "FALHOU: ${OK}/${#CASOS[@]} casos OK" >&2
    exit 1
fi
echo "OK ${#CASOS[@]}/${#CASOS[@]}"
