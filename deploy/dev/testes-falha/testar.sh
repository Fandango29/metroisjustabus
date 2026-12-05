#!/usr/bin/env bash
# Testes de falha (#109): ao parar o RabbitMQ ou matar um consumidor a meio, nenhum evento se
# perde nem conta duas vezes (outbox, entrega pelo menos uma vez e consumidores idempotentes).
#
# Uso, na metro-dev (precisa de docker, openssl e do "docker login ghcr.io" do runner):
#   bash deploy/dev/testes-falha/testar.sh
#   FALHA_TAG=<sha> FALHA_N=5000 bash deploy/dev/testes-falha/testar.sh
#
# Variáveis (todas opcionais):
#   FALHA_ETIQUETA  label metro.testes=<etiqueta> e projeto metro-falha-<etiqueta> (omissão falha)
#   FALHA_TAG       etiqueta das imagens dos serviços (omissão dev-latest, ou um SHA)
#   FALHA_REGISTO   prefixo das imagens (omissão ghcr.io/fandango29/metroisjustabus)
#   FALHA_N         BilheteValidado nos casos a e b (omissão 2000)
#   FALHA_S         subscrições no caso c (omissão 3000)
#
# Sobe o Core, o Bilhetes, as Notificações, as três bases (tmpfs) e o RabbitMQ do compose.yml
# desta pasta num projeto próprio, com um --env-file falso (passwords geradas aqui, nunca
# impressas) e sem portas publicadas. Nunca usa o projeto de dev nem lê nenhum .env. Os eventos
# são escritos diretamente no outbox do produtor (o envelope de app/envelope.py), para testar
# só o caminho relay -> broker -> consumidor, sem Keycloak.
#
# Casos:
#   (a) RabbitMQ parado: o outbox guarda os eventos e, quando ele volta, contam-se todos uma vez;
#   (b) Core (consumidor da lotação) morto com SIGKILL a meio: nenhuma validação se perde nem
#       conta duas vezes;
#   (c) Notificações mortas com SIGKILL a meio de uma notificação: exatamente uma por
#       (passageiro, canal);
#   (d) entrega duplicada (o mesmo evento publicado outra vez): o efeito não muda.
#
# No fim, também quando falha, "down -v" do projeto. No início, apaga os restos com a mesma
# label (contentores, redes e volumes); nenhum outro contentor é tocado.
#
# Saída: as imagens usadas, uma linha por caso, um resumo e "OK n/n" (ou as falhas).

set -euo pipefail

DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
DEV=$(cd "$DIR/.." && pwd)
MIGRAR="$DEV/migrar.sh"
ETIQUETA=${FALHA_ETIQUETA:-falha}
[[ "$ETIQUETA" =~ ^[a-z0-9-]+$ ]] || { echo "FALHA_ETIQUETA inválida: $ETIQUETA" >&2; exit 1; }
LABEL="metro.testes=${ETIQUETA}"
PROJETO="metro-falha-${ETIQUETA}"
TAG=${FALHA_TAG:-dev-latest}
[[ "$TAG" =~ ^[A-Za-z0-9_.-]{1,128}$ ]] || { echo "FALHA_TAG inválida: $TAG" >&2; exit 1; }
REGISTO=${FALHA_REGISTO:-ghcr.io/fandango29/metroisjustabus}
[[ "$REGISTO" =~ ^[a-z0-9./_-]+$ ]] || { echo "FALHA_REGISTO inválido: $REGISTO" >&2; exit 1; }
N=${FALHA_N:-2000}
[[ "$N" =~ ^[1-9][0-9]{0,5}$ ]] || { echo "FALHA_N inválido: $N" >&2; exit 1; }
S=${FALHA_S:-3000}
[[ "$S" =~ ^[1-9][0-9]{0,5}$ ]] || { echo "FALHA_S inválido: $S" >&2; exit 1; }
METADE=$((S / 2))
BASE=falha # a limpeza das tabelas recusa outra base
SERVICOS=(core bilhetes notificacoes)

for comando in docker openssl awk; do
    command -v "$comando" >/dev/null || { echo "Falta o comando '${comando}'." >&2; exit 1; }
done

TMP=$(mktemp -d)
AMBIENTE="$TMP/ambiente-falso.env"
COMPOSE=(-p "$PROJETO" --env-file "$AMBIENTE" -f "$DIR/compose.yml")

compose() {
    docker compose "${COMPOSE[@]}" "$@"
}

limpar() {
    [[ ! -f "$AMBIENTE" ]] || compose down -v --remove-orphans >/dev/null 2>&1 || true
    rm -rf "$TMP"
}
trap limpar EXIT

