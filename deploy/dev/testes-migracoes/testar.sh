#!/usr/bin/env bash
# Testes do migrar.sh (#76) contra PostgreSQL descartáveis.
#
# Uso, em qualquer pasta (Linux ou Git Bash no Windows):
#   bash deploy/dev/testes-migracoes/testar.sh
#
# Arranca o core-db, o bilhetes-db e o notificacoes-db do compose.yml desta pasta num projeto próprio
# (-p metro-testes-migracoes-<pid>), com um --env-file falso gerado aqui (password aleatória),
# dados em tmpfs e sem portas publicadas. Nunca usa o projeto de dev nem lê nenhum .env. Cada
# caso começa com as bases vazias e usa cópias das pastas reais dos scripts numa pasta
# temporária. No fim, também quando falha, faz "down -v" do projeto. Os restos de execuções que
# morreram a meio (label metro.testes=<MIGRACOES_ETIQUETA>, por omissão migracoes-local) são
# apagados no início; nenhum outro contentor é tocado.
#
# Saída silenciosa: só "OK n/n" ou as falhas (com a saída do migrar.sh do caso que falhou).

set -euo pipefail

DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
DEV=$(cd "$DIR/.." && pwd)
MIGRAR="$DEV/migrar.sh"
ETIQUETA=${MIGRACOES_ETIQUETA:-migracoes-local}
[[ "$ETIQUETA" =~ ^[a-z0-9-]+$ ]] || { echo "MIGRACOES_ETIQUETA inválida: $ETIQUETA" >&2; exit 1; }
LABEL="metro.testes=${ETIQUETA}"
PROJETO="metro-testes-migracoes-$$"
BASE=migracoes # a limpeza entre casos recusa outra base
TMP=$(mktemp -d)
AMBIENTE="$TMP/ambiente-falso.env"
COMPOSE=(-p "$PROJETO" --env-file "$AMBIENTE" -f "$DIR/compose.yml")

limpar() {
    docker compose "${COMPOSE[@]}" down -v --remove-orphans >/dev/null 2>&1 || true
    rm -rf "$TMP"
}
trap limpar EXIT

# Restos de execuções anteriores com esta label (só contentores e redes dos testes)
docker ps -aq --filter "label=$LABEL" | xargs -r docker rm -fv >/dev/null
docker network ls -q --filter "label=$LABEL" | xargs -r docker network rm >/dev/null

# Valores falsos: o compose não lê nenhum .env real. A password só vai para este ficheiro (600).
(
    umask 077
    printf 'MIGRACOES_LABEL=%s\nMIGRACOES_DB_USER=%s\nMIGRACOES_DB_NAME=%s\nMIGRACOES_DB_PASSWORD=%s\n' \
        "$LABEL" "$BASE" "$BASE" "$(openssl rand -hex 24)" >"$AMBIENTE"
)

if ! timeout 180 docker compose "${COMPOSE[@]}" up -d --wait --wait-timeout 60 >"$TMP/up.log" 2>&1; then
    cat "$TMP/up.log" >&2
    echo "As bases de testes não ficaram prontas." >&2
    exit 1
fi

# --- Auxiliares ---

psql_teste() {
    local db=$1
    shift
    # As variáveis expandem-se dentro do contentor (as dele), não aqui
    # shellcheck disable=SC2016
    timeout 15 docker compose "${COMPOSE[@]}" exec -T "$db" \
        sh -c 'exec psql -X -q -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" "$@"' psql "$@"
}

consulta() {
    printf '%s\n' "$2" | psql_teste "$1" -At
}

# Aplica scripts "à mão", como o initdb.d e o psql faziam antes do migrar.sh (autocommit)
a_mao() {
    local db=$1 ficheiro
    shift
    for ficheiro in "$@"; do
        psql_teste "$db" <"$ficheiro" >/dev/null 2>&1
    done
}

