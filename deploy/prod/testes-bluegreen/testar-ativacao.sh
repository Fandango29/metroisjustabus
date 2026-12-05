#!/usr/bin/env bash
# Prova da ativação do blue-green e das migrações em produção (arrancar.sh, preparar-migracoes.sh
# e bluegreen.sh; issues #76 e #77), fora de produção.
#
# Uso, em qualquer pasta (Linux ou Git Bash no Windows; precisa de docker, git, jq, curl, openssl):
#   bash deploy/prod/testes-bluegreen/testar-ativacao.sh
#   ATIVACAO_ETIQUETA=ativacao-metrodev ATIVACAO_REPO=<clone> bash <cópia>/deploy/prod/testes-bluegreen/testar-ativacao.sh
#
# ATIVACAO_REPO é um repositório Git com o histórico (por omissão, o deste ficheiro): o estado de
# partida sai do commit 56eae29 e o caso e usa o commit anterior ao d477bf2 (#76).
#
# Estado de partida (a produção antes da ativação): o docker-compose.yml, o nginx e o realm do
# commit 56eae29 (serviços sem cor e initdb.d), com o init-db do Core (01 a 03) e só o 01 do
# Bilhetes, como o volume de produção. Tudo num projeto próprio (-p metro-testes-ativacao-<pid>)
# com a sobreposição teste-ativacao.yml (label metro.testes=<ATIVACAO_ETIQUETA>, nginx só em
# 127.0.0.1), um .env falso e passwords geradas aqui. Nunca usa o projeto de dev nem a produção,
# e não lê nenhum .env real. Dados semeados por psql e um hash por tabela antes da ativação.
#
# Imagens locais (nunca enviadas para nenhum registo), com SHAs falsos: core A e C (C arranca mas
# nunca responde), bilhetes A e B (o mesmo código), notificações A e web A.
#
# Casos, todos com tráfego contínuo pelo nginx (/api/core/linhas, /api/bilhetes/tipos-bilhete,
# /api/notificacoes/health e /), com pedidos, erros, a maior janela de erros e os códigos por rota
# (0 erros em todas as rotas, exceto durante o arranque dos casos a e d: ver ROTAS_SEM_BASE):
#   (a) ativação (arrancar.sh novo);
#   (b) troca do bilhetes A -> B como o workflow (preparar-migracoes.sh e bluegreen.sh);
#   (c) arranque outra vez com os SHAs em produção;
#   (d) falha na ativação (core C), num estado de partida novo;
#   (e) preparar-migracoes.sh com um SHA anterior à #76;
#   (f) HTTPS (#106, só em Linux e fora do root): certificado autoassinado gerado aqui; o arrancar.sh
#       recusa a chave 644, e depois arranca com https://: 301 na porta de HTTP, /health em HTTP,
#       200 em HTTPS com --cacert, nginx com o UID do dono da chave e o grupo 0, e o
#       urls-cliente-web.sh (muda os URLs do cliente web e, outra vez, não muda nada).
#
# Limpeza no fim, também quando falha: "down -v" dos projetos, as imagens e a pasta temporária.
# No início, apaga os restos de execuções anteriores com a mesma label.
#
# Saída: uma linha por caso com os totais, e "OK n/n" (ou as falhas).

set -euo pipefail

DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
PROD=$(cd "$DIR/.." && pwd)
REPO=$(cd "$PROD/../.." && pwd)
ARRANCAR="$PROD/arrancar.sh"
BLUEGREEN="$PROD/bluegreen.sh"
PREPARAR="$PROD/preparar-migracoes.sh"
ETIQUETA=${ATIVACAO_ETIQUETA:-ativacao-local}
[[ "$ETIQUETA" =~ ^[a-z0-9-]+$ ]] || { echo "ATIVACAO_ETIQUETA inválida: $ETIQUETA" >&2; exit 1; }
export ATIVACAO_ETIQUETA="$ETIQUETA"

# Porta do nginx para as rotas em HTTP (8080 do contentor), escolhida aqui ao acaso e livre, só em
# 127.0.0.1. Tem de ser fixa durante a prova: a ativação recria o nginx (o compose novo tem o
# "user" e as portas novas), e uma porta escolhida pelo Docker mudava com ele, deixando o
# --url-local e o tráfego a apontar para uma porta morta (#106).
ATIVACAO_PORTA_HTTP=""
for _ in $(seq 1 50); do
    candidata=$((20000 + RANDOM % 30000))
    if ! (exec 3<>"/dev/tcp/127.0.0.1/${candidata}") 2>/dev/null; then
        ATIVACAO_PORTA_HTTP=$candidata
        break
    fi
done
[[ "$ATIVACAO_PORTA_HTTP" =~ ^[0-9]+$ ]] || { echo "Não encontrei uma porta local livre." >&2; exit 1; }
export ATIVACAO_PORTA_HTTP
LABEL="metro.testes=${ETIQUETA}"
REPO_GIT=${ATIVACAO_REPO:-$REPO}
COMMIT_PARTIDA=56eae29
COMMIT_76=d477bf2
MINIMO_PEDIDOS=100
# As duas primeiras dependem de uma base que a ativação recria (core-db e bilhetes-db). As outras
# duas (ROTAS_SEM_BASE) só dependem do nginx, que a ativação também recria uma vez (#106: o compose
# novo tem outras portas, o "user" e o volume dos certificados). Nos casos a e d, durante o
# arranque, a janela de erros é medida e mostrada em todas as rotas, e nas rotas sem base não pode
# passar de JANELA_MAXIMA_NGINX segundos; nos outros casos exige-se 0 erros em todas as rotas.
ROTAS=(/api/core/linhas /api/bilhetes/tipos-bilhete /api/notificacoes/health /)
ROTAS_SEM_BASE=(/api/notificacoes/health /)
JANELA_MAXIMA_NGINX=10
IMAGEM_POSTGRES=postgres:16.16

for comando in docker git jq curl openssl awk timeout; do
    command -v "$comando" >/dev/null || { echo "Falta o comando '${comando}'." >&2; exit 1; }
done

PROJETO="metro-testes-ativacao-$$"
PROJETO_D="${PROJETO}-d"
REGISTO="${PROJETO}/metroisjustabus"
TMP=$(mktemp -d)
EXTRA="$DIR/teste-ativacao.yml"
EXTRA_CORES="$DIR/teste-ativacao-cores.yml"
PID_TRAFEGO=""