# Restos de execuções anteriores com esta label (só contentores, redes e volumes dos testes)
docker ps -aq --filter "label=$LABEL" | xargs -r docker rm -fv >/dev/null
docker network ls -q --filter "label=$LABEL" | xargs -r docker network rm >/dev/null
docker volume ls -q --filter "label=$LABEL" | xargs -r docker volume rm >/dev/null

# Valores falsos: o compose não lê nenhum .env real. As passwords só vão para este ficheiro (600).
(
    umask 077
    printf 'FALHA_LABEL=%s\nFALHA_REGISTO=%s\nFALHA_TAG=%s\nFALHA_DB_USER=%s\nFALHA_DB_NAME=%s\nFALHA_DB_PASSWORD=%s\nFALHA_RABBITMQ_PASSWORD=%s\n' \
        "$LABEL" "$REGISTO" "$TAG" "$BASE" "$BASE" "$(openssl rand -hex 24)" "$(openssl rand -hex 24)" >"$AMBIENTE"
)

falha_preparacao() {
    cat "$TMP/preparacao.log" >&2 2>/dev/null || true
    echo "Preparação: $*" >&2
    exit 1
}

# --- Imagens: descarregadas e identificadas antes de qualquer cenário ---
timeout 600 docker compose "${COMPOSE[@]}" pull -q >"$TMP/preparacao.log" 2>&1 ||
    falha_preparacao "não foi possível descarregar as imagens (falta o \"docker login ghcr.io\"?)."
for s in "${SERVICOS[@]}"; do
    imagem="${REGISTO}-${s}:${TAG}"
    digest=$(docker image inspect --format '{{index .RepoDigests 0}}' "$imagem" 2>/dev/null || echo "sem digest")
    id=$(docker image inspect --format '{{.Id}}' "$imagem")
    echo "Imagem ${s}: ${REGISTO}-${s} etiqueta ${TAG} digest ${digest} id ${id}"
done

# --- Arranque: bases e broker, migrações, serviços ---
timeout 240 docker compose "${COMPOSE[@]}" up -d --wait --wait-timeout 120 core-db bilhetes-db notificacoes-db rabbitmq \
    >"$TMP/preparacao.log" 2>&1 || falha_preparacao "as bases ou o RabbitMQ não ficaram prontos."
for s in "${SERVICOS[@]}"; do
    timeout 120 bash "$MIGRAR" --servico "$s" -- "${COMPOSE[@]}" >"$TMP/preparacao.log" 2>&1 ||
        falha_preparacao "as migrações do ${s} falharam."
done

# Um serviço que não fica saudável para logo: as últimas linhas dele (os serviços nunca
# escrevem segredos nos logs) e o lembrete do Keycloak fictício. O código dos serviços nunca se
# muda para contornar isto.
subir_servico() {
    local s=$1
    if ! timeout 180 docker compose "${COMPOSE[@]}" up -d --no-deps --wait --wait-timeout 120 "$s" \
        >"$TMP/preparacao.log" 2>&1; then
        {
            echo "O serviço ${s} não ficou saudável. Últimas linhas do log:"
            timeout 15 docker compose "${COMPOSE[@]}" logs --no-color --tail 30 "$s" 2>&1 | sed 's/^/    /' || true
            echo "Lembrete: o Keycloak deste ambiente é fictício (KEYCLOAK_* no compose.yml); o arranque não o pode exigir."
        } >&2
        exit 1
    fi
}
for s in "${SERVICOS[@]}"; do
    subir_servico "$s"
done

# --- Auxiliares ---
: >"$TMP/falhas"
INTERVALO=1

psql_em() {
    local db=$1
    shift
    # As variáveis expandem-se dentro do contentor (as dele), não aqui
    # shellcheck disable=SC2016
    timeout 15 docker compose "${COMPOSE[@]}" exec -T "$db" \
        sh -c 'exec psql -X -q -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" "$@"' psql "$@"
}

consulta() {
    printf '%s\n' "$2" | psql_em "$1" -At
}

# Tabelas dos consumidores vazias. Proteção: recusa outra base que não a de testes.
limpar_tabelas() {
    local db atual
    for db in core-db notificacoes-db; do
        atual=$(consulta "$db" "SELECT current_database();")
        if [[ "$atual" != "$BASE" ]]; then
            echo "Recusado: a base é '$atual', não '$BASE'." >&2
            return 1
        fi
    done
    consulta core-db "TRUNCATE ocupacao_viagens, eventos_processados;" >/dev/null
    consulta notificacoes-db "TRUNCATE subscricoes, preferencias, notificacoes;" >/dev/null
}