# Base vazia. Proteção: recusa outra base que não a de testes.
reiniciar() {
    local db=$1 esperada=${2:-$BASE} atual
    atual=$(consulta "$db" "SELECT current_database();")
    if [[ "$atual" != "$esperada" ]]; then
        echo "Recusado: a base é '$atual', não '$esperada'." >&2
        return 1
    fi
    consulta "$db" "SET client_min_messages = warning; DROP SCHEMA public CASCADE; CREATE SCHEMA public;" >/dev/null
}

# Cópia das pastas reais dos scripts para o caso atual
copia() {
    local servico=$1 origem destino="$TMP/caso${CASO}/$1"
    case "$servico" in
        core) origem="$DEV/init-db" ;;
        bilhetes) origem="$DEV/init-db-bilhetes" ;;
        notificacoes) origem="$DEV/init-db-notificacoes" ;;
    esac
    rm -rf "$destino"
    mkdir -p "$destino"
    cp "$origem"/*.sql "$destino/"
    printf '%s\n' "$destino"
}

# Corre o migrar.sh; a saída fica em $TMP/saida e o código de saída em $RC
migrar() {
    RC=0
    timeout 120 bash "$MIGRAR" --servico "$1" --pasta "$2" -- "${COMPOSE[@]}" >"$TMP/saida" 2>&1 || RC=$?
}

falhar() {
    {
        echo "Caso ${CASO} (${TITULO}): $*"
        echo "  Saída do último migrar.sh:"
        sed 's/^/    /' "$TMP/saida" 2>/dev/null || true
    } >>"$TMP/falhas"
}

igual() {
    local descricao=$1 esperado=$2 obtido=$3
    [[ "$esperado" == "$obtido" ]] || falhar "${descricao}: esperado '${esperado}', obtido '${obtido}'"
}

saiu_com_erro() {
    [[ "$RC" -ne 0 ]] || falhar "o migrar.sh devia ter falhado e saiu com 0"
}

saiu_bem() {
    [[ "$RC" -eq 0 ]] || falhar "o migrar.sh saiu com ${RC}"
}

contem() {
    grep -qF -- "$1" "$TMP/saida" || falhar "a saída não contém '$1'"
}

registos() {
    consulta "$1" "SELECT coalesce(string_agg(nome || ':' || modo, ',' ORDER BY nome), '') FROM esquema_migracoes;"
}

sem_tabela_de_controlo() {
    igual "tabela de controlo em $1" "f" "$(consulta "$1" "SELECT to_regclass('public.esquema_migracoes') IS NOT NULL;")"
}

existe_tabela() {
    consulta "$1" "SELECT to_regclass('public.$2') IS NOT NULL;"
}

CORE_TODOS="01-rede.sql:%s,02-horarios-perturbacoes.sql:%s,03-linhas-ativas.sql:%s,04-paragens-ativas.sql:%s,05-lotacao.sql:%s,06-dados-demo.sql:%s"
BILHETES_TODOS="01-bilhetes.sql:%s,02-tipos-ilimitados-so-passes.sql:%s,03-primeira-validacao.sql:%s,04-outbox.sql:%s,05-validacoes.sql:%s"
NOTIFICACOES_TODOS="01-notificacoes.sql:%s,02-subscricoes.sql:%s,03-notificacoes-enviadas.sql:%s"

# --- Casos ---

caso_1() {
    TITULO="base nova: aplica tudo"
    local core bilhetes
    core=$(copia core)
    bilhetes=$(copia bilhetes)
    migrar core "$core"
    saiu_bem
    # shellcheck disable=SC2059
    igual "registos do Core" "$(printf "$CORE_TODOS" aplicada aplicada aplicada aplicada aplicada aplicada)" "$(registos core-db)"
    igual "tabelas da lotação (ocupacao_viagens, eventos_processados)" "t|t" \
        "$(consulta core-db "SELECT to_regclass('public.ocupacao_viagens') IS NOT NULL, to_regclass('public.eventos_processados') IS NOT NULL;")"
    # 12 viagens do 02 e 216 dos dados de demonstração do 06 (#153)
    igual "objetos do Core (linhas.ativa, outbox, viagens, paragens.ativa)" "1|t|228|1" \
        "$(consulta core-db "SELECT (SELECT count(*) FROM information_schema.columns WHERE table_name = 'linhas' AND column_name = 'ativa'), to_regclass('public.outbox') IS NOT NULL, (SELECT count(*) FROM viagens), (SELECT count(*) FROM information_schema.columns WHERE table_name = 'paragens' AND column_name = 'ativa');")"
    igual "rede com os dados de demonstração (linhas, paragens, horas)" "6|31|1872" \
        "$(consulta core-db "SELECT (SELECT count(*) FROM linhas), (SELECT count(*) FROM paragens), (SELECT count(*) FROM viagem_horas);")"
    migrar bilhetes "$bilhetes"
    saiu_bem
    # shellcheck disable=SC2059
    igual "registos do Bilhetes" "$(printf "$BILHETES_TODOS" aplicada aplicada aplicada aplicada aplicada)" "$(registos bilhetes-db)"
    igual "objetos do Bilhetes (tipos, restrição, coluna, outbox, validacoes)" "4|1|1|t|t" \
        "$(consulta bilhetes-db "SELECT (SELECT count(*) FROM tipos_bilhete), (SELECT count(*) FROM pg_constraint WHERE conname = 'tipos_bilhete_ilimitado_so_passes'), (SELECT count(*) FROM information_schema.columns WHERE table_name = 'bilhetes' AND column_name = 'primeira_validacao_em'), to_regclass('public.outbox') IS NOT NULL, to_regclass('public.validacoes') IS NOT NULL;")"
}

caso_2() {
    TITULO="linha de base dev: os scripts anteriores ao mecanismo não correm"
    local core bilhetes
    core=$(copia core)
    bilhetes=$(copia bilhetes)
    a_mao core-db "$core"/01-*.sql "$core"/02-*.sql "$core"/03-*.sql
    a_mao bilhetes-db "$bilhetes"/0[1-4]-*.sql
    # Uma linha de exemplo apagada à mão: se o 02 voltasse a correr, o INSERT repunha-a
    consulta core-db "DELETE FROM calendario_excecoes WHERE data = '2027-01-01';" >/dev/null
    # O 04 (#91) e o 05 (#93) são posteriores ao mecanismo: não entram na linha de base e aplicam-se
    migrar core "$core"
    saiu_bem
    contem "Aplicado: 04-paragens-ativas.sql"
    contem "Aplicado: 05-lotacao.sql"
    contem "Aplicado: 06-dados-demo.sql"
    # shellcheck disable=SC2059
    igual "registos do Core" "$(printf "$CORE_TODOS" "linha de base" "linha de base" "linha de base" aplicada aplicada aplicada)" "$(registos core-db)"
    igual "linha apagada à mão" "0" "$(consulta core-db "SELECT count(*) FROM calendario_excecoes WHERE data = '2027-01-01';")"
    # O 05 (#86) é posterior ao mecanismo: não entra na linha de base e aplica-se
    migrar bilhetes "$bilhetes"
    saiu_bem
    contem "Aplicado: 05-validacoes.sql"
    # shellcheck disable=SC2059
    igual "registos do Bilhetes" "$(printf "$BILHETES_TODOS" "linha de base" "linha de base" "linha de base" "linha de base" aplicada)" "$(registos bilhetes-db)"
}

caso_3() {
    TITULO="dev com bilhetes criados depois do 03: não são tocados"
    local bilhetes
    bilhetes=$(copia bilhetes)
    a_mao bilhetes-db "$bilhetes"/0[1-4]-*.sql
    # O passe (DIARIO) nunca validado tem fim_validade NULL de propósito. O SIMPLES sem
    # fim_validade não acontece com a API de hoje: só um novo UPDATE do 03 o mudaria, por isso
    # prova que o 03 não volta a correr.
    consulta bilhetes-db "INSERT INTO bilhetes (codigo, tipo_id, passageiro_id, viagens_restantes, preco_pago_centimos, chave_idempotencia) VALUES ('passe', 'DIARIO', 'p1', NULL, 450, 'k1'), ('simples', 'SIMPLES', 'p1', 1, 150, 'k2');" >/dev/null
    migrar bilhetes "$bilhetes"
    saiu_bem
    igual "fim_validade depois do migrar" "passe:NULL,simples:NULL" \
        "$(consulta bilhetes-db "SELECT string_agg(codigo || ':' || coalesce(fim_validade::text, 'NULL'), ',' ORDER BY codigo) FROM bilhetes;")"
}

caso_4() {
    TITULO="linha de base prod: só o 01, o resto aplica-se"
    local bilhetes
    bilhetes=$(copia bilhetes)
    a_mao bilhetes-db "$bilhetes"/01-*.sql
    consulta bilhetes-db "INSERT INTO bilhetes (codigo, tipo_id, passageiro_id, viagens_restantes, preco_pago_centimos, chave_idempotencia, comprado_em) VALUES ('passe', 'DIARIO', 'p1', NULL, 450, 'k1', '2026-11-01 10:00+00'), ('simples', 'SIMPLES', 'p1', 1, 150, 'k2', '2026-11-01 10:00+00');" >/dev/null
    migrar bilhetes "$bilhetes"
    saiu_bem
    # shellcheck disable=SC2059
    igual "registos do Bilhetes" "$(printf "$BILHETES_TODOS" "linha de base" aplicada aplicada aplicada aplicada)" "$(registos bilhetes-db)"
    igual "validade do SIMPLES antigo (início na compra, 60 min)" "t" \
        "$(consulta bilhetes-db "SELECT inicio_validade = comprado_em AND fim_validade = comprado_em + interval '60 minutes' FROM bilhetes WHERE codigo = 'simples';")"
    igual "fim_validade do passe" "NULL" \
        "$(consulta bilhetes-db "SELECT coalesce(fim_validade::text, 'NULL') FROM bilhetes WHERE codigo = 'passe';")"
}

caso_5() {
    TITULO="estado parcial ou inesperado: recusa sem escrever"
    local core
    core=$(copia core)
    # Inesperado: o 03 aplicado sem o 02
    a_mao core-db "$core"/01-*.sql "$core"/03-*.sql
    migrar core "$core"
    saiu_com_erro
    contem "Estado inesperado"
    sem_tabela_de_controlo core-db
    igual "tabelas do 02 (não aplicado)" "f" "$(existe_tabela core-db tipos_dia)"
    # Parcial: só uma das tabelas do 02
    reiniciar core-db
    a_mao core-db "$core"/01-*.sql
    consulta core-db "CREATE TABLE tipos_dia (id TEXT);" >/dev/null
    migrar core "$core"
    saiu_com_erro
    contem "Estado parcial"
    sem_tabela_de_controlo core-db
    igual "tabelas do 02 (não aplicado)" "f" "$(existe_tabela core-db viagens)"
}

caso_6() {
    TITULO="segunda execução: nada a aplicar"
    local core bilhetes sql antes_core antes_bilhetes
    core=$(copia core)
    bilhetes=$(copia bilhetes)
    migrar core "$core"
    saiu_bem
    migrar bilhetes "$bilhetes"
    saiu_bem
    sql="SELECT count(*) || '/' || string_agg(nome || '|' || checksum || '|' || aplicada_em::text || '|' || modo, ',' ORDER BY nome) FROM esquema_migracoes;"
    antes_core=$(consulta core-db "$sql")
    antes_bilhetes=$(consulta bilhetes-db "$sql")
    migrar core "$core"
    saiu_bem
    contem "Nada a aplicar"
    migrar bilhetes "$bilhetes"
    saiu_bem
    contem "Nada a aplicar"
    igual "tabela de controlo do Core" "$antes_core" "$(consulta core-db "$sql")"
    igual "tabela de controlo do Bilhetes" "$antes_bilhetes" "$(consulta bilhetes-db "$sql")"
}

caso_7() {
    TITULO="script com erro: nada dele fica, os seguintes não correm"
    local bilhetes
    bilhetes=$(copia bilhetes)
    printf 'CREATE TABLE teste_erro (id INTEGER);\nSELECT 1/0;\n' >"$bilhetes/06-erro.sql"
    printf 'CREATE TABLE teste_depois (id INTEGER);\n' >"$bilhetes/07-depois.sql"
    migrar bilhetes "$bilhetes"
    saiu_com_erro
    contem "O script 06-erro.sql falhou"
    igual "tabela do 06" "f" "$(existe_tabela bilhetes-db teste_erro)"
    igual "tabela do 07" "f" "$(existe_tabela bilhetes-db teste_depois)"
    # shellcheck disable=SC2059
    igual "registos (só 01 a 05)" "$(printf "$BILHETES_TODOS" aplicada aplicada aplicada aplicada aplicada)" "$(registos bilhetes-db)"
}

caso_8() {
    TITULO="script aplicado editado: recusa"
    local core
    core=$(copia core)
    migrar core "$core"
    saiu_bem
    printf -- '-- comentário acrescentado depois de aplicado\n' >>"$core/01-rede.sql"
    printf 'CREATE TABLE teste_novo (id INTEGER);\n' >"$core/07-novo.sql"
    migrar core "$core"
    saiu_com_erro
    contem "O script 01-rede.sql já foi aplicado em"
    contem "com outro conteúdo. Os scripts aplicados não se editam: cria um script novo."
    igual "tabela do 07 (não aplicado)" "f" "$(existe_tabela core-db teste_novo)"
    # shellcheck disable=SC2059
    igual "registos" "$(printf "$CORE_TODOS" aplicada aplicada aplicada aplicada aplicada aplicada)" "$(registos core-db)"
}

caso_9() {
    TITULO="LF e CRLF: o mesmo checksum"
    local core
    core=$(copia core)
    migrar core "$core"
    saiu_bem
    sed -i 's/$/\r/' "$core"/*.sql
    igual "ficheiros com CRLF" "6" "$(grep -l $'\r' "$core"/*.sql | wc -l | tr -d ' ')"
    migrar core "$core"
    saiu_bem
    contem "Nada a aplicar"
}

caso_10() {
    TITULO="BEGIN/COMMIT de topo: recusa; dentro de \$\$ e comentários: aceita"
    local core bilhetes
    bilhetes=$(copia bilhetes)
    migrar bilhetes "$bilhetes"
    saiu_bem
    contem "Aplicado: 02-tipos-ilimitados-so-passes.sql"
    core=$(copia core)
    cat >"$core/07-bloco.sql" <<'SQL'
-- COMMIT; num comentário
/* ROLLBACK; num comentário /* encaixado */ */
DO $$ BEGIN PERFORM 1; END; $$;
DO $corpo$
BEGIN
    PERFORM 'END; COMMIT;';