declare -A SHA=()
for nome in core_a core_c bilhetes_a bilhetes_b notificacoes_a web_a; do
    SHA[$nome]=$(openssl rand -hex 20)
done
imagem() { printf '%s-%s:%s' "$REGISTO" "$1" "${SHA[$2]}"; }

# Passwords falsas, geradas aqui; o arrancar.sh lê-as do ambiente, como no workflow
for segredo in PROD_CORE_DB_PASSWORD PROD_BILHETES_DB_PASSWORD PROD_NOTIFICACOES_DB_PASSWORD \
    PROD_KEYCLOAK_DB_PASSWORD PROD_RABBITMQ_PASSWORD PROD_KEYCLOAK_ADMIN_PASSWORD; do
    export "$segredo=$(openssl rand -hex 24)"
done

# --- Compose de um projeto de teste: $1 projeto, $2 pasta; "antigo" ou "novo" em $3 ---
args_compose() {
    local projeto=$1 pasta=$2 modo=$3
    if [[ "$modo" == antigo ]]; then
        printf '%s\n' -p "$projeto" --env-file "$pasta/.env" -f "$pasta/docker-compose.yml" -f "$EXTRA"
    else
        printf '%s\n' -p "$projeto" --env-file "$pasta/.env" -f "$pasta/docker-compose.yml" \
            -f "$pasta/docker-compose.cores.yml" -f "$EXTRA" -f "$EXTRA_CORES"
    fi
}

parar_trafego() {
    : >"$TMP/parar" 2>/dev/null || true
    [[ -z "$PID_TRAFEGO" ]] || wait "$PID_TRAFEGO" 2>/dev/null || true
    PID_TRAFEGO=""
    rm -f "$TMP/parar"
}

descer() {
    local projeto=$1 pasta=$2
    [[ -f "$pasta/.env" ]] || return 0
    # Com os ficheiros que existirem (antes ou depois da ativação); -p sempre explícito
    local -a args=(-p "$projeto" --env-file "$pasta/.env" -f "$pasta/docker-compose.yml")
    [[ ! -f "$pasta/docker-compose.cores.yml" ]] || args+=(-f "$pasta/docker-compose.cores.yml")
    args+=(-f "$EXTRA")
    [[ ! -f "$pasta/docker-compose.cores.yml" ]] || args+=(-f "$EXTRA_CORES")
    (cd "$TMP" && timeout 180 docker compose "${args[@]}" down -v --remove-orphans >/dev/null 2>&1) || true
}

limpar() {
    parar_trafego
    descer "$PROJETO" "$TMP/prod"
    descer "$PROJETO_D" "$TMP/prod-d"
    # Restos com a label (contentores, volumes e redes destes projetos)
    docker ps -aq --filter "label=$LABEL" | xargs -r docker rm -fv >/dev/null 2>&1 || true
    docker volume ls -q --filter "label=$LABEL" | xargs -r docker volume rm >/dev/null 2>&1 || true
    docker network ls -q --filter "label=$LABEL" | xargs -r docker network rm >/dev/null 2>&1 || true
    docker image ls -q --filter "label=$LABEL" | sort -u | xargs -r docker image rm -f >/dev/null 2>&1 || true
    rm -rf "$TMP"
}
trap limpar EXIT

# Restos de execuções anteriores com esta label (só contentores, volumes, redes e imagens dos testes)
docker ps -aq --filter "label=$LABEL" | xargs -r docker rm -fv >/dev/null
docker volume ls -q --filter "label=$LABEL" | xargs -r docker volume rm >/dev/null
docker network ls -q --filter "label=$LABEL" | xargs -r docker network rm >/dev/null
docker image ls -q --filter "label=$LABEL" | sort -u | xargs -r docker image rm -f >/dev/null 2>&1 || true

falha_preparacao() {
    tail -n 60 "$TMP/preparacao.log" >&2 2>/dev/null || true
    echo "Preparação: $*" >&2
    exit 1
}
: >"$TMP/preparacao.log"

# --- Commits do repositório ---
SHA_PARTIDA=$(git -C "$REPO_GIT" rev-parse --verify --quiet "${COMMIT_PARTIDA}^{commit}") ||
    falha_preparacao "o repositório ${REPO_GIT} não tem o commit ${COMMIT_PARTIDA} (ATIVACAO_REPO com o histórico)."
SHA_ANTES_76=$(git -C "$REPO_GIT" rev-parse --verify --quiet "${COMMIT_76}^^{commit}") ||
    falha_preparacao "o repositório ${REPO_GIT} não tem o commit anterior ao ${COMMIT_76}."
SHA_HEAD=$(git -C "$REPO_GIT" rev-parse HEAD)
mkdir -p "$TMP/partida"
git -C "$REPO_GIT" archive --format=tar "$SHA_PARTIDA" deploy/prod/docker-compose.yml deploy/prod/nginx \
    deploy/dev/init-db deploy/dev/init-db-bilhetes/01-bilhetes.sql deploy/dev/init-db-notificacoes \
    deploy/dev/keycloak/realm-metroisjustabus.json | tar -x -C "$TMP/partida" ||
    falha_preparacao "não foi possível extrair o estado de partida de ${COMMIT_PARTIDA}."

# --- Imagens ---
construir() {
    local servico=$1 nome=$2
    docker build -q --target final --label "$LABEL" --build-arg "APP_COMMIT_SHA=${SHA[$nome]}" \
        -t "$(imagem "$servico" "$nome")" "$REPO/services/$servico" >>"$TMP/preparacao.log" 2>&1 ||
        falha_preparacao "não foi possível construir a imagem ${servico} (${nome})."
}
echo "A construir as imagens (core, bilhetes, notificações e web)"
construir core core_a
construir bilhetes bilhetes_a
construir notificacoes notificacoes_a
construir web web_a
printf 'FROM %s\nENV APP_COMMIT_SHA=%s\n' "$(imagem bilhetes bilhetes_a)" "${SHA[bilhetes_b]}" |
    docker build -q --label "$LABEL" -t "$(imagem bilhetes bilhetes_b)" - >>"$TMP/preparacao.log" 2>&1 ||
    falha_preparacao "não foi possível construir a imagem bilhetes B."