# Mensagens na fila (prontas + por confirmar); vazio se a fila não existir ou o broker não responder
fila() {
    local saida
    saida=$(timeout 15 docker compose "${COMPOSE[@]}" exec -T -u rabbitmq rabbitmq \
        rabbitmqctl -q list_queues --no-table-headers name messages_ready messages_unacknowledged 2>/dev/null) || saida=""
    printf '%s\n' "$saida" | tr -d '\r' | awk -v f="$1" '$1 == f { print $2 + $3 }'
}

# esperar <limite_s> <descrição> <função>: repete a função até ela ter sucesso ou o tempo acabar
esperar() {
    local limite=$1 descricao=$2 inicio=$SECONDS
    shift 2
    until "$@"; do
        if ((SECONDS - inicio >= limite)); then
            falhar "tempo esgotado (${limite}s) à espera de ${descricao}"
            return 1
        fi
        sleep "$INTERVALO"
    done
}

falhar() {
    echo "Caso ${CASO}: $*" >>"$TMP/falhas"
}

igual() {
    local descricao=$1 esperado=$2 obtido=$3
    [[ "$esperado" == "$obtido" ]] || falhar "${descricao}: esperado '${esperado}', obtido '${obtido}'"
}

# Envelope igual ao de envelope.novo (docs/convencao-eventos.md): id_evento = evento_id da linha,
# versão 1, instantes em UTC com Z. Viagem L1-U-0700 do init-db, no dia de hoje em Lisboa.
SQL_INSTANTE="to_char(now() AT TIME ZONE 'UTC', 'YYYY-MM-DD\"T\"HH24:MI:SS.US\"Z\"')"

# BilheteValidado no outbox do Bilhetes; devolve os evento_id
inserir_validacoes() {
    consulta bilhetes-db "
WITH novos AS (SELECT gen_random_uuid() AS id, g FROM generate_series(1, $1) AS g)
INSERT INTO outbox (evento_id, tipo, conteudo)
SELECT id, 'BilheteValidado', jsonb_build_object(
    'id_evento', id::text, 'tipo', 'BilheteValidado', 'versao', 1,
    'ocorrido_em', ${SQL_INSTANTE}, 'origem', 'bilhetes', 'correlation_id', gen_random_uuid()::text,
    'dados', jsonb_build_object(
        'validacao_id', g::text, 'tipo_bilhete_id', 'SIMPLES', 'linha_id', 'L1',
        'viagem_id', 'L1-U-0700', 'data_servico', (now() AT TIME ZONE 'Europe/Lisbon')::date::text,
        'paragem_id', 'P01', 'validado_em', ${SQL_INSTANTE}))
FROM novos
RETURNING evento_id;"
}

# Um PerturbacaoAlterada de âmbito periodo (a rede inteira, A-23) no outbox do Core; devolve o evento_id
inserir_perturbacao() {
    consulta core-db "
WITH novo AS (SELECT gen_random_uuid() AS id)
INSERT INTO outbox (evento_id, tipo, conteudo)
SELECT id, 'PerturbacaoAlterada', jsonb_build_object(
    'id_evento', id::text, 'tipo', 'PerturbacaoAlterada', 'versao', 1,
    'ocorrido_em', ${SQL_INSTANTE}, 'origem', 'core', 'correlation_id', gen_random_uuid()::text,
    'dados', jsonb_build_object(
        'perturbacao_id', 9999, 'acao', 'registada', 'tipo', 'atraso', 'ambito', 'periodo',
        'elemento_id', NULL, 'descricao', 'Teste de falha', 'inicio', ${SQL_INSTANTE},
        'fim_previsto', NULL, 'encerrada_em', NULL, 'atraso_minutos', NULL,
        'paragens_nao_servidas', '[]'::jsonb))
FROM novo
RETURNING evento_id;"
}

# Subscrições da linha L1 de <n> passageiros; os <metade> primeiros com os canais app e email
inserir_subscricoes() {
    consulta notificacoes-db "
INSERT INTO subscricoes (passageiro_id, tipo, alvo_id)
SELECT 'falha-' || g, 'linha', 'L1' FROM generate_series(1, $1) AS g;
INSERT INTO preferencias (passageiro_id, canais, tipos_evento)
SELECT 'falha-' || g, ARRAY['app', 'email'], ARRAY['perturbacao', 'horario', 'rede']
FROM generate_series(1, $2) AS g;" >/dev/null
}

