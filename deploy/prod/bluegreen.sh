#!/usr/bin/env bash
# Blue-green de um serviço, com verificação e rollback automático (RNF-16, issue #77).
# Ver BLUEGREEN.md. Usado pelos workflows "Promover para produção" (promover-prod.yml, troca) e
# "Rollback da produção" (rollback-prod.yml), e pelo arrancar.sh (--gerar-inicial).
#
# Cada serviço tem duas cores (docker-compose.cores.yml): <serviço>-blue e <serviço>-green, cada
# uma com a sua linha <SERVIÇO>_<COR>_IMAGE no .env. A cor que recebe o tráfego é a do
# nginx/cores/ativas.conf, gerado só por este script.
#
# Troca (--servico S --sha X):
#   1. Confirma a imagem (GHCR, ou --imagem-local nos testes) e aplica as migrações (Core,
#      Bilhetes e Notificações). Se algo falhar aqui, nada muda.
#   2. Escreve a linha da cor inativa no .env e sobe essa cor, à espera do healthcheck.
#   3. Verifica-a pela rede interna (a partir do contentor do nginx): health e versão X. Se
#      falhar, pára-a e o nginx não muda (falhou_antes_da_troca).
#   4. Gera o ativas.conf com a cor nova, "nginx -t" e "nginx -s reload".
#   5. Verifica pelo nginx da frente (versão X) e observa durante --observar segundos. Qualquer
#      falha dá rollback automático: a cor anterior (ainda a correr) volta a ser a ativa.
#   6. Se tudo correu bem, pára a cor anterior (o contentor fica, para o rollback manual).
# Rollback manual (--servico S --rollback): os passos 2 a 6 para a outra cor, com a imagem que
#   já está na sua linha do .env (sem migrações).
# Arranque (--gerar-inicial): escreve o ativas.conf com tudo a blue, se ainda não existir.
#
# Cada troca e rollback acrescenta uma linha a historico-promocoes.jsonl (as chaves das
# promoções de antes do blue-green e mais acao, cor_anterior e cor_nova) e ao resumo do job.
#
# Uso:
#   ./bluegreen.sh --servico core|bilhetes|notificacoes|web --sha <sha> --quem <conta>
#                  [--migracoes <pasta dos scripts>] (obrigatório no core, no bilhetes e nas notificações)
#                  [--simular-falha] [--observar <segundos>]
#   ./bluegreen.sh --servico <serviço> --rollback --quem <conta>
#   ./bluegreen.sh --gerar-inicial
# Opções comuns:
#   [--pasta ~/metroisjustabus-prod] [--ficheiro-env <pasta>/.env] [--url-local http://127.0.0.1:8080]
#   [--tentativas <n>] [--intervalo <segundos>] [--espera <segundos>]
#   [--registo ghcr.io/fandango29/metroisjustabus] [--imagem-local] [--migrar <migrar.sh>]
#   [--projeto <nome do projeto compose>] [--compose-extra <ficheiro compose>] (só nos testes)

set -euo pipefail

erro() {
    echo "::error::$*" >&2
    exit 1
}

e_inteiro() {
    [[ "$1" =~ ^[0-9]+$ ]]
}

DIR_SCRIPT=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
SUFIXO_FALHA="-simulacao-de-falha"
SERVICOS=(core bilhetes notificacoes web)

# --- Argumentos (validados antes de qualquer outra coisa) ---
SERVICO=""
SHA_NOVO=""
QUEM=""
ACAO=""
SIMULAR_FALHA=false
IMAGEM_LOCAL=false
PASTA="${HOME}/metroisjustabus-prod"
FICHEIRO_ENV=""
URL_LOCAL="http://127.0.0.1:8080"
TENTATIVAS=20
INTERVALO_SEGUNDOS=3
ESPERA_SEGUNDOS=180
OBSERVAR_SEGUNDOS=30
REGISTO="ghcr.io/fandango29/metroisjustabus"
MIGRACOES=""
MIGRAR="${DIR_SCRIPT}/../dev/migrar.sh"
PROJETO=""
COMPOSE_EXTRA=()