# C arranca mas nunca responde (como uma versão que encrava no arranque): nunca fica saudável
printf 'FROM %s\nENV APP_COMMIT_SHA=%s\nCMD ["python", "-c", "import time; time.sleep(3600)"]\n' \
    "$(imagem core core_a)" "${SHA[core_c]}" |
    docker build -q --label "$LABEL" -t "$(imagem core core_c)" - >>"$TMP/preparacao.log" 2>&1 ||
    falha_preparacao "não foi possível construir a imagem core C."

# --- Estado de partida: $1 projeto, $2 pasta. Escreve a porta do nginx em $PORTA ---
partida() {
    local projeto=$1 pasta=$2 i
    local -a compose
    mkdir -p "$pasta/nginx" "$pasta/keycloak" "$pasta/init-db" "$pasta/init-db-bilhetes" "$pasta/init-db-notificacoes"
    cp "$TMP/partida/deploy/prod/docker-compose.yml" "$pasta/"
    cp -r "$TMP/partida/deploy/prod/nginx/." "$pasta/nginx/"
    cp "$TMP/partida/deploy/dev/init-db/"*.sql "$pasta/init-db/"
    cp "$TMP/partida/deploy/dev/init-db-bilhetes/"*.sql "$pasta/init-db-bilhetes/"
    cp "$TMP/partida/deploy/dev/init-db-notificacoes/"*.sql "$pasta/init-db-notificacoes/"
    jq --arg url "http://127.0.0.1" '
        .clients |= map(if .clientId == "web" then .redirectUris = [$url + "/*"] | .webOrigins = [$url] else . end)' \
        "$TMP/partida/deploy/dev/keycloak/realm-metroisjustabus.json" >"$pasta/keycloak/realm-metroisjustabus.json"
    chmod -R a+rX "$pasta"
    # .env como o do arrancar.sh de antes da ativação (sem cores)
    (
        umask 077
        printf '%s\n' \
            "CORE_IMAGE=$(imagem core core_a)" \
            "BILHETES_IMAGE=$(imagem bilhetes bilhetes_a)" \
            "NOTIFICACOES_IMAGE=$(imagem notificacoes notificacoes_a)" \
            "WEB_IMAGE=$(imagem web web_a)" \
            "URL_PUBLICO=http://127.0.0.1" \
            "CORE_DB_USER=core" "CORE_DB_PASSWORD=${PROD_CORE_DB_PASSWORD}" "CORE_DB_NAME=core" \
            "BILHETES_DB_USER=bilhetes" "BILHETES_DB_PASSWORD=${PROD_BILHETES_DB_PASSWORD}" "BILHETES_DB_NAME=bilhetes" \
            "NOTIFICACOES_DB_USER=notificacoes" "NOTIFICACOES_DB_PASSWORD=${PROD_NOTIFICACOES_DB_PASSWORD}" \
            "NOTIFICACOES_DB_NAME=notificacoes" \
            "KEYCLOAK_DB_USER=keycloak" "KEYCLOAK_DB_PASSWORD=${PROD_KEYCLOAK_DB_PASSWORD}" "KEYCLOAK_DB_NAME=keycloak" \
            "RABBITMQ_DEFAULT_USER=metro" "RABBITMQ_DEFAULT_PASS=${PROD_RABBITMQ_PASSWORD}" \
            "KEYCLOAK_ADMIN_USER=admin" "KEYCLOAK_ADMIN_PASSWORD=${PROD_KEYCLOAK_ADMIN_PASSWORD}" >"$pasta/.env"
    )
    mapfile -t compose < <(args_compose "$projeto" "$pasta" antigo)
    timeout 600 docker compose "${compose[@]}" up -d --wait --wait-timeout 420 \
        >>"$TMP/preparacao.log" 2>&1 || falha_preparacao "o estado de partida (${projeto}) não ficou pronto."
    PORTA=$ATIVACAO_PORTA_HTTP
    for ((i = 1; i <= 60; i++)); do
        if curl -fsS --max-time 5 "http://127.0.0.1:${PORTA}/api/bilhetes/version" 2>/dev/null |
            jq -e ".commit == \"${SHA[bilhetes_a]}\"" >/dev/null 2>&1 &&
            curl -fsS --max-time 5 "http://127.0.0.1:${PORTA}/api/core/linhas" >/dev/null 2>&1; then
            break
        fi
        ((i < 60)) || falha_preparacao "o nginx não chegou aos serviços sem cor (${projeto})."
        sleep 2
    done
}

# --- Auxiliares (sobre o projeto e a pasta do caso em curso: P_PROJETO, P_PASTA, URL) ---
: >"$TMP/falhas"
: >"$TMP/saida"

falhar() {
    {
        echo "Caso ${CASO}: $*"
        echo "  Saída do último script:"
        tail -n 40 "$TMP/saida" 2>/dev/null | sed 's/^/    /' || true
    } >>"$TMP/falhas"
}

igual() {
    local descricao=$1 esperado=$2 obtido=$3
    [[ "$esperado" == "$obtido" ]] || falhar "${descricao}: esperado '${esperado}', obtido '${obtido}'"
}

compose_novo() {
    local -a args
    mapfile -t args < <(args_compose "$P_PROJETO" "$P_PASTA" novo)
    timeout 60 docker compose "${args[@]}" "$@"
}

compose_antigo() {
    local -a args
    mapfile -t args < <(args_compose "$P_PROJETO" "$P_PASTA" antigo)
    timeout 60 docker compose "${args[@]}" "$@"
}

# psql na base $1 (o compose antigo chega para o exec: só usa o projeto e o serviço)
psql_base() {
    # As variáveis expandem-se dentro do contentor (as dele), não aqui
    # shellcheck disable=SC2016
    compose_antigo exec -T "$1" sh -c 'exec psql -X -q -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At' |
        tr -d '\r'
}

