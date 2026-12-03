#!/usr/bin/env bash
# Migrações do esquema do Core, do Bilhetes e das Notificações (#76, #92).
#
# Aplica, por ordem, os scripts NN-nome.sql da pasta do serviço que ainda não foram aplicados
# na sua base, e regista cada um na tabela de controlo esquema_migracoes (nome, checksum
# SHA-256, data e modo). Um script já aplicado nunca volta a correr, e não pode ser editado:
# se o conteúdo mudou, nada é aplicado. Ver deploy/dev/README.md, "Migrações do esquema".
#
# Uso:
#   bash migrar.sh --servico core|bilhetes|notificacoes [--pasta <dir>] [-- <argumentos do docker compose>]
#
#   --pasta   pasta dos scripts (por omissão, init-db/, init-db-bilhetes/ ou init-db-notificacoes/ ao lado deste ficheiro)
#   -- ...    argumentos do docker compose antes do "exec" (por omissão, -f docker-compose.yml
#             desta pasta, o ambiente de dev). Ex.: -- -p <projeto> --env-file <ficheiro> -f <compose>
#
# O psql corre dentro do contentor da base (docker compose exec), pelo socket local e com o
# utilizador e a base do próprio contentor: nenhuma password passa pelos argumentos nem pelos logs.

set -euo pipefail

SERVICO=""

erro() {
    echo "[migrar ${SERVICO:-?}] ERRO: $*" >&2
    exit 1
}

info() {
    echo "[migrar ${SERVICO}] $*"
}

# Uma linha de erro por elemento (sem sair)
listar_erros() {
    local linha
    for linha in "$@"; do
        echo "[migrar ${SERVICO}] ERRO: ${linha}" >&2
    done
}

DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
PASTA=""
ARGS_COMPOSE=()

while [[ $# -gt 0 ]]; do
    case "$1" in
        --servico | --pasta)
            [[ $# -ge 2 ]] || erro "Falta o valor da opção $1."
            case "$1" in
                --servico) SERVICO="$2" ;;
                --pasta) PASTA="$2" ;;
            esac
            shift 2
            ;;
        --)
            shift
            ARGS_COMPOSE=("$@")
            break
            ;;
        *)
            erro "Opção desconhecida: $1"
            ;;
    esac
done

case "$SERVICO" in
    core)
        BASE_DADOS=core-db
        PASTA=${PASTA:-$DIR/init-db}
        ;;
    bilhetes)
        BASE_DADOS=bilhetes-db
        PASTA=${PASTA:-$DIR/init-db-bilhetes}
        ;;
    notificacoes)
        BASE_DADOS=notificacoes-db
        PASTA=${PASTA:-$DIR/init-db-notificacoes}
        ;;
    "") erro "Falta a opção obrigatória --servico." ;;
    *) erro "Serviço inválido: '$SERVICO' (valores aceites: core, bilhetes, notificacoes)." ;;