ocupacao() { consulta core-db "SELECT coalesce(sum(ocupacao), 0) FROM ocupacao_viagens;"; }
processados() { consulta core-db "SELECT count(*) FROM eventos_processados;"; }
por_publicar() { consulta "$1" "SELECT count(*) FROM outbox WHERE publicado_em IS NULL;"; }
notificacoes() { consulta notificacoes-db "SELECT count(*) FROM notificacoes;"; }

# Predicados para o esperar (usam $ALVO e $FILA_ALVO)
filas_existem() { [[ -n "$(fila core.lotacao)" && -n "$(fila notificacoes.eventos)" ]]; }
fila_com_alvo() { [[ "$(fila "$FILA_ALVO")" == "$ALVO" ]]; }
ocupacao_comecou() { [[ "$(ocupacao)" -gt 0 ]]; }
ocupacao_completa() { [[ "$(ocupacao)" == "$ALVO" && "$(fila core.lotacao)" == 0 && "$(por_publicar bilhetes-db)" == 0 ]]; }
notificacao_a_meio() {
    [[ "$(consulta notificacoes-db "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() AND pid <> pg_backend_pid() AND backend_type = 'client backend' AND xact_start IS NOT NULL;")" -gt 0 ]]
}
notificacoes_completas() { [[ "$(notificacoes)" == "$ALVO" && "$(fila notificacoes.eventos)" == 0 ]]; }
republicado() {
    [[ "$(consulta bilhetes-db "SELECT count(*) FROM outbox WHERE evento_id = '$ID_VALIDACAO' AND publicado_em IS NOT NULL;")" == 1 &&
        "$(consulta core-db "SELECT count(*) FROM outbox WHERE evento_id = '$ID_PERTURBACAO' AND publicado_em IS NOT NULL;")" == 1 &&
        "$(fila core.lotacao)" == 0 && "$(fila notificacoes.eventos)" == 0 ]]
}
efeito_d() { [[ "$(ocupacao)" == 1 && "$(processados)" == 1 && "$(notificacoes)" == 5 && "$(fila core.lotacao)" == 0 && "$(fila notificacoes.eventos)" == 0 ]]; }

# O relay não declara filas: sem elas, os eventos eram descartados pelo broker
CASO=preparacao
esperar 120 "filas core.lotacao e notificacoes.eventos" filas_existem ||
    { cat "$TMP/falhas" >&2; exit 1; }

# --- Casos ---

caso_a() {
    compose stop rabbitmq >/dev/null 2>&1
    inserir_validacoes "$N" >/dev/null
    igual "linhas por publicar com o broker parado" "$N" "$(por_publicar bilhetes-db)"
    timeout 240 docker compose "${COMPOSE[@]}" up -d --no-deps --wait --wait-timeout 120 rabbitmq >/dev/null 2>&1
    # O relay e o consumidor esperam até 60 s (+20%) entre tentativas
    ALVO=$N
    esperar 180 "ocupação ${N}, fila vazia e outbox publicado" ocupacao_completa || return 0
    igual "ocupação" "$N" "$(ocupacao)"
    igual "eventos processados" "$N" "$(processados)"
    igual "linhas por publicar no outbox do Bilhetes" "0" "$(por_publicar bilhetes-db)"
    igual "mensagens em core.lotacao" "0" "$(fila core.lotacao)"
    echo "${N} validações contadas uma vez depois de o broker voltar" >"$TMP/linha_a"
}

caso_b() {
    local m
    compose stop core >/dev/null 2>&1
    inserir_validacoes "$N" >/dev/null
    FILA_ALVO=core.lotacao ALVO=$N
    esperar 180 "${N} mensagens em core.lotacao" fila_com_alvo || return 0
    compose start core >/dev/null 2>&1
    INTERVALO=0.2 esperar 120 "a lotação começar a contar" ocupacao_comecou || return 0
    compose kill -s SIGKILL core >/dev/null 2>&1
    m=$(ocupacao)
    echo "$m" >"$TMP/m_b"
    if [[ "$m" == "$N" ]]; then
        falhar "não foi a meio (ocupação ${m} de ${N} no kill); aumenta FALHA_N"
    fi
    subir_servico core
    ALVO=$N
    esperar 180 "ocupação ${N} e fila vazia" ocupacao_completa || return 0
    igual "ocupação" "$N" "$(ocupacao)"
    igual "eventos processados" "$N" "$(processados)"
    igual "mensagens em core.lotacao" "0" "$(fila core.lotacao)"
    echo "kill com ${m} de ${N}; no fim ${N}, sem perdas nem duplicados" >"$TMP/linha_b"
}