# Hash por tabela, só com as colunas guardadas em $TMP/colunas.<base> (as de antes da ativação).
# No bilhetes, sem o inicio_validade e o fim_validade (o 03 escreve-os; verificados à parte).
guardar_colunas() {
    local base=$1
    psql_base "$base" >"$TMP/colunas.$base" <<'SQL'
SELECT table_name, string_agg(column_name, ',' ORDER BY column_name)
FROM information_schema.columns
WHERE table_schema = 'public'
  AND NOT (table_name = 'bilhetes' AND column_name IN ('inicio_validade', 'fim_validade'))
GROUP BY table_name ORDER BY table_name;
SQL
}

hashes() {
    local base=$1 tabela colunas sql=""
    while IFS='|' read -r tabela colunas; do
        [[ -n "$tabela" ]] || continue
        sql+="${sql:+ UNION ALL }SELECT '${tabela}', md5(coalesce(string_agg(l, E'\\n' ORDER BY l), '')) FROM (SELECT (SELECT jsonb_object_agg(k, v) FROM jsonb_each(to_jsonb(t)) AS e(k, v) WHERE k = ANY (string_to_array('${colunas}', ',')))::text AS l FROM \"${tabela}\" AS t) AS s"
    done <"$TMP/colunas.$base"
    psql_base "$base" <<<"${sql};"
}

semear() {
    psql_base core-db >/dev/null <<'SQL'
INSERT INTO linhas (id, nome) VALUES ('LPROVA', 'Linha da prova');
INSERT INTO paragens (id, nome) VALUES ('PPROVA', 'Paragem da prova');
SQL
    psql_base bilhetes-db >/dev/null <<'SQL'
INSERT INTO tipos_bilhete (id, nome, preco_centimos, validade_tipo, validade_minutos, viagens, condicoes)
VALUES ('PROVA_VIAGENS', 'Tipo da prova (viagens)', 200, 'minutos', 90, 2, 'Prova da ativação.'),
       ('PROVA_PASSE', 'Tipo da prova (passe)', 500, 'minutos', 1440, NULL, 'Prova da ativação.');
INSERT INTO bilhetes (codigo, tipo_id, passageiro_id, viagens_restantes, preco_pago_centimos,
                      chave_idempotencia, comprado_em)
VALUES ('prova-viagens', 'PROVA_VIAGENS', 'passageiro-prova', 2, 200, 'prova-1', '2026-11-15T10:00:00Z'),
       ('prova-passe', 'PROVA_PASSE', 'passageiro-prova', NULL, 500, 'prova-2', '2026-11-16T10:00:00Z');
SQL
    for base in core-db bilhetes-db notificacoes-db; do
        guardar_colunas "$base"
        hashes "$base" >"$TMP/hashes-antes.$base"
    done
}

