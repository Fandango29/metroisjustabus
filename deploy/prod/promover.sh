#!/usr/bin/env bash
# Promoção de um serviço para produção na VM metro-prod, com smoke test e rollback (issue #37).
# Usado pelo workflow "Promover para produção" (.github/workflows/promover-prod.yml) no runner
# [self-hosted, prod], depois de o workflow confirmar quem o lançou e que o SHA passou na
# pipeline ci-cd-<serviço>.yml na main (incluindo o deploy em dev).
#
# Só o serviço escolhido muda: a linha <SERVIÇO>_IMAGE do .env e o seu contentor. As bases,
# os outros serviços e a configuração (nginx, compose) ficam como o arranque os deixou.
#
# 1. Antes de mexer em produção: a imagem existe no GHCR, a versão atual é lida e a imagem
#    nova é descarregada. Se algo falhar aqui, a produção não muda.
# 2. Troca só a linha <SERVIÇO>_IMAGE do .env, de forma atómica e com permissões 600.
# 3. Recria só esse contentor (--no-deps), à espera do healthcheck. No blue-green da semana 3
#    (RNF-16) é este passo que muda: a versão nova arranca noutro contentor e troca-se o
#    destino em nginx/destinos.conf.
# 4. Smoke test pelo nginx: health e versão (serviço e SHA).
# 5. Se falhar, repõe a versão anterior, confirma que ficou saudável e termina com erro.
# 6. Acrescenta uma linha JSON a historico-promocoes.jsonl (métricas DORA) e ao resumo do job.
#
# Uso:
#   ./promover.sh --servico core|bilhetes|notificacoes|web --sha <sha> --quem <conta>
#                 [--simular-falha] [--pasta ~/metroisjustabus-prod] [--ficheiro-env <pasta>/.env]
#                 [--url-local http://localhost] [--tentativas <n>] [--intervalo <segundos>]

set -euo pipefail

erro() {
    echo "::error::$*" >&2
    exit 1
}

e_inteiro() {
    [[ "$1" =~ ^[0-9]+$ ]]
}

REGISTO="ghcr.io/fandango29/metroisjustabus"
SUFIXO_FALHA="-simulacao-de-falha"
ESPERA_SEGUNDOS=180

# --- Argumentos (validados antes de qualquer outra coisa) ---
SERVICO=""
SHA_NOVO=""
QUEM=""
SIMULAR_FALHA=false
PASTA="${HOME}/metroisjustabus-prod"
FICHEIRO_ENV=""
URL_LOCAL="http://localhost"
TENTATIVAS=20
INTERVALO_SEGUNDOS=3

while [[ $# -gt 0 ]]; do
    case "$1" in
        --servico | --sha | --quem | --pasta | --ficheiro-env | --url-local | --tentativas | --intervalo)
            [[ $# -ge 2 ]] || erro "Falta o valor da opção $1."
            case "$1" in
                --servico) SERVICO="$2" ;;
                --sha) SHA_NOVO="$2" ;;
                --quem) QUEM="$2" ;;
                --pasta) PASTA="$2" ;;
                --ficheiro-env) FICHEIRO_ENV="$2" ;;
                --url-local) URL_LOCAL="$2" ;;
                --tentativas) TENTATIVAS="$2" ;;
                --intervalo) INTERVALO_SEGUNDOS="$2" ;;
            esac
            shift 2
            ;;
        --simular-falha)
            SIMULAR_FALHA=true
            shift
            ;;
        *)
            erro "Opção desconhecida: $1"
            ;;
    esac
done

case "$SERVICO" in
    core | bilhetes | notificacoes | web) ;;
    "") erro "Falta a opção obrigatória --servico." ;;
    *) erro "Serviço inválido: '${SERVICO}' (valores aceites: core, bilhetes, notificacoes, web)." ;;
esac
[[ "$SHA_NOVO" =~ ^[0-9a-f]{40}$ ]] ||
    erro "SHA inválido: '${SHA_NOVO}' (40 caracteres hexadecimais, em minúsculas)."