while [[ $# -gt 0 ]]; do
    case "$1" in
        --servico | --sha | --quem | --pasta | --ficheiro-env | --url-local | --tentativas | \
            --intervalo | --espera | --observar | --registo | --migracoes | --migrar | --projeto | \
            --compose-extra)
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
                --espera) ESPERA_SEGUNDOS="$2" ;;
                --observar) OBSERVAR_SEGUNDOS="$2" ;;
                --registo) REGISTO="$2" ;;
                --migracoes) MIGRACOES="$2" ;;
                --migrar) MIGRAR="$2" ;;
                --projeto) PROJETO="$2" ;;
                --compose-extra) COMPOSE_EXTRA+=("$2") ;;
            esac
            shift 2
            ;;
        --rollback | --gerar-inicial)
            [[ -z "$ACAO" ]] || erro "Só uma de --rollback e --gerar-inicial."
            case "$1" in
                --rollback) ACAO=rollback_manual ;;
                --gerar-inicial) ACAO=gerar_inicial ;;
            esac
            shift
            ;;
        --simular-falha)
            SIMULAR_FALHA=true
            shift
            ;;
        --imagem-local)
            IMAGEM_LOCAL=true
            shift
            ;;
        *)
            erro "Opção desconhecida: $1"
            ;;
    esac
done
ACAO="${ACAO:-troca}"