# Tráfego contínuo pelo nginx até haver o ficheiro "parar". Uma linha por pedido:
# "<instante> <rota> <código HTTP ou ligacao_<código do curl>>"
trafego() {
    local n=0 rota codigo rc
    # O EPOCHREALTIME usa o separador decimal do locale: com ponto, o awk lê-o
    LC_NUMERIC=C
    while [[ ! -f "$TMP/parar" ]]; do
        rota=${ROTAS[$((n % ${#ROTAS[@]}))]}
        n=$((n + 1))
        rc=0
        codigo=$(curl -s -o /dev/null -w '%{http_code}' --max-time 5 "${URL}${rota}") || rc=$?
        if [[ "$rc" -ne 0 || "$codigo" == 000 ]]; then
            codigo="ligacao_${rc}"
        fi
        printf '%s %s %s\n' "$EPOCHREALTIME" "$rota" "$codigo"
    done >"$TMP/trafego"
}

iniciar_trafego() {
    rm -f "$TMP/parar"
    : >"$TMP/trafego"
    trafego &
    PID_TRAFEGO=$!
}

# Pára o tráfego depois de cada rota ter pelo menos MINIMO_PEDIDOS (no máximo mais 90 s)
terminar_trafego() {
    local fim=$((SECONDS + 90)) minimo
    while ((SECONDS < fim)); do
        minimo=$(awk -v n="${#ROTAS[@]}" '{ c[$2]++ } END { m = -1; k = 0; for (r in c) { k++; if (m < 0 || c[r] < m) m = c[r] } print (k < n ? 0 : m) }' "$TMP/trafego")
        ((minimo < MINIMO_PEDIDOS)) || break
        sleep 1
    done
    parar_trafego
}

# Resumo do tráfego por rota: "rota pedidos erros janela_s códigos" (janela: a maior sequência de
# erros, do primeiro erro ao pedido certo seguinte; códigos: "<código>x<n>" dos erros, separados por
# vírgulas, ou "-": um ligacao_7 é o nginx sem ninguém na porta, um 502 é o serviço atrás dele)
resumo_trafego() {
    awk '
        { t = $1; r = $2; ok = ($3 ~ /^2[0-9][0-9]$/) }
        { pedidos[r]++ }
        !ok { erros[r]++; codigos[r, $3]++; if (!(r in inicio)) inicio[r] = t; ultimo[r] = t }
        ok && (r in inicio) { j = t - inicio[r]; if (j > janela[r]) janela[r] = j; delete inicio[r] }
        END {
            for (r in inicio) { j = ultimo[r] - inicio[r]; if (j > janela[r]) janela[r] = j }
            for (k in codigos) {
                split(k, p, SUBSEP)
                lista[p[1]] = lista[p[1]] (lista[p[1]] == "" ? "" : ",") p[2] "x" codigos[k]
            }
            for (r in pedidos)
                printf "%s %d %d %.1f %s\n", r, pedidos[r], erros[r] + 0, janela[r] + 0, (r in lista ? lista[r] : "-")
        }' "$TMP/trafego" | sort
}

# Verifica o tráfego: pelo menos MINIMO_PEDIDOS por rota e 0 erros em todas as rotas. Com
# "ativacao" em $1 (casos a e d, durante o arranque), a janela de erros é medida e mostrada em vez
# de se exigir 0: nas rotas sem base (a recriação do nginx) não pode passar de JANELA_MAXIMA_NGINX
# segundos; nas rotas com base (a recriação das bases) não tem máximo. Escreve o texto em $TRAFEGO.
verificar_trafego() {
    local modo=${1:-}
    local rota pedidos erros janela codigos texto=""
    for rota in "${ROTAS[@]}"; do
        read -r _ pedidos erros janela codigos < <(resumo_trafego | awk -v r="$rota" '$1 == r' || true)
        pedidos=${pedidos:-0}
        erros=${erros:-0}
        janela=${janela:-0.0}
        texto+="${texto:+; }${rota} ${pedidos} pedidos, ${erros} erros"
        [[ "$erros" == 0 ]] || texto+=" (janela ${janela} s: ${codigos})"
        [[ "$pedidos" -ge "$MINIMO_PEDIDOS" ]] ||
            falhar "${rota}: só ${pedidos} pedidos (mínimo ${MINIMO_PEDIDOS}): o '0 erros' não teria significado"
        if [[ "$modo" != ativacao ]]; then
            igual "erros em ${rota}" "0" "$erros"
        elif printf '%s\n' "${ROTAS_SEM_BASE[@]}" | grep -qxF -- "$rota"; then
            awk -v j="$janela" -v m="$JANELA_MAXIMA_NGINX" 'BEGIN { exit !(j <= m) }' ||
                falhar "${rota}: janela de erros de ${janela} s (máximo ${JANELA_MAXIMA_NGINX} s, a recriação do nginx)"
        fi
    done
    TRAFEGO="$texto"
}

versao() {
    curl -fsS --max-time 5 "${URL}$1" 2>/dev/null | jq -r '.commit' 2>/dev/null || echo "sem resposta"
}

cor_ativa() {
    awk -v s="$1" '$1 == "server" && index($2, s "-") == 1 { sub(/^[a-z]+-/, "", $2); sub(/:.*/, "", $2); print $2 }' \
        "$P_PASTA/nginx/cores/ativas.conf" 2>/dev/null || echo "sem ativas.conf"
}

# ID, nome e estado de todos os contentores do projeto, ordenados
contentores() {
    docker ps -a --filter "label=com.docker.compose.project=${P_PROJETO}" \
        --format '{{.ID}} {{.Names}} {{.State}}' | tr -d '\r' | sort -k2
}

argumentos_arrancar() {
    printf '%s\n' --pasta "$P_PASTA" --projeto "$P_PROJETO" --compose-extra "$EXTRA" \
        --compose-extra "$EXTRA_CORES" --registo "$REGISTO" --imagem-local --url-publico http://127.0.0.1 \
        --url-local "$URL" --tentativas 20 --intervalo 2
}

# Corre o arrancar.sh com tráfego; $RC é o código de saída
arrancar_com_trafego() {
    local -a args
    mapfile -t args < <(argumentos_arrancar)
    iniciar_trafego
    RC=0
    (cd "$TMP" && timeout 1200 bash "$ARRANCAR" "${args[@]}" "$@") >"$TMP/saida" 2>&1 || RC=$?
    terminar_trafego
}

normalizar() {
    local caminho="$1"
    if command -v cygpath >/dev/null; then caminho=$(cygpath -m "$caminho"); fi
    caminho="${caminho//\\//}"
    caminho="${caminho#/run/desktop/mnt/host}"
    caminho="${caminho,,}"
    if [[ "$caminho" =~ ^([a-z]):(.*)$ ]]; then caminho="/${BASH_REMATCH[1]}${BASH_REMATCH[2]}"; fi
    printf '%s' "${caminho%/}"
}

permissoes() {
    stat -c '%a' "$1" 2>/dev/null || echo "?"
}

# No Git Bash, o chmod não muda as permissões do NTFS: só se verificam em Linux (metro-dev)
PERMISSOES_VERIFICAVEIS=true
case "$(uname -s)" in MINGW* | MSYS* | CYGWIN*) PERMISSOES_VERIFICAVEIS=false ;; esac

# --- Casos ---

# Lista esperada do esquema_migracoes ("nome modo", separada por vírgulas, por ordem de nome):
# os $2 primeiros scripts da pasta $1 são a linha de base (o estado de partida já os tinha) e
# todos os seguintes têm de aparecer como "aplicada". Sai das pastas do repositório, por isso
# um script novo não obriga a mexer na prova; um em falta, a mais ou fora de ordem faz falhar o "igual".
migracoes_esperadas() {
    local pasta=$1 base=$2 f i=0 lista=()
    while IFS= read -r f; do
        i=$((i + 1))
        if ((i <= base)); then lista+=("${f} linha de base"); else lista+=("${f} aplicada"); fi
    done < <(cd "$pasta" && LC_ALL=C ls -1 -- *.sql)
    ((i >= base)) || falhar "a pasta ${pasta} tem menos de ${base} scripts"
    local IFS=,
    printf '%s' "${lista[*]}"
}

caso_a() {
    local copias n dump base saida linhas fonte copias_norm
    arrancar_com_trafego --core "${SHA[core_a]}" --bilhetes "${SHA[bilhetes_a]}" \
        --notificacoes "${SHA[notificacoes_a]}" --web "${SHA[web_a]}"
    verificar_trafego ativacao
    igual "código de saída" "0" "$RC"

    # Migrações
    # Linha de base: core 01 a 03, bilhetes 01 (o estado de partida); o resto da pasta, "aplicada".
    # As notificações: sem nada a detetar, o 01 corre sem efeito e fica "aplicada", tal como os seguintes.
    igual "esquema_migracoes do core" \
        "$(migracoes_esperadas "$REPO/deploy/dev/init-db" 3)" \
        "$(psql_base core-db <<<"SELECT nome || ' ' || modo FROM esquema_migracoes ORDER BY nome;" | paste -sd, -)"
    igual "esquema_migracoes do bilhetes" \
        "$(migracoes_esperadas "$REPO/deploy/dev/init-db-bilhetes" 1)" \
        "$(psql_base bilhetes-db <<<"SELECT nome || ' ' || modo FROM esquema_migracoes ORDER BY nome;" | paste -sd, -)"
    igual "esquema_migracoes das notificações" \
        "$(migracoes_esperadas "$REPO/deploy/dev/init-db-notificacoes" 0)" \
        "$(psql_base notificacoes-db <<<"SELECT nome || ' ' || modo FROM esquema_migracoes ORDER BY nome;" | paste -sd, -)"

    # Cores, contentores e montagens
    for s in core bilhetes notificacoes web; do
        igual "cor ativa do ${s}" "blue" "$(cor_ativa "$s")"
    done
    igual "cores a correr e saudáveis" \
        "bilhetes-blue healthy,core-blue healthy,notificacoes-blue healthy,web-blue healthy" \
        "$(compose_novo ps --format '{{.Service}} {{.Health}}' | tr -d '\r' |
            grep -E '^(core|bilhetes|notificacoes|web)-(blue|green) ' | sort | paste -sd, -)"
    igual "contentores sem cor" "" \
        "$(compose_novo ps -a --format '{{.Service}}' core bilhetes notificacoes web 2>/dev/null | tr -d '\r' | paste -sd, -)"
    for base in core-db bilhetes-db; do
        igual "montagem do initdb.d no ${base}" "" \
            "$(docker inspect --format '{{range .Mounts}}{{if eq .Destination "/docker-entrypoint-initdb.d"}}{{.Source}}{{end}}{{end}}' \
                "$(compose_novo ps -q "$base" | tr -d '\r')" | tr -d '\r')"
    done
    grep -qxF 'include /etc/nginx/metro/cores/ativas.conf;' "$P_PASTA/nginx/destinos.conf" ||
        falhar "o destinos.conf da pasta não é o do blue-green"

    # Versões pela frente
    igual "versão do core pela frente" "${SHA[core_a]}" "$(versao /api/core/version)"
    igual "versão do bilhetes pela frente" "${SHA[bilhetes_a]}" "$(versao /api/bilhetes/version)"
    igual "versão das notificações pela frente" "${SHA[notificacoes_a]}" "$(versao /api/notificacoes/version)"
    igual "versão da web pela frente" "${SHA[web_a]}" "$(versao /version)"

    # Dados: hashes iguais; o 03 escreveu a validade do bilhete com viagens (90 min) e não a do passe
    for base in core-db bilhetes-db notificacoes-db; do
        hashes "$base" >"$TMP/hashes-depois.$base"
        cmp -s "$TMP/hashes-antes.$base" "$TMP/hashes-depois.$base" ||
            falhar "os dados de ${base} mudaram: $(diff "$TMP/hashes-antes.$base" "$TMP/hashes-depois.$base" | tr '\n' ' ')"
    done
    igual "validade do bilhete com viagens (fórmula do 03)" "t" \
        "$(psql_base bilhetes-db <<<"SELECT inicio_validade = comprado_em AND fim_validade = comprado_em + make_interval(mins => 90) FROM bilhetes WHERE codigo = 'prova-viagens';")"
    igual "validade do passe por validar" "t" \
        "$(psql_base bilhetes-db <<<"SELECT inicio_validade IS NULL AND fim_validade IS NULL FROM bilhetes WHERE codigo = 'prova-passe';")"
    linhas=$(psql_base core-db <<<"SELECT count(*) FROM linhas;")

    # Cópias
    n=$(find "$P_PASTA/copias" -mindepth 1 -maxdepth 1 -type d -name 'antes-ativacao-*' 2>/dev/null | wc -l | tr -d ' ')
    igual "pastas de cópias" "1" "$n"
    copias=$(find "$P_PASTA/copias" -mindepth 1 -maxdepth 1 -type d -name 'antes-ativacao-*' 2>/dev/null | head -n 1)
    for dump in core bilhetes notificacoes keycloak; do
        if [[ ! -s "$copias/${dump}.dump" ]]; then
            falhar "falta a cópia ${dump}.dump"
            continue
        fi
        saida=$(docker run --rm -i --label "$LABEL" "$IMAGEM_POSTGRES" pg_restore --list <"$copias/${dump}.dump" 2>&1) ||
            falhar "pg_restore --list de ${dump}.dump falhou: ${saida:0:200}"
        # A base das Notificações ainda não tem tabelas (o 01-notificacoes.sql só tem comentários)
        if [[ "$dump" != notificacoes ]]; then
            grep -q 'TABLE DATA' <<<"$saida" || falhar "${dump}.dump sem dados de tabelas"
        fi
    done
    for ficheiro in .env docker-compose.yml destinos.conf; do
        [[ -s "$copias/$ficheiro" ]] || falhar "falta a cópia ${ficheiro}"
    done
    grep -q '/docker-entrypoint-initdb.d' "$copias/docker-compose.yml" ||
        falhar "a cópia do docker-compose.yml não é a de antes da ativação"
    if [[ "$PERMISSOES_VERIFICAVEIS" == true ]]; then
        igual "permissões da pasta das cópias" "700" "$(permissoes "$copias")"
        igual "permissões do .env copiado" "600" "$(permissoes "$copias/.env")"
        igual "permissões de core.dump" "600" "$(permissoes "$copias/core.dump")"
        PERM="pasta 700, ficheiros 600"
    else
        PERM="permissões não verificáveis no Git Bash (só na metro-dev)"
    fi
    # Nenhum contentor do projeto vê a pasta das cópias
    copias_norm=$(normalizar "$P_PASTA/copias")
    while IFS= read -r fonte; do
        [[ -n "$fonte" ]] || continue
        fonte=$(normalizar "$fonte")
        if [[ "$copias_norm" == "$fonte" || "$copias_norm" == "$fonte"/* ]]; then
            falhar "a montagem ${fonte} contém a pasta das cópias"
        fi
    done < <(docker ps -aq --filter "label=com.docker.compose.project=${P_PROJETO}" |
        xargs -r docker inspect --format '{{range .Mounts}}{{.Source}}{{"\n"}}{{end}}' | tr -d '\r')
    DETALHE="4 dumps legíveis (pg_restore --list), ${PERM}, cópias fora das montagens; ${linhas} linhas no core"
}

caso_b() {
    local destino="$TMP/migracoes-b" rc_preparar=0
    local -a args
    mkdir -p "$destino"
    iniciar_trafego
    RC=0
    {
        bash "$PREPARAR" "$SHA_HEAD" "$destino" --repositorio "$REPO_GIT" || rc_preparar=$?
        if [[ "$rc_preparar" -eq 0 ]]; then
            (cd "$TMP" && timeout 600 bash "$BLUEGREEN" --pasta "$P_PASTA" --projeto "$P_PROJETO" \
                --compose-extra "$EXTRA" --compose-extra "$EXTRA_CORES" --registo "$REGISTO" --imagem-local \
                --quem testes --url-local "$URL" --tentativas 10 --intervalo 1 --espera 180 --observar 10 \
                --servico bilhetes --sha "${SHA[bilhetes_b]}" \
                --migracoes "$destino/deploy/dev/init-db-bilhetes" --migrar "$destino/deploy/dev/migrar.sh")
        else
            false
        fi
    } >"$TMP/saida" 2>&1 || RC=$?
    terminar_trafego
    verificar_trafego
    igual "código do preparar-migracoes.sh" "0" "$rc_preparar"
    igual "código de saída" "0" "$RC"
    igual "cor ativa do bilhetes" "green" "$(cor_ativa bilhetes)"
    igual "versão do bilhetes pela frente" "${SHA[bilhetes_b]}" "$(versao /api/bilhetes/version)"
    igual "histórico" "troca sucesso blue green ${SHA[bilhetes_a]} ${SHA[bilhetes_b]}" \
        "$(tail -n 1 "$P_PASTA/historico-promocoes.jsonl" 2>/dev/null |
            jq -r '[.acao, .resultado, .cor_anterior, .cor_nova, .sha_anterior, .sha_novo] | join(" ")' 2>/dev/null)"
    grep -q '\[migrar bilhetes\] Nada a aplicar' "$TMP/saida" || falhar "o migrar.sh não disse 'Nada a aplicar'"
    DETALHE="bilhetes-green ativo com B; migrar sem nada novo"
}

caso_c() {
    local antes depois
    antes=$(contentores)
    arrancar_com_trafego --core "${SHA[core_a]}" --bilhetes "${SHA[bilhetes_b]}" \
        --notificacoes "${SHA[notificacoes_a]}" --web "${SHA[web_a]}"
    verificar_trafego
    depois=$(contentores)
    igual "código de saída" "0" "$RC"
    igual "cor ativa do bilhetes" "green" "$(cor_ativa bilhetes)"
    igual "versão do bilhetes pela frente" "${SHA[bilhetes_b]}" "$(versao /api/bilhetes/version)"
    [[ "$antes" == "$depois" ]] ||
        falhar "contentores recriados ou mudados: $(diff <(echo "$antes") <(echo "$depois") | tr '\n' ' ')"
    igual "pastas de cópias" "1" \
        "$(find "$P_PASTA/copias" -mindepth 1 -maxdepth 1 -type d -name 'antes-ativacao-*' | wc -l | tr -d ' ')"
    grep -q 'Ativação do blue-green' "$TMP/saida" && falhar "o arranque julgou que era outra ativação"
    DETALHE="$(wc -l <<<"$depois" | tr -d ' ') contentores com os mesmos IDs e estado; cópias não repetidas"
}

caso_e() {
    local destino="$TMP/migracoes-e" antes depois
    mkdir -p "$destino"
    antes=$(contentores)
    iniciar_trafego
    RC=0
    bash "$PREPARAR" "$SHA_ANTES_76" "$destino" --repositorio "$REPO_GIT" >"$TMP/saida" 2>&1 || RC=$?
    terminar_trafego
    verificar_trafego
    depois=$(contentores)
    [[ "$RC" -ne 0 ]] || falhar "o preparar-migracoes.sh aceitou um SHA anterior à #76"
    grep -q 'é anterior às migrações automáticas (#76)' "$TMP/saida" || falhar "mensagem de recusa em falta"
    igual "ficheiros no destino" "0" "$(find "$destino" -mindepth 1 | wc -l | tr -d ' ')"
    [[ "$antes" == "$depois" ]] || falhar "contentores mudaram: $(diff <(echo "$antes") <(echo "$depois") | tr '\n' ' ')"
    DETALHE="recusado com código ${RC}, destino vazio, contentores iguais"
}

# Certificado autoassinado para 127.0.0.1 em $P_PASTA/certs (fullchain.pem 644 e privkey.pem $1)
gerar_certificado() {
    local certs="$P_PASTA/certs"
    openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj "/CN=127.0.0.1" \
        -addext "subjectAltName=IP:127.0.0.1" -keyout "$certs/privkey.pem" -out "$certs/fullchain.pem" \
        >>"$TMP/preparacao.log" 2>&1 || { falhar "não foi possível gerar o certificado de teste"; return 1; }
    chmod "$1" "$certs/privkey.pem"
    chmod 644 "$certs/fullchain.pem"
}

porta_publicada() {
    compose_novo port nginx "$1" | tr -d '\r' | awk -F: 'END { print $NF }'
}

caso_f() {
    local antes depois p80 p443 resposta i certs="$P_PASTA/certs"
    local -a args
    if [[ "$PERMISSOES_VERIFICAVEIS" != true || "$(id -u)" == 0 ]]; then
        DETALHE="ignorado: precisa de Linux e de um utilizador que não seja o root (permissões da chave)"
        return 0
    fi
    mapfile -t args < <(argumentos_arrancar)

    # (1) Chave com as permissões erradas: recusa antes de mexer em nada
    gerar_certificado 644 || return 0
    antes=$(contentores)
    RC=0
    (cd "$TMP" && timeout 300 bash "$ARRANCAR" "${args[@]}" --url-publico https://127.0.0.1 \
        --core "${SHA[core_a]}" --bilhetes "${SHA[bilhetes_b]}" --notificacoes "${SHA[notificacoes_a]}" \
        --web "${SHA[web_a]}") >"$TMP/saida" 2>&1 || RC=$?
    [[ "$RC" -ne 0 ]] || falhar "o arrancar.sh aceitou uma chave 644"
    grep -q 'tem de ter as permissões 600' "$TMP/saida" || falhar "mensagem de recusa da chave 644 em falta"
    depois=$(contentores)
    [[ "$antes" == "$depois" ]] || falhar "contentores mudaram com a chave 644"
    grep -q 'PRIVATE KEY' "$TMP/saida" && falhar "a saída mostra o conteúdo da chave"

    # (2) Chave 600: arranque em HTTPS
    chmod 600 "$certs/privkey.pem"
    RC=0
    (cd "$TMP" && timeout 1200 bash "$ARRANCAR" "${args[@]}" --url-publico https://127.0.0.1 \
        --core "${SHA[core_a]}" --bilhetes "${SHA[bilhetes_b]}" --notificacoes "${SHA[notificacoes_a]}" \
        --web "${SHA[web_a]}") >"$TMP/saida" 2>&1 || RC=$?
    igual "código de saída do arranque em HTTPS" "0" "$RC"
    grep -q 'a atualizar redirectUris, webOrigins e post.logout.redirect.uris para https://127.0.0.1' "$TMP/saida" ||
        falhar "o urls-cliente-web.sh não atualizou o cliente web"
    igual "utilizador do nginx" "$(id -u):0" \
        "$(docker inspect --format '{{.Config.User}}' "$(compose_novo ps -q nginx | tr -d '\r')" | tr -d '\r')"

    # (3) As portas: 301 na de HTTP, /health em HTTP, 200 em HTTPS com a autoridade do teste
    p80=$(porta_publicada 8081)
    p443=$(porta_publicada 8443)
    [[ "$p80" =~ ^[0-9]+$ && "$p443" =~ ^[0-9]+$ ]] || { falhar "portas do nginx não encontradas"; return 0; }
    igual "redirecionamento em HTTP" "301 https://127.0.0.1/api/core/linhas" \
        "$(curl -s -o /dev/null -w '%{http_code} %{redirect_url}' --max-time 5 "http://127.0.0.1:${p80}/api/core/linhas")"
    curl -fsS --max-time 5 "http://127.0.0.1:${p80}/health" | jq -e '.status == "ok"' >/dev/null ||
        falhar "o /health em HTTP não respondeu ok"
    resposta=""
    for ((i = 1; i <= 20; i++)); do
        resposta=$(curl -sS --max-time 5 --cacert "$certs/fullchain.pem" -o /dev/null -w '%{http_code}' \
            --resolve "127.0.0.1:${p443}:127.0.0.1" "https://127.0.0.1:${p443}/api/core/health" 2>/dev/null) || true
        [[ "$resposta" == 200 ]] && break
        sleep 2
    done
    igual "HTTPS com a autoridade do teste" "200" "$resposta"
    igual "issuer anunciado" "https://127.0.0.1/auth/realms/metroisjustabus" \
        "$(curl -fsS --max-time 5 --cacert "$certs/fullchain.pem" \
            "https://127.0.0.1:${p443}/auth/realms/metroisjustabus/.well-known/openid-configuration" |
            jq -r '.issuer')"

    # (4) urls-cliente-web.sh outra vez: já está certo, não escreve nada
    RC=0
    bash "$PROD/urls-cliente-web.sh" --url-publico https://127.0.0.1 --pasta "$P_PASTA" --projeto "$P_PROJETO" \
        --compose-extra "$EXTRA" --compose-extra "$EXTRA_CORES" >"$TMP/saida" 2>&1 || RC=$?
    igual "código do urls-cliente-web.sh repetido" "0" "$RC"
    grep -q 'os URLs já são os de https://127.0.0.1' "$TMP/saida" || falhar "o urls-cliente-web.sh repetido escreveu algo"
    DETALHE="chave 644 recusada; 301, /health e HTTPS ok; nginx com o UID do dono da chave; URLs do cliente web atualizados e depois sem alterações"
}

caso_d() {
    local depois_falha
    arrancar_com_trafego --core "${SHA[core_c]}" --bilhetes "${SHA[bilhetes_a]}" \
        --notificacoes "${SHA[notificacoes_a]}" --web "${SHA[web_a]}"
    verificar_trafego ativacao
    depois_falha="$TRAFEGO"
    [[ "$RC" -ne 0 ]] || falhar "o arrancar.sh não falhou com o core C"
    grep -q 'Há cores que não ficaram saudáveis' "$TMP/saida" || falhar "não parou no passo das cores"
    grep -qxF 'include /etc/nginx/metro/cores/ativas.conf;' "$P_PASTA/nginx/destinos.conf" &&
        falhar "o destinos.conf mudou para o do blue-green"
    igual "versão do core pela frente" "${SHA[core_a]}" "$(versao /api/core/version)"
    igual "contentores sem cor a correr" "bilhetes,core,notificacoes,web" \
        "$(compose_novo ps --status running --format '{{.Service}}' core bilhetes notificacoes web | tr -d '\r' | sort | paste -sd, -)"
    # Depois da falha, os serviços sem cor continuam a servir: 0 erros em todas as rotas
    iniciar_trafego
    terminar_trafego
    verificar_trafego
    DETALHE="durante: ${depois_falha} || depois da falha: ${TRAFEGO}"
    TRAFEGO=""
}

# --- Execução ---
echo "Estado de partida (${PROJETO})"
P_PROJETO="$PROJETO"
P_PASTA="$TMP/prod"
partida "$P_PROJETO" "$P_PASTA"
URL="http://127.0.0.1:${PORTA}"
# Pasta dos certificados criada por nós: se faltasse, o Docker criava-a como root ao montá-la
mkdir -p "$P_PASTA/certs"
semear

OK=0
TOTAL=0
correr_caso() {
    CASO=$1
    local antes rc
    antes=$(wc -l <"$TMP/falhas")
    TRAFEGO=""
    DETALHE=""
    : >"$TMP/saida"
    set +e
    "caso_${CASO}"
    rc=$?
    set -e
    parar_trafego
    [[ $rc -eq 0 ]] || falhar "erro inesperado no próprio teste (código ${rc})"
    echo "Caso ${CASO}: ${TRAFEGO}${TRAFEGO:+ | }${DETALHE}"
    TOTAL=$((TOTAL + 1))
    [[ "$antes" -ne "$(wc -l <"$TMP/falhas")" ]] || OK=$((OK + 1))
}

correr_caso a
correr_caso b
correr_caso c
correr_caso e
correr_caso f

# Caso d num estado de partida novo (o primeiro projeto desce antes, para poupar memória)
descer "$PROJETO" "$TMP/prod"
echo "Estado de partida novo (${PROJETO_D})"
P_PROJETO="$PROJETO_D"
P_PASTA="$TMP/prod-d"
partida "$P_PROJETO" "$P_PASTA"
URL="http://127.0.0.1:${PORTA}"
correr_caso d

if [[ -s "$TMP/falhas" ]]; then
    cat "$TMP/falhas" >&2
    echo "FALHOU: ${OK}/${TOTAL} casos OK" >&2
    exit 1
fi
echo "OK ${TOTAL}/${TOTAL}"