# Nome de uma conta do GitHub (vai para o histórico e para o resumo do job)
[[ "$QUEM" =~ ^[A-Za-z0-9][A-Za-z0-9-]*$ ]] || erro "Conta inválida em --quem: '${QUEM}'."
[[ -n "$PASTA" && "$PASTA" == /* ]] || erro "A pasta tem de ser um caminho absoluto: '${PASTA}'."
FICHEIRO_ENV="${FICHEIRO_ENV:-${PASTA}/.env}"
[[ "$FICHEIRO_ENV" == /* ]] || erro "O ficheiro de ambiente tem de ser um caminho absoluto: '${FICHEIRO_ENV}'."
[[ "$URL_LOCAL" =~ ^https?://[^/[:space:]]+$ ]] ||
    erro "URL local inválido: '${URL_LOCAL}' (p. ex. http://localhost, sem barra final)."
e_inteiro "$TENTATIVAS" || erro "Número de tentativas inválido: '${TENTATIVAS}'."
e_inteiro "$INTERVALO_SEGUNDOS" || erro "Intervalo inválido: '${INTERVALO_SEGUNDOS}'."

for comando in docker jq curl awk; do
    command -v "$comando" >/dev/null || erro "Falta o comando '${comando}' na VM (ver README.md, pré-requisitos)."
done

VARIAVEL="${SERVICO^^}_IMAGE"
IMAGEM_NOVA="${REGISTO}-${SERVICO}:${SHA_NOVO}"
HISTORICO="${PASTA}/historico-promocoes.jsonl"
INICIO="$(date -u +%Y-%m-%dT%H:%M:%SZ)"

IMAGEM_ANTERIOR=""
SHA_ANTERIOR=""
# true a partir do momento em que o .env foi alterado
ALTERADO=false
# Preenchido quando a promoção fica registada no histórico
RESULTADO=""

# --- Histórico e resumo do job ---
# Os acentos graves nos printf são Markdown do resumo, não substituições de comandos
# shellcheck disable=SC2016
registar() {
    RESULTADO="$1"
    local linha
    linha=$(jq -nc \
        --arg data "$INICIO" \
        --arg quem "$QUEM" \
        --arg servico "$SERVICO" \
        --arg sha_anterior "$SHA_ANTERIOR" \
        --arg sha_novo "$SHA_NOVO" \
        --arg resultado "$RESULTADO" \
        --argjson duracao_s "$SECONDS" \
        '{data: $data, quem: $quem, servico: $servico, sha_anterior: $sha_anterior,
          sha_novo: $sha_novo, resultado: $resultado, duracao_s: $duracao_s}')
    printf '%s\n' "$linha" >>"$HISTORICO"
    echo "Registado em ${HISTORICO}: ${linha}"
    if [[ -n "${GITHUB_STEP_SUMMARY:-}" ]]; then
        {
            printf '### Promoção para produção: %s (%s)\n\n' "$SERVICO" "$RESULTADO"
            printf '| Data (UTC) | Quem | Serviço | SHA anterior | SHA novo | Resultado | Duração |\n'
            printf '| --- | --- | --- | --- | --- | --- | --- |\n'
            printf '| %s | %s | %s | `%s` | `%s` | **%s** | %s s |\n\n' \
                "$INICIO" "$QUEM" "$SERVICO" "$SHA_ANTERIOR" "$SHA_NOVO" "$RESULTADO" "$SECONDS"
            printf 'Linha acrescentada a `historico-promocoes.jsonl`:\n\n```json\n%s\n```\n' "$linha"
        } >>"$GITHUB_STEP_SUMMARY"
    fi
}

# Garante que nenhuma promoção que mexeu no .env fica sem registo, mesmo se o script parar a
# meio; e que uma falha antes disso diz no resumo que a produção não mudou.
# Chamada pelo trap EXIT (SC2329); acentos graves em Markdown (SC2016)
# shellcheck disable=SC2329,SC2016
ao_sair() {
    local codigo=$?
    [[ -z "$RESULTADO" ]] || return 0
    if [[ "$ALTERADO" == true ]]; then
        echo "::error::A promoção parou a meio. Confirmar a linha ${VARIAVEL} e o contentor ${SERVICO} em ${PASTA}." >&2
        registar erro
    elif [[ "$codigo" -ne 0 && -n "${GITHUB_STEP_SUMMARY:-}" ]]; then
        printf '### Promoção para produção: %s para `%s` não foi feita\n\nA produção não foi alterada (ver o erro no log do job).\n' \
            "$SERVICO" "$SHA_NOVO" >>"$GITHUB_STEP_SUMMARY"
    fi
}
trap ao_sair EXIT
# Um job cancelado envia SIGTERM: sair pelo exit para o trap acima correr
trap 'exit 143' TERM INT

# --- Ficheiro de ambiente: só se lê e escreve a linha deste serviço; nunca se mostra ---
ler_imagem() {
    awk -v chave="$VARIAVEL" 'index($0, chave "=") == 1 { print substr($0, length(chave) + 2) }' "$FICHEIRO_ENV"
}

# Escreve a cópia nova ao lado (umask 077 e chmod 600) e troca-a com mv, que é atómico na
# mesma pasta: o compose nunca vê um ficheiro a meio. A linha tem de existir uma só vez.
escrever_imagem() {
    local valor="$1" novo="${FICHEIRO_ENV}.novo"
    rm -f "$novo"
    if ! (
        umask 077
        awk -v chave="$VARIAVEL" -v valor="$valor" '
            index($0, chave "=") == 1 { print chave "=" valor; n++; next }
            { print }
            END { exit (n == 1 ? 0 : 1) }' "$FICHEIRO_ENV" >"$novo" &&
            chmod 600 "$novo" &&
            mv -f "$novo" "$FICHEIRO_ENV"
    ); then
        rm -f "$novo"
        return 1
    fi
}

# --- Docker: só o contentor deste serviço ---
subir() {
    echo "A recriar só o contentor ${SERVICO} (à espera do healthcheck)"
    docker compose --env-file "$FICHEIRO_ENV" up -d --no-build --no-deps \
        --wait --wait-timeout "$ESPERA_SEGUNDOS" "$SERVICO"
}

mostrar_estado() {
    docker compose --env-file "$FICHEIRO_ENV" ps -a \
        --format "table {{.Service}}\t{{.Image}}\t{{.State}}\t{{.Status}}" "$SERVICO" || true
}

# --- Smoke test pelo nginx, como um browser o veria ---
# Repete o pedido até passar no filtro jq (sem filtro, basta a resposta ser 2xx). O nginx
# resolve os nomes em execução e pode levar alguns segundos a ver o contentor novo.
verificar() {
    local descricao="$1" caminho="$2" filtro="$3" i resposta
    for ((i = 1; i <= TENTATIVAS; i++)); do
        if resposta=$(curl -fsS --max-time 5 "${URL_LOCAL}${caminho}" 2>/dev/null) &&
            { [[ -z "$filtro" ]] || jq -e "$filtro" >/dev/null 2>&1 <<<"$resposta"; }; then
            echo "OK: ${descricao}"
            return 0
        fi
        sleep "$INTERVALO_SEGUNDOS"
    done
    echo "::error::Falhou a verificação: ${descricao} (${caminho})." >&2
    return 1
}

# Para a web, o /health pelo nginx é o do próprio nginx (rotas.conf) e não chega à Web App:
# o /health da Web App é o healthcheck do contentor, que o --wait do subir() já exige.
smoke_test() {
    local sha="$1" sufixo="$2"
    if [[ "$SERVICO" == web ]]; then
        verificar "web na versão ${sha}" "/version${sufixo}" \
            ".servico == \"web\" and .commit == \"${sha}\"" &&
            verificar "a Web App responde em /" "/" ""
    else
        verificar "${SERVICO} saudável" "/api/${SERVICO}/health${sufixo}" '.status == "ok"' &&
            verificar "${SERVICO} na versão ${sha}" "/api/${SERVICO}/version" \
                ".servico == \"${SERVICO}\" and .commit == \"${sha}\""
    fi
}

# --- 1. Antes de mexer em produção ---
[[ -f "${PASTA}/docker-compose.yml" && -f "$FICHEIRO_ENV" ]] ||
    erro "Não há ambiente de produção em ${PASTA}. Correr primeiro o workflow \"Arranque da produção\"."
cd "$PASTA"

# A versão atual vem da linha <SERVIÇO>_IMAGE (é para ela que o rollback volta)
IMAGEM_ANTERIOR="$(ler_imagem)"
PADRAO_IMAGEM="^${REGISTO//./\\.}-${SERVICO}:([0-9a-f]{40})$"
[[ "$IMAGEM_ANTERIOR" =~ $PADRAO_IMAGEM ]] ||
    erro "A linha ${VARIAVEL} do ficheiro de ambiente não tem uma imagem válida. Correr o arranque."
SHA_ANTERIOR="${BASH_REMATCH[1]}"
echo "Em produção: ${SERVICO} na versão ${SHA_ANTERIOR}"

# A imagem tem de existir no GHCR (nunca é construída na VM)
docker manifest inspect "$IMAGEM_NOVA" >/dev/null 2>&1 ||
    erro "A imagem ${IMAGEM_NOVA} não existe no GHCR (ou falta o login no GHCR)."
echo "Imagem encontrada: ${IMAGEM_NOVA}"
echo "A descarregar ${IMAGEM_NOVA}"
docker pull --quiet "$IMAGEM_NOVA" >/dev/null || erro "Falhou o docker pull de ${IMAGEM_NOVA}."

if [[ "$SHA_ANTERIOR" == "$SHA_NOVO" ]]; then
    echo "Esta versão já está em produção: o contentor não muda e o smoke test confirma-a."
fi

# --- 2. a 4. Versão nova e smoke test ---
SUFIXO=""
if [[ "$SIMULAR_FALHA" == true ]]; then
    echo "ATENÇÃO: falha do smoke test simulada (demonstração do rollback)"
    SUFIXO="$SUFIXO_FALHA"
fi

escrever_imagem "$IMAGEM_NOVA" || erro "Não foi possível atualizar a linha ${VARIAVEL} do ficheiro de ambiente."
ALTERADO=true
echo "A promover ${SERVICO}: ${SHA_ANTERIOR} -> ${SHA_NOVO}"

if subir && smoke_test "$SHA_NOVO" "$SUFIXO"; then
    registar sucesso
    echo "Promoção concluída: ${IMAGEM_NOVA}"
    exit 0
fi

# --- 5. Rollback para a versão anterior (sem a simulação de falha) ---
echo "::error::O smoke test falhou para ${IMAGEM_NOVA}. A repor ${IMAGEM_ANTERIOR}." >&2
if escrever_imagem "$IMAGEM_ANTERIOR" && subir && smoke_test "$SHA_ANTERIOR" ""; then
    registar rollback
    echo "::error::Rollback concluído: ${SERVICO} de novo na versão ${SHA_ANTERIOR}. A promoção falhou." >&2
else
    mostrar_estado
    registar rollback_falhou
    echo "::error::O rollback também falhou. Ver: docker compose logs ${SERVICO} (em ${PASTA})." >&2
fi
exit 1