END
$corpo$;
SELECT 'BEGIN; COMMIT;';
SQL
    migrar core "$core"
    saiu_bem
    contem "Aplicado: 07-bloco.sql"
    printf 'CREATE TABLE teste_antes (id INTEGER);\n' >"$core/08-antes.sql"
    printf 'CREATE TABLE teste_commit (id INTEGER);\nCOMMIT;\n' >"$core/09-commit.sql"
    migrar core "$core"
    saiu_com_erro
    contem "09-commit.sql, linha 2: COMMIT: os scripts não podem abrir nem fechar transações"
    contem "Nenhum script foi aplicado."
    igual "tabela do 08 (válido, mas nada se aplica)" "f" "$(existe_tabela core-db teste_antes)"
    igual "tabela do 09" "f" "$(existe_tabela core-db teste_commit)"
    # shellcheck disable=SC2059
    igual "registos" "$(printf "$CORE_TODOS" aplicada aplicada aplicada aplicada aplicada aplicada),07-bloco.sql:aplicada" "$(registos core-db)"
}

caso_11() {
    TITULO="notificações, base nova: aplica o 01 e o 02"
    local notificacoes
    notificacoes=$(copia notificacoes)
    migrar notificacoes "$notificacoes"
    saiu_bem
    # shellcheck disable=SC2059
    igual "registos das Notificações" "$(printf "$NOTIFICACOES_TODOS" aplicada aplicada aplicada)" "$(registos notificacoes-db)"
    igual "tabelas (subscricoes, preferencias)" "t|t"         "$(consulta notificacoes-db "SELECT to_regclass('public.subscricoes') IS NOT NULL, to_regclass('public.preferencias') IS NOT NULL;")"
    igual "tabela notificacoes"               "t"           "$(consulta notificacoes-db "SELECT to_regclass('public.notificacoes') IS NOT NULL;")"
    igual "subscricoes.ativa por omissão" "t"         "$(consulta notificacoes-db "INSERT INTO subscricoes (passageiro_id, tipo, alvo_id) VALUES ('p1', 'linha', 'L1') RETURNING ativa;" | head -n 1)"
}