caso_c() {
    local esperado=$((S + METADE)) antes
    compose stop notificacoes >/dev/null 2>&1
    inserir_subscricoes "$S" "$METADE"
    inserir_perturbacao >/dev/null
    FILA_ALVO=notificacoes.eventos ALVO=1
    esperar 180 "1 mensagem em notificacoes.eventos" fila_com_alvo || return 0
    compose start notificacoes >/dev/null 2>&1
    INTERVALO=0.2 esperar 120 "uma transação das notificações aberta" notificacao_a_meio || return 0
    compose kill -s SIGKILL notificacoes >/dev/null 2>&1
    antes=$(notificacoes)
    echo "$antes" >"$TMP/notif_c"
    if [[ "$antes" != 0 ]]; then
        falhar "não foi a meio (${antes} notificações já confirmadas no kill); aumenta FALHA_S"
    fi
    subir_servico notificacoes
    ALVO=$esperado
    esperar 180 "${esperado} notificações e fila vazia" notificacoes_completas || return 0
    igual "notificações" "$esperado" "$(notificacoes)"
    igual "uma por (passageiro, canal)" "$esperado" \
        "$(consulta notificacoes-db "SELECT count(DISTINCT (passageiro_id, canal)) FROM notificacoes;")"
    igual "notificações por email (só os com app e email)" "$METADE" \
        "$(consulta notificacoes-db "SELECT count(*) FROM notificacoes WHERE canal = 'email';")"
    igual "mensagens em notificacoes.eventos" "0" "$(fila notificacoes.eventos)"
    echo "kill a meio da transação; no fim ${esperado} (S + S/2), uma por (passageiro, canal)" >"$TMP/linha_c"
}

caso_d() {
    inserir_subscricoes 5 0
    ID_VALIDACAO=$(inserir_validacoes 1)
    ID_PERTURBACAO=$(inserir_perturbacao)
    esperar 180 "ocupação 1 e 5 notificações" efeito_d || return 0
    # Como depois de uma queda entre publicar e marcar: o relay publica outra vez a mesma
    # mensagem (o mesmo id_evento)
    consulta bilhetes-db "UPDATE outbox SET publicado_em = NULL WHERE evento_id = '$ID_VALIDACAO';" >/dev/null
    consulta core-db "UPDATE outbox SET publicado_em = NULL WHERE evento_id = '$ID_PERTURBACAO';" >/dev/null
    esperar 180 "nova publicação e filas vazias" republicado || return 0
    igual "ocupação" "1" "$(ocupacao)"
    igual "eventos processados" "1" "$(processados)"
    igual "notificações" "5" "$(notificacoes)"
    echo "evento publicado duas vezes: ocupação 1, 5 notificações" >"$TMP/linha_d"
}

TOTAL=4
OK=0
declare -A TEMPO
for CASO in a b c d; do
    antes=$(wc -l <"$TMP/falhas")
    inicio=$SECONDS
    set +e
    (
        set -e
        # Estado inicial: tudo a correr (um caso que falhou a meio pode ter deixado algo parado)
        timeout 240 docker compose "${COMPOSE[@]}" up -d --no-deps --wait --wait-timeout 120 \
            rabbitmq "${SERVICOS[@]}" >/dev/null 2>&1
        limpar_tabelas
        "caso_${CASO}"
    )
    rc=$?
    set -e
    [[ $rc -eq 0 ]] || falhar "erro inesperado no próprio teste (código ${rc})"
    TEMPO[$CASO]=$((SECONDS - inicio))
    depois=$(wc -l <"$TMP/falhas")
    if [[ "$antes" -eq "$depois" ]]; then
        OK=$((OK + 1))
        echo "Caso ${CASO}: OK ($(cat "$TMP/linha_${CASO}" 2>/dev/null), ${TEMPO[$CASO]}s)"
    else
        echo "Caso ${CASO}: FALHA ($(tail -n +"$((antes + 1))" "$TMP/falhas" | head -n 1), ${TEMPO[$CASO]}s)"
    fi
done

echo "Resumo: N=${N} S=${S} M=$(cat "$TMP/m_b" 2>/dev/null || echo '?') notif_no_kill_c=$(cat "$TMP/notif_c" 2>/dev/null || echo '?') | a=${TEMPO[a]}s b=${TEMPO[b]}s c=${TEMPO[c]}s d=${TEMPO[d]}s"

if [[ -s "$TMP/falhas" ]]; then
    cat "$TMP/falhas" >&2
    echo "FALHOU: ${OK}/${TOTAL} casos OK" >&2
    exit 1
fi
echo "OK ${TOTAL}/${TOTAL}"