[[ -n "$PASTA" && "$PASTA" == /* ]] || erro "A pasta tem de ser um caminho absoluto: '${PASTA}'."
TRINCO="${PASTA}/.bluegreen.trinco"
ATIVAS="${PASTA}/nginx/cores/ativas.conf"

if [[ "$ACAO" != gerar_inicial ]]; then
    case "$SERVICO" in
        core | bilhetes | notificacoes | web) ;;
        "") erro "Falta a opção obrigatória --servico." ;;
        *) erro "Serviço inválido: '${SERVICO}' (valores aceites: core, bilhetes, notificacoes, web)." ;;
    esac
    # Nome de uma conta do GitHub (vai para o histórico e para o resumo do job)
    [[ "$QUEM" =~ ^[A-Za-z0-9][A-Za-z0-9-]*$ ]] || erro "Conta inválida em --quem: '${QUEM}'."
    FICHEIRO_ENV="${FICHEIRO_ENV:-${PASTA}/.env}"
    [[ "$FICHEIRO_ENV" == /* ]] || erro "O ficheiro de ambiente tem de ser um caminho absoluto: '${FICHEIRO_ENV}'."
    [[ "$URL_LOCAL" =~ ^https?://[^/[:space:]]+$ ]] ||
        erro "URL local inválido: '${URL_LOCAL}' (p. ex. http://127.0.0.1:8080, sem barra final)."
    for valor in "$TENTATIVAS" "$INTERVALO_SEGUNDOS" "$ESPERA_SEGUNDOS" "$OBSERVAR_SEGUNDOS"; do
        e_inteiro "$valor" || erro "Valor numérico inválido: '${valor}'."
    done
    [[ "$REGISTO" =~ ^[a-z0-9][a-z0-9./:_-]*$ ]] || erro "Registo inválido: '${REGISTO}'."
    [[ -z "$PROJETO" || "$PROJETO" =~ ^[a-z0-9][a-z0-9_-]*$ ]] || erro "Projeto inválido: '${PROJETO}'."
    for extra in "${COMPOSE_EXTRA[@]}"; do
        [[ "$extra" == /* && -f "$extra" ]] || erro "Ficheiro compose extra inválido: '${extra}'."
    done
    if [[ "$ACAO" == troca ]]; then
        [[ "$SHA_NOVO" =~ ^[0-9a-f]{40}$ ]] ||
            erro "SHA inválido: '${SHA_NOVO}' (40 caracteres hexadecimais, em minúsculas)."
        case "$SERVICO" in
            core | bilhetes | notificacoes)
                [[ -n "$MIGRACOES" && -d "$MIGRACOES" ]] ||
                    erro "No ${SERVICO}, --migracoes tem de indicar a pasta dos scripts do esquema desta versão."
                [[ -f "$MIGRAR" ]] || erro "Não encontro o migrar.sh: '${MIGRAR}'."
                ;;
            *) [[ -z "$MIGRACOES" ]] || erro "O ${SERVICO} não tem migrações (--migracoes só no core, no bilhetes e nas notificações)." ;;
        esac
    else
        [[ -z "$SHA_NOVO" ]] || erro "--sha não se usa com --rollback (volta-se à imagem da outra cor)."
        [[ "$SIMULAR_FALHA" == false ]] || erro "--simular-falha só se usa numa troca."
        [[ -z "$MIGRACOES" ]] || erro "--migracoes só se usa numa troca (o rollback não desfaz migrações)."
    fi
    for comando in docker jq curl awk; do
        command -v "$comando" >/dev/null || erro "Falta o comando '${comando}' (ver README.md, pré-requisitos)."
    done
fi

# --- ativas.conf: gerado só aqui; lê-se comparando-o com o que se geraria ---
porta_de() {
    if [[ "$1" == web ]]; then echo 8080; else echo 8000; fi
}

# Escreve no stdout o ativas.conf para as cores do array COR
gerar_ativas() {
    local s
    printf '# Gerado pelo bluegreen.sh (RNF-16): nunca editar à mão. Ver BLUEGREEN.md.\n'
    for s in "${SERVICOS[@]}"; do
        printf '\nupstream %s {\n    zone upstream_%s 64k;\n    server %s-%s:%s resolve;\n}\n' \
            "$s" "$s" "$s" "${COR[$s]}" "$(porta_de "$s")"
    done
}

declare -A COR=()

# Preenche COR a partir do ativas.conf. Recusa um ficheiro que não seja exatamente o gerado.
ler_ativas() {
    local linha s
    [[ -f "$ATIVAS" ]] || erro "Não existe ${ATIVAS}. Correr primeiro: bluegreen.sh --gerar-inicial (ver BLUEGREEN.md)."
    COR=()
    while IFS= read -r linha; do
        if [[ "$linha" =~ ^\ {4}server\ (core|bilhetes|notificacoes|web)-(blue|green):(8000|8080)\ resolve\;$ ]]; then
            [[ -z "${COR[${BASH_REMATCH[1]}]:-}" ]] || erro "O ${ATIVAS} tem o ${BASH_REMATCH[1]} repetido."
            COR[${BASH_REMATCH[1]}]="${BASH_REMATCH[2]}"
        fi
    done <"$ATIVAS"
    for s in "${SERVICOS[@]}"; do
        [[ -n "${COR[$s]:-}" ]] || erro "O ${ATIVAS} não tem a cor do ${s}."
    done
    gerar_ativas | cmp -s - "$ATIVAS" ||
        erro "O ${ATIVAS} não está no formato gerado pelo bluegreen.sh (foi editado à mão?)."
}

# Escreve o ativas.conf ao lado e troca-o com mv (atómico na mesma pasta). Guarda a cópia do
# anterior em ativas.conf.anterior, para repor se o nginx -t falhar.
escrever_ativas() {
    local novo="${ATIVAS}.novo"
    rm -f "$novo"
    if ! gerar_ativas >"$novo" || ! chmod 644 "$novo"; then
        rm -f "$novo"
        return 1
    fi
    if [[ -f "$ATIVAS" ]]; then
        cp -p "$ATIVAS" "${ATIVAS}.anterior" || { rm -f "$novo"; return 1; }
    fi
    mv -f "$novo" "$ATIVAS"
}

# --- Arranque: ativas.conf inicial (tudo a blue) ---
if [[ "$ACAO" == gerar_inicial ]]; then
    if [[ -f "$ATIVAS" ]]; then
        echo "O ${ATIVAS} já existe: fica como está."
        exit 0
    fi
    mkdir -p "$(dirname "$ATIVAS")"
    for s in "${SERVICOS[@]}"; do COR[$s]=blue; done
    escrever_ativas || erro "Não foi possível escrever ${ATIVAS}."
    echo "Escrito ${ATIVAS}: todos os serviços na cor blue."
    exit 0
fi

# --- Estado da operação (para o histórico e o trap) ---
INICIO="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
HISTORICO="${PASTA}/historico-promocoes.jsonl"
COR_ANTERIOR=""
COR_NOVA=""
SHA_ANTERIOR=""
VAR_NOVA=""
VALOR_ANTES=""
# true a partir do momento em que o .env, um contentor ou o nginx foram alterados
ALTERADO=false
RESULTADO=""
TRINCO_MEU=false

# --- Histórico e resumo do job (as chaves de antes do blue-green, com acao e as cores) ---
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
        --arg acao "$ACAO" \
        --arg cor_anterior "$COR_ANTERIOR" \
        --arg cor_nova "$COR_NOVA" \
        '{data: $data, quem: $quem, servico: $servico, sha_anterior: $sha_anterior,
          sha_novo: $sha_novo, resultado: $resultado, duracao_s: $duracao_s,
          acao: $acao, cor_anterior: $cor_anterior, cor_nova: $cor_nova}')
    printf '%s\n' "$linha" >>"$HISTORICO"
    echo "Registado em ${HISTORICO}: ${linha}"
    if [[ -n "${GITHUB_STEP_SUMMARY:-}" ]]; then
        {
            printf '### Blue-green: %s, %s (%s)\n\n' "$SERVICO" "$ACAO" "$RESULTADO"
            printf '| Data (UTC) | Quem | Serviço | Cores | SHA anterior | SHA novo | Resultado | Duração |\n'
            printf '| --- | --- | --- | --- | --- | --- | --- | --- |\n'
            printf '| %s | %s | %s | %s → %s | `%s` | `%s` | **%s** | %s s |\n\n' \
                "$INICIO" "$QUEM" "$SERVICO" "$COR_ANTERIOR" "$COR_NOVA" "$SHA_ANTERIOR" "$SHA_NOVO" \
                "$RESULTADO" "$SECONDS"
            printf 'Linha acrescentada a `historico-promocoes.jsonl`:\n\n```json\n%s\n```\n' "$linha"
        } >>"$GITHUB_STEP_SUMMARY"
    fi
}

# Garante que nenhuma operação que mexeu em algo fica sem registo, mesmo se o script parar a
# meio; e larga o trinco, se for deste processo.
# Chamada pelo trap EXIT (SC2329); acentos graves em Markdown (SC2016)
# shellcheck disable=SC2329,SC2016
ao_sair() {
    local codigo=$?
    if [[ -z "$RESULTADO" ]]; then
        if [[ "$ALTERADO" == true ]]; then
            echo "::error::O blue-green parou a meio. Confirmar ${ATIVAS}, as linhas ${SERVICO^^}_*_IMAGE e os contentores ${SERVICO}-blue/green em ${PASTA}." >&2
            registar erro
        elif [[ "$codigo" -ne 0 && -n "${GITHUB_STEP_SUMMARY:-}" ]]; then
            printf '### Blue-green: %s (%s) não foi feito\n\nA produção não foi alterada (ver o erro no log do job).\n' \
                "$SERVICO" "$ACAO" >>"$GITHUB_STEP_SUMMARY"
        fi
    fi
    if [[ "$TRINCO_MEU" == true ]]; then
        rmdir "$TRINCO" 2>/dev/null || true
    fi
}
trap ao_sair EXIT
# Um job cancelado envia SIGTERM: sair pelo exit para o trap acima correr
trap 'exit 143' TERM INT

# --- Ficheiro de ambiente: só se leem e escrevem as linhas pedidas; nunca se mostram ---
ler_chave() {
    awk -v chave="$1" 'index($0, chave "=") == 1 { print substr($0, length(chave) + 2) }' "$FICHEIRO_ENV"
}

# Escreve a cópia nova ao lado (umask 077 e chmod 600) e troca-a com mv, que é atómico na
# mesma pasta: o compose nunca vê um ficheiro a meio. A linha tem de existir uma só vez.
# (Vem do promover.sh de antes do blue-green, generalizado a qualquer chave.)
escrever_chave() {
    local chave="$1" valor="$2" novo="${FICHEIRO_ENV}.novo"
    rm -f "$novo"
    if ! (
        umask 077
        awk -v chave="$chave" -v valor="$valor" '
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

imagem_de() {
    printf '%s-%s:%s' "$REGISTO" "$SERVICO" "$1"
}

# SHA da imagem na linha de uma cor (vazio se a linha não tiver uma imagem válida)
sha_da_cor() {
    local valor padrao
    valor=$(ler_chave "${SERVICO^^}_${1^^}_IMAGE")
    padrao="^${REGISTO//./\\.}-${SERVICO}:([0-9a-f]{40})$"
    if [[ "$valor" =~ $padrao ]]; then
        printf '%s' "${BASH_REMATCH[1]}"
    fi
}

outra_cor() {
    if [[ "$1" == blue ]]; then echo green; else echo blue; fi
}

# --- Docker ---
COMPOSE=(--env-file "$FICHEIRO_ENV" -f "${PASTA}/docker-compose.yml" -f "${PASTA}/docker-compose.cores.yml")
for extra in "${COMPOSE_EXTRA[@]}"; do
    COMPOSE+=(-f "$extra")
done
if [[ -n "$PROJETO" ]]; then
    COMPOSE=(-p "$PROJETO" "${COMPOSE[@]}")
fi

compose() {
    docker compose "${COMPOSE[@]}" "$@"
}

subir_cor() {
    echo "A subir ${SERVICO}-$1 (à espera do healthcheck)"
    compose up -d --no-build --no-deps --wait --wait-timeout "$ESPERA_SEGUNDOS" "${SERVICO}-$1"
}

parar_cor() {
    echo "A parar ${SERVICO}-$1 (o contentor fica, para o rollback manual)"
    compose stop "${SERVICO}-$1" >/dev/null
}

mostrar_estado() {
    compose ps -a --format "table {{.Service}}\t{{.Image}}\t{{.State}}\t{{.Status}}" \
        "${SERVICO}-blue" "${SERVICO}-green" || true
}

# Repete até o pedido passar no filtro jq (sem filtro, basta a resposta ser 2xx).
# $1 descrição, $2 filtro, $3... comando que escreve a resposta no stdout
repetir() {
    local descricao="$1" filtro="$2" i resposta
    shift 2
    for ((i = 1; i <= TENTATIVAS; i++)); do
        if resposta=$("$@" 2>/dev/null) &&
            { [[ -z "$filtro" ]] || jq -e "$filtro" >/dev/null 2>&1 <<<"$resposta"; }; then
            echo "OK: ${descricao}"
            return 0
        fi
        sleep "$INTERVALO_SEGUNDOS"
    done
    echo "::error::Falhou a verificação: ${descricao}." >&2
    return 1
}

filtro_health() {
    if [[ "$SERVICO" == web ]]; then echo ""; else echo '.status == "ok"'; fi
}

filtro_versao() {
    printf '.servico == "%s" and .commit == "%s"' "$SERVICO" "$1"
}

# Pela rede interna, a partir do contentor do nginx: o pedido não passa pelos upstreams, por isso
# a cor pode ser verificada antes de receber tráfego. Chamada pelo repetir (SC2329).
# shellcheck disable=SC2329
interno() {
    compose exec -T nginx wget -q -O - -T 5 "http://${SERVICO}-$1:$(porta_de "$SERVICO")$2"
}

verificar_interno() {
    local cor="$1" sha="$2"
    repetir "${SERVICO}-${cor} saudável (rede interna)" "$(filtro_health)" interno "$cor" /health &&
        repetir "${SERVICO}-${cor} na versão ${sha} (rede interna)" "$(filtro_versao "$sha")" interno "$cor" /version
}

# Pelo nginx da frente, como um browser o veria (também chamada pelo repetir)
frente() {
    curl -fsS --max-time 5 "${URL_LOCAL}$1"
}

caminho_health() {
    if [[ "$SERVICO" == web ]]; then echo "/"; else echo "/api/${SERVICO}/health"; fi
}

caminho_versao() {
    if [[ "$SERVICO" == web ]]; then echo "/version"; else echo "/api/${SERVICO}/version"; fi
}

# Para a web, o /health pelo nginx é o do próprio nginx: verifica-se a página /.
# $2 é o sufixo da simulação de falha.
verificar_frente() {
    local sha="$1" sufixo="${2:-}" filtro=""
    [[ "$SERVICO" == web ]] || filtro="$(filtro_health)"
    repetir "${SERVICO} na versão ${sha} (nginx da frente)" "$(filtro_versao "$sha")" frente "$(caminho_versao)" &&
        repetir "${SERVICO} responde (nginx da frente)" "$filtro" frente "$(caminho_health)${sufixo}"
}

# Janela de observação depois da troca: health e versão de 2 em 2 s, sem novas tentativas
# (qualquer falha conta).
observar() {
    local sha="$1" fim resposta filtro=""
    [[ "$SERVICO" == web ]] || filtro="$(filtro_health)"
    fim=$((SECONDS + OBSERVAR_SEGUNDOS))
    echo "A observar ${SERVICO} pelo nginx da frente durante ${OBSERVAR_SEGUNDOS} s"
    while ((SECONDS < fim)); do
        if ! resposta=$(frente "$(caminho_versao)" 2>/dev/null) ||
            ! jq -e "$(filtro_versao "$sha")" >/dev/null 2>&1 <<<"$resposta"; then
            echo "::error::Na observação, a versão pelo nginx deixou de ser ${sha}." >&2
            return 1
        fi
        if ! resposta=$(frente "$(caminho_health)" 2>/dev/null) ||
            { [[ -n "$filtro" ]] && ! jq -e "$filtro" >/dev/null 2>&1 <<<"$resposta"; }; then
            echo "::error::Na observação, o health pelo nginx falhou." >&2
            return 1
        fi
        sleep 2
    done
    echo "OK: observação de ${OBSERVAR_SEGUNDOS} s sem falhas"
}

# Aponta o nginx para a cor $1 deste serviço: ativas.conf, nginx -t e reload. Se o nginx -t
# falhar, repõe o ficheiro anterior e não há reload.
apontar_nginx() {
    COR[$SERVICO]="$1"
    escrever_ativas || { echo "::error::Não foi possível escrever ${ATIVAS}." >&2; return 1; }
    if ! compose exec -T nginx nginx -t >/dev/null 2>&1; then
        echo "::error::O nginx -t recusou o ativas.conf novo: a repor o anterior, sem reload." >&2
        mv -f "${ATIVAS}.anterior" "$ATIVAS"
        return 1
    fi
    compose exec -T nginx nginx -s reload >/dev/null || {
        echo "::error::Falhou o nginx -s reload." >&2
        return 1
    }
    echo "nginx: ${SERVICO} -> ${SERVICO}-$1"
}

# Repõe a linha da cor nova no valor de antes (a cor inativa fica com a versão anterior)
repor_linha() {
    [[ -z "$VAR_NOVA" ]] || escrever_chave "$VAR_NOVA" "$VALOR_ANTES" ||
        echo "::error::Não foi possível repor a linha ${VAR_NOVA} do ficheiro de ambiente." >&2
}

# --- 1. Antes de mexer em nada ---
[[ -f "${PASTA}/docker-compose.yml" && -f "${PASTA}/docker-compose.cores.yml" && -f "$FICHEIRO_ENV" ]] ||
    erro "Não há ambiente de produção com blue-green em ${PASTA} (ver BLUEGREEN.md, ativação)."
cd "$PASTA"

# Trinco: uma operação de cada vez nesta pasta (o mkdir é atómico; o Git Bash não tem flock)
mkdir "$TRINCO" 2>/dev/null ||
    erro "Outra operação blue-green está a correr (${TRINCO}). Se nenhuma estiver, ver BLUEGREEN.md, \"Trinco\"."
TRINCO_MEU=true

ler_ativas
COR_ANTERIOR="${COR[$SERVICO]}"
COR_NOVA="$(outra_cor "$COR_ANTERIOR")"
SHA_ANTERIOR="$(sha_da_cor "$COR_ANTERIOR")"
[[ -n "$SHA_ANTERIOR" ]] ||
    erro "A linha ${SERVICO^^}_${COR_ANTERIOR^^}_IMAGE (cor ativa) não tem uma imagem válida."
echo "Ativo: ${SERVICO}-${COR_ANTERIOR} na versão ${SHA_ANTERIOR}"

if [[ "$ACAO" == troca ]]; then
    if [[ "$SHA_NOVO" == "$SHA_ANTERIOR" ]]; then
        echo "Esta versão já está ativa: nada muda, a verificação pelo nginx confirma-a."
        verificar_frente "$SHA_NOVO" || erro "A versão ativa não passou na verificação pelo nginx."
        exit 0
    fi
    IMAGEM_NOVA="$(imagem_de "$SHA_NOVO")"
    if [[ "$IMAGEM_LOCAL" == true ]]; then
        docker image inspect "$IMAGEM_NOVA" >/dev/null 2>&1 || erro "A imagem local ${IMAGEM_NOVA} não existe."
    else
        # A imagem tem de existir no GHCR (nunca é construída na VM)
        docker manifest inspect "$IMAGEM_NOVA" >/dev/null 2>&1 ||
            erro "A imagem ${IMAGEM_NOVA} não existe no registo (ou falta o login)."
        echo "A descarregar ${IMAGEM_NOVA}"
        docker pull --quiet "$IMAGEM_NOVA" >/dev/null || erro "Falhou o docker pull de ${IMAGEM_NOVA}."
    fi
    echo "Imagem confirmada: ${IMAGEM_NOVA}"

    # As duas cores partilham a base: as migrações aplicam-se antes e têm de servir também a
    # versão ativa (expand/contract, ver BLUEGREEN.md). O rollback não as desfaz.
    if [[ -n "$MIGRACOES" ]]; then
        echo "A aplicar as migrações do ${SERVICO}"
        bash "$MIGRAR" --servico "$SERVICO" --pasta "$MIGRACOES" -- "${COMPOSE[@]}" ||
            erro "As migrações falharam: nada mudou."
    fi

    VAR_NOVA="${SERVICO^^}_${COR_NOVA^^}_IMAGE"
    VALOR_ANTES="$(ler_chave "$VAR_NOVA")"
    ALTERADO=true
    escrever_chave "$VAR_NOVA" "$IMAGEM_NOVA" ||
        erro "Não foi possível atualizar a linha ${VAR_NOVA} do ficheiro de ambiente."
else
    SHA_NOVO="$(sha_da_cor "$COR_NOVA")"
    [[ -n "$SHA_NOVO" ]] ||
        erro "A linha ${SERVICO^^}_${COR_NOVA^^}_IMAGE não tem uma imagem válida: não há para onde voltar."
    ALTERADO=true
fi
echo "${ACAO}: ${SERVICO}-${COR_ANTERIOR} (${SHA_ANTERIOR}) -> ${SERVICO}-${COR_NOVA} (${SHA_NOVO})"

# --- 2. e 3. Cor nova a correr e verificada antes de receber tráfego ---
if ! subir_cor "$COR_NOVA" || ! verificar_interno "$COR_NOVA" "$SHA_NOVO"; then
    echo "::error::${SERVICO}-${COR_NOVA} não ficou pronta: o nginx não mudou, o tráfego continua em ${SERVICO}-${COR_ANTERIOR}." >&2
    parar_cor "$COR_NOVA" || true
    repor_linha
    registar falhou_antes_da_troca
    exit 1
fi

# --- 4. Troca ---
if ! apontar_nginx "$COR_NOVA"; then
    COR[$SERVICO]="$COR_ANTERIOR"
    parar_cor "$COR_NOVA" || true
    repor_linha
    registar falhou_antes_da_troca
    exit 1
fi

# --- 5. Verificação pela frente e observação ---
SUFIXO=""
if [[ "$SIMULAR_FALHA" == true ]]; then
    echo "ATENÇÃO: falha da verificação simulada (demonstração do rollback)"
    SUFIXO="$SUFIXO_FALHA"
fi
if verificar_frente "$SHA_NOVO" "$SUFIXO" && observar "$SHA_NOVO"; then
    # --- 6. Sucesso ---
    parar_cor "$COR_ANTERIOR" || echo "::warning::Não foi possível parar ${SERVICO}-${COR_ANTERIOR}." >&2
    registar sucesso
    echo "Concluído: ${SERVICO}-${COR_NOVA} ativo na versão ${SHA_NOVO}"
    exit 0
fi

# --- Rollback automático: a cor anterior ainda está a correr ---
echo "::error::A verificação depois da troca falhou. A voltar para ${SERVICO}-${COR_ANTERIOR} (${SHA_ANTERIOR})." >&2
if subir_cor "$COR_ANTERIOR" && verificar_interno "$COR_ANTERIOR" "$SHA_ANTERIOR" &&
    apontar_nginx "$COR_ANTERIOR" && verificar_frente "$SHA_ANTERIOR"; then
    parar_cor "$COR_NOVA" || true
    repor_linha
    registar rollback
    echo "::error::Rollback concluído: ${SERVICO}-${COR_ANTERIOR} de novo ativo na versão ${SHA_ANTERIOR}." >&2
else
    mostrar_estado
    registar rollback_falhou
    echo "::error::O rollback também falhou. Ver ${ATIVAS} e: docker compose logs ${SERVICO}-blue ${SERVICO}-green (em ${PASTA})." >&2
fi
exit 1