esac
[[ -d "$PASTA" ]] || erro "A pasta dos scripts não existe: $PASTA"
if [[ ${#ARGS_COMPOSE[@]} -eq 0 ]]; then
    ARGS_COMPOSE=(-f "$DIR/docker-compose.yml")
fi

TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

# psql dentro do contentor da base. Os argumentos extra vão para o psql (p. ex. -v nome=valor).
psql_base() {
    docker compose "${ARGS_COMPOSE[@]}" exec -T "$BASE_DADOS" \
        sh -c 'exec psql -X -q -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" "$@"' psql "$@"
}

# Consulta só de leitura: uma linha por registo, campos separados por "|"
consultar() {
    printf '%s\n' "$1" | psql_base -At
}

# Procura BEGIN/START/COMMIT/END/ROLLBACK no início de uma instrução de topo. Ignora os
# comentários (-- e /* */), as strings ('...' e "...") e os blocos $$...$$ / $tag$...$tag$, por
# isso o BEGIN/END de um DO $$ ... $$ passa. Recusa também um ficheiro que acaba com algum
# destes por fechar. Escreve "linha: palavra" por cada problema e sai com 1 se houver algum.
# Awk POSIX (corre com o mawk da metro-dev e com o gawk do Git Bash).
read -r -d '' AWK_TRANSACOES <<'AWK' || true
BEGIN {
    proibidas["BEGIN"] = 1; proibidas["START"] = 1; proibidas["COMMIT"] = 1
    proibidas["END"] = 1; proibidas["ROLLBACK"] = 1
}
{ texto = texto $0 "\n" }
function avancar(ate,   seg) {
    seg = substr(texto, i, ate - i)
    linha += gsub(/\n/, "", seg)
    i = ate
}
END {
    n = length(texto); i = 1; linha = 1; procura = 1; mau = 0; aberto = ""
    while (i <= n && aberto == "") {
        c = substr(texto, i, 1); c2 = substr(texto, i, 2)
        if (c2 == "--") {
            p = index(substr(texto, i), "\n")
            if (p == 0) { i = n + 1 } else { avancar(i + p - 1) }
            continue
        }
        if (c2 == "/*") {
            profundidade = 1; avancar(i + 2)
            while (i <= n && profundidade > 0) {
                d2 = substr(texto, i, 2)
                if (d2 == "/*") { profundidade++; avancar(i + 2) }
                else if (d2 == "*/") { profundidade--; avancar(i + 2) }
                else { avancar(i + 1) }
            }
            if (profundidade > 0) { aberto = "um comentário /*" }
            continue
        }
        if (c == "'" || c == "\"") {
            procura = 0; j = i + 1
            while (1) {
                p = index(substr(texto, j), c)
                if (p == 0) { aberto = "uma string " c; break }
                j = j + p
                if (substr(texto, j, 1) == c) { j++; continue }
                break
            }
            if (aberto == "") { avancar(j) }
            continue
        }
        if (c == "$") {
            resto = substr(texto, i)
            if (match(resto, /^\$([A-Za-z_][A-Za-z0-9_]*)?\$/)) {
                procura = 0; marca = substr(resto, 1, RLENGTH)
                p = index(substr(texto, i + RLENGTH), marca)
                if (p == 0) { aberto = "um bloco " marca; continue }
                avancar(i + RLENGTH + p - 1 + length(marca))
                continue
            }
        }
        if (c == ";") { procura = 1; avancar(i + 1); continue }
        if (procura && c ~ /[A-Za-z_]/) {
            resto = substr(texto, i)
            match(resto, /^[A-Za-z_][A-Za-z0-9_]*/)
            palavra = toupper(substr(resto, 1, RLENGTH))
            procura = 0
            if (palavra in proibidas) { print linha ": " palavra; mau = 1 }
            avancar(i + RLENGTH)
            continue
        }
        if (c !~ /[ \t\n\r\f]/) { procura = 0 }
        avancar(i + 1)
    }
    if (aberto != "") { print "o ficheiro acaba com " aberto " por fechar"; mau = 1 }
    exit mau
}
AWK

# --- 1. Os scripts da pasta (validados antes de tocar na base) ---
FICHEIROS=()
declare -A CHECKSUM=()
declare -A NUMEROS=()
problemas=()
shopt -s nullglob
for caminho in "$PASTA"/*.sql; do
    nome=$(basename "$caminho")
    if [[ ! "$nome" =~ ^([0-9]{2})-[a-z0-9-]+\.sql$ ]]; then
        problemas+=("Nome inválido: $nome (formato NN-nome.sql, só minúsculas, algarismos e hífenes).")
        continue
    fi
    numero=${BASH_REMATCH[1]}
    if [[ -n "${NUMEROS[$numero]:-}" ]]; then
        problemas+=("Número repetido: $nome e ${NUMEROS[$numero]}.")
        continue
    fi
    NUMEROS[$numero]=$nome
    # O texto é normalizado (sem \r): o checksum é calculado sobre ele e é ele que vai para o
    # psql. Um ficheiro com CRLF tem o mesmo checksum que o mesmo ficheiro com LF.
    tr -d '\r' <"$caminho" >"$TMP/$nome"
    CHECKSUM[$nome]=$(sha256sum "$TMP/$nome" | cut -d' ' -f1)
    if ! achados=$(awk "$AWK_TRANSACOES" "$TMP/$nome"); then
        while IFS= read -r achado; do
            problemas+=("$nome, linha $achado: os scripts não podem abrir nem fechar transações (cada script já corre numa transação própria).")
        done <<<"$achados"
    fi
    FICHEIROS+=("$nome")
done
shopt -u nullglob
if [[ ${#problemas[@]} -gt 0 ]]; then
    listar_erros "${problemas[@]}"
    erro "Nenhum script foi aplicado."
fi
[[ ${#FICHEIROS[@]} -gt 0 ]] || erro "Não há scripts .sql em $PASTA."
# A ordem de aplicação é a do nome (os números têm sempre dois algarismos)
mapfile -t FICHEIROS < <(printf '%s\n' "${FICHEIROS[@]}" | LC_ALL=C sort)

# --- 2. Linha de base (só quando a tabela de controlo ainda não existe) ---
# Verificações fixas, só para os scripts anteriores a este mecanismo (aplicados pelo initdb.d
# ou à mão com o psql, sem registo). Cada script conta como aplicado quando todos os seus
# objetos existem. Os scripts novos (Core 05+, Bilhetes 06+, Notificações 02+) não entram nesta lista.
# O 01-notificacoes.sql só tem comentários (não cria nenhum objeto): não há nada a detetar, e
# correr uma segunda vez um script sem comandos não tem efeito. Por isso a lista das Notificações
# é vazia e o 01 conta como por aplicar (corre, sem efeito, e fica registado).
# Formato: "<script> tabela <nome>", "<script> coluna <tabela>.<coluna>" ou
# "<script> restricao <nome>". São constantes deste ficheiro (nada vem de fora).
case "$SERVICO" in
    core)
        LINHA_DE_BASE=(
            "01-rede.sql tabela linhas"
            "01-rede.sql tabela paragens"
            "01-rede.sql tabela linha_paragens"
            "02-horarios-perturbacoes.sql tabela tipos_dia"
            "02-horarios-perturbacoes.sql tabela calendario_excecoes"
            "02-horarios-perturbacoes.sql tabela viagens"
            "02-horarios-perturbacoes.sql tabela viagem_horas"
            "02-horarios-perturbacoes.sql tabela perturbacoes"
            "02-horarios-perturbacoes.sql tabela perturbacao_paragens_nao_servidas"
            "02-horarios-perturbacoes.sql tabela outbox"
            "03-linhas-ativas.sql coluna linhas.ativa"
        )
        ;;
    bilhetes)
        LINHA_DE_BASE=(
            "01-bilhetes.sql tabela tipos_bilhete"
            "01-bilhetes.sql tabela bilhetes"
            "02-tipos-ilimitados-so-passes.sql restricao tipos_bilhete_ilimitado_so_passes"
            "03-primeira-validacao.sql coluna bilhetes.primeira_validacao_em"
            "04-outbox.sql tabela outbox"
        )
        ;;
    notificacoes)
        LINHA_DE_BASE=()
        ;;
esac

linha_de_base() {
    local entrada script tipo alvo expressao sql=""
    local -A total=() existentes=()
    for entrada in "${LINHA_DE_BASE[@]}"; do
        read -r script tipo alvo <<<"$entrada"
        case "$tipo" in
            tabela) expressao="to_regclass('public.${alvo}') IS NOT NULL" ;;
            coluna) expressao="EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema = 'public' AND table_name = '${alvo%%.*}' AND column_name = '${alvo#*.}')" ;;
            restricao) expressao="EXISTS (SELECT 1 FROM pg_constraint WHERE conname = '${alvo}')" ;;
        esac
        sql+="${sql:+ UNION ALL }SELECT '${script}', (${expressao})::int"
    done
    local resultado="" nome existe
    # Sem verificações (Notificações) não há nada a perguntar à base
    [[ -z "$sql" ]] || resultado=$(consultar "${sql};")
    while IFS='|' read -r nome existe; do
        [[ -n "$nome" ]] || continue
        total[$nome]=$((${total[$nome]:-0} + 1))
        existentes[$nome]=$((${existentes[$nome]:-0} + existe))
    done <<<"$resultado"

    # Estado de cada script da pasta, pela ordem
    local estados=() aplicados=() parciais=() visto_por_aplicar=false inesperado=false estado
    for nome in "${FICHEIROS[@]}"; do
        if [[ -z "${total[$nome]:-}" || "${existentes[$nome]}" -eq 0 ]]; then
            estado="por aplicar"
            visto_por_aplicar=true
        elif [[ "${existentes[$nome]}" -eq "${total[$nome]}" ]]; then
            estado="aplicado"
            aplicados+=("$nome")
            [[ "$visto_por_aplicar" == false ]] || inesperado=true
        else
            estado="parcial (${existentes[$nome]} de ${total[$nome]} objetos)"
            parciais+=("$nome")
        fi
        estados+=("${nome}: ${estado}")
    done
    if [[ ${#parciais[@]} -gt 0 || "$inesperado" == true ]]; then
        listar_erros "${estados[@]}"
        if [[ ${#parciais[@]} -gt 0 ]]; then
            erro "Estado parcial: só parte dos objetos de ${parciais[*]} existe na base. Nada foi escrito; corrige a base à mão antes de migrar."
        fi
        erro "Estado inesperado: há scripts aplicados depois de um por aplicar. Nada foi escrito; corrige a base à mão antes de migrar."
    fi

    # Tabela de controlo e registos da linha de base numa só transação
    local entrada_sql args=() k=0
    entrada_sql="BEGIN;
SET LOCAL client_min_messages = warning;
CREATE TABLE esquema_migracoes (
    nome        TEXT        PRIMARY KEY,
    checksum    CHAR(64)    NOT NULL,
    aplicada_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    modo        TEXT        NOT NULL CHECK (modo IN ('aplicada', 'linha de base'))
);
"
    for nome in "${aplicados[@]}"; do
        k=$((k + 1))
        args+=(-v "nome_${k}=${nome}" -v "checksum_${k}=${CHECKSUM[$nome]}")
        entrada_sql+="INSERT INTO esquema_migracoes (nome, checksum, modo) VALUES (:'nome_${k}', :'checksum_${k}', 'linha de base');
"
    done
    entrada_sql+="COMMIT;"
    printf '%s\n' "$entrada_sql" | psql_base "${args[@]}" ||
        erro "Não foi possível criar a tabela de controlo esquema_migracoes. Nada foi escrito."
    info "Tabela de controlo criada (linha de base)."
    for nome in "${aplicados[@]}"; do
        info "Linha de base: ${nome} (já estava aplicado; não corre)."
    done
}

existe=$(consultar "SELECT to_regclass('public.esquema_migracoes') IS NOT NULL;")
if [[ "$existe" != t ]]; then
    linha_de_base
fi

# --- 3. Comparar com o que já foi aplicado ---
declare -A APLICADA_EM=()
problemas=()
registos=$(consultar "SELECT nome, checksum, to_char(aplicada_em AT TIME ZONE 'Europe/Lisbon', 'YYYY-MM-DD HH24:MI:SS') FROM esquema_migracoes ORDER BY nome;")
while IFS='|' read -r nome checksum aplicada_em; do
    [[ -n "$nome" ]] || continue
    APLICADA_EM[$nome]=$aplicada_em
    if [[ -z "${CHECKSUM[$nome]:-}" ]]; then
        echo "::warning::[migrar ${SERVICO}] O script ${nome} está registado na base mas já não está na pasta."
    elif [[ "${CHECKSUM[$nome]}" != "$checksum" ]]; then
        problemas+=("O script ${nome} já foi aplicado em ${aplicada_em} com outro conteúdo. Os scripts aplicados não se editam: cria um script novo.")
    fi
done <<<"$registos"
if [[ ${#problemas[@]} -gt 0 ]]; then
    listar_erros "${problemas[@]}"
    erro "Nenhum script foi aplicado."
fi

POR_APLICAR=()
for nome in "${FICHEIROS[@]}"; do
    [[ -n "${APLICADA_EM[$nome]:-}" ]] || POR_APLICAR+=("$nome")
done
if [[ ${#POR_APLICAR[@]} -eq 0 ]]; then
    info "Nada a aplicar (${#FICHEIROS[@]} scripts, todos registados)."
    exit 0
fi

# --- 4. Aplicar cada script numa transação, com o seu registo ---
# Com um erro, o ON_ERROR_STOP faz o psql sair: a transação não chega ao COMMIT, nada desse
# script fica, e os seguintes não correm. A chave primária do nome impede que duas execuções
# simultâneas registem o mesmo script.
for nome in "${POR_APLICAR[@]}"; do
    info "A aplicar ${nome}"
    if ! {
        printf 'BEGIN;\nSET LOCAL client_min_messages = warning;\n'
        cat "$TMP/$nome"
        printf '\n;\nINSERT INTO esquema_migracoes (nome, checksum, modo) VALUES (:%s, :%s, %s);\nCOMMIT;\n' \
            "'migracao_nome'" "'migracao_checksum'" "'aplicada'"
    } | psql_base -v "migracao_nome=${nome}" -v "migracao_checksum=${CHECKSUM[$nome]}"; then
        erro "O script ${nome} falhou: nada dele ficou aplicado e os scripts seguintes não correram."
    fi
    info "Aplicado: ${nome}"
done
info "Migração concluída: ${#POR_APLICAR[@]} script(s) aplicado(s)."