caso_12() {
    TITULO="notificações, base de dev existente (01 pelo initdb.d): o 01 regista-se e o 02 aplica-se"
    local notificacoes
    notificacoes=$(copia notificacoes)
    a_mao notificacoes-db "$notificacoes"/01-*.sql
    sem_tabela_de_controlo notificacoes-db
    migrar notificacoes "$notificacoes"
    saiu_bem
    # shellcheck disable=SC2059
    igual "registos das Notificações" "$(printf "$NOTIFICACOES_TODOS" aplicada aplicada aplicada)" "$(registos notificacoes-db)"
    consulta notificacoes-db "INSERT INTO subscricoes (passageiro_id, tipo, alvo_id) VALUES ('p1', 'paragem', 'P1');" >/dev/null
    migrar notificacoes "$notificacoes"
    saiu_bem
    contem "Nada a aplicar"
    igual "subscrições (não são tocadas)" "1" "$(consulta notificacoes-db "SELECT count(*) FROM subscricoes;")"
    printf -- '-- comentário acrescentado depois de aplicado
' >>"$notificacoes/02-subscricoes.sql"
    migrar notificacoes "$notificacoes"
    saiu_com_erro
    contem "O script 02-subscricoes.sql já foi aplicado em"
}

# --- Proteção da limpeza: recusa outra base e não apaga nada ---
CASO=0
TITULO="proteção da limpeza"
: >"$TMP/saida"
: >"$TMP/falhas"
consulta core-db "CREATE TABLE sentinela (id INTEGER);" >/dev/null
if reiniciar core-db outra_base 2>/dev/null; then
    falhar "a limpeza devia ter recusado uma base com outro nome"
fi
igual "sentinela depois da recusa" "t" "$(existe_tabela core-db sentinela)"

TOTAL=12
OK=0
for ((CASO = 1; CASO <= TOTAL; CASO++)); do
    antes=$(wc -l <"$TMP/falhas")
    : >"$TMP/saida"
    TITULO="caso ${CASO}"
    set +e
    (
        set -e
        reiniciar core-db
        reiniciar bilhetes-db
        reiniciar notificacoes-db
        "caso_${CASO}"
    )
    rc=$?
    set -e
    [[ $rc -eq 0 ]] || falhar "erro inesperado no próprio teste (código ${rc})"
    depois=$(wc -l <"$TMP/falhas")
    [[ "$antes" -ne "$depois" ]] || OK=$((OK + 1))
done

if [[ -s "$TMP/falhas" ]]; then
    cat "$TMP/falhas" >&2
    echo "FALHOU: ${OK}/${TOTAL} casos OK" >&2
    exit 1
fi
echo "OK ${TOTAL}/${TOTAL}"
