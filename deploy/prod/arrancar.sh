#!/usr/bin/env bash
# Arranque do ambiente de produção completo na VM metro-prod (issue #36).
# Usado pelo workflow "Arranque da produção" (.github/workflows/arranque-prod.yml) no runner
# [self-hosted, prod]. Pode correr outra vez: só recria o que mudou.
#
# 1. Valida os argumentos e os segredos PROD_* (vindos do ambiente, nunca de ficheiros).
# 2. Confirma que as quatro imagens existem no GHCR, antes de mexer em nada.
# 3. Copia a configuração para uma pasta fixa fora do checkout do runner.
# 4. Escreve o .env dessa pasta com permissões 600.
# 5. docker compose pull + up, à espera dos healthchecks.
# 6. Verifica tudo pelo nginx (porta 80), como um browser o veria.
#
# Uso:
#   ./arrancar.sh --core <sha> --bilhetes <sha> --notificacoes <sha> --web <sha>
#                 [--url-publico http://10.17.0.186] [--pasta ~/metroisjustabus-prod]
#                 [--tentativas <n>] [--intervalo <segundos>]

set -euo pipefail

erro() {
    echo "::error::$*" >&2
    exit 1
}

e_inteiro() {
    [[ "$1" =~ ^[0-9]+$ ]]
}

REGISTO="ghcr.io/fandango29/metroisjustabus"
SERVICOS=(core bilhetes notificacoes web)

# --- Argumentos (validados antes de qualquer outra coisa) ---
declare -A SHA=()
URL_PUBLICO="http://10.17.0.186"
PASTA="${HOME}/metroisjustabus-prod"
TENTATIVAS=20
INTERVALO_SEGUNDOS=3

while [[ $# -gt 0 ]]; do
    case "$1" in
        --core | --bilhetes | --notificacoes | --web | --url-publico | --pasta | --tentativas | --intervalo)
            [[ $# -ge 2 ]] || erro "Falta o valor da opção $1."
            case "$1" in
                --url-publico) URL_PUBLICO="$2" ;;
                --pasta) PASTA="$2" ;;
                --tentativas) TENTATIVAS="$2" ;;
                --intervalo) INTERVALO_SEGUNDOS="$2" ;;
                *) SHA["${1#--}"]="$2" ;;
            esac
            shift 2
            ;;
        *)
            erro "Opção desconhecida: $1"
            ;;
    esac
done

for servico in "${SERVICOS[@]}"; do
    [[ -n "${SHA[$servico]:-}" ]] || erro "Falta a opção obrigatória --${servico}."
    [[ "${SHA[$servico]}" =~ ^[0-9a-f]{40}$ ]] ||
        erro "SHA inválido para ${servico}: '${SHA[$servico]}' (40 caracteres hexadecimais, em minúsculas)."
done
[[ "$URL_PUBLICO" =~ ^https?://[^/[:space:]]+$ ]] ||
    erro "URL público inválido: '${URL_PUBLICO}' (p. ex. http://10.17.0.186, sem barra final)."
[[ -n "$PASTA" && "$PASTA" == /* ]] || erro "A pasta tem de ser um caminho absoluto: '${PASTA}'."
e_inteiro "$TENTATIVAS" || erro "Número de tentativas inválido: '${TENTATIVAS}'."
e_inteiro "$INTERVALO_SEGUNDOS" || erro "Intervalo inválido: '${INTERVALO_SEGUNDOS}'."

for comando in docker jq curl; do
    command -v "$comando" >/dev/null || erro "Falta o comando '${comando}' na VM (ver README.md, pré-requisitos)."
done

# --- Segredos: vêm do ambiente (o workflow passa-os a partir dos segredos PROD_*) ---
SEGREDOS=(
    PROD_CORE_DB_PASSWORD
    PROD_BILHETES_DB_PASSWORD
    PROD_NOTIFICACOES_DB_PASSWORD
    PROD_KEYCLOAK_DB_PASSWORD
    PROD_RABBITMQ_PASSWORD
    PROD_KEYCLOAK_ADMIN_PASSWORD
)
for segredo in "${SEGREDOS[@]}"; do
    # Só se mostra o nome do segredo, nunca o valor
    [[ -n "${!segredo:-}" ]] || erro "O segredo ${segredo} não está definido."
    # Símbolos como @, / ou : quebram o DATABASE_URL (o README gera-os em hexadecimal)
    [[ "${!segredo}" =~ ^[A-Za-z0-9]+$ ]] || erro "O segredo ${segredo} só pode ter letras e números."
done

ORIGEM="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ORIGEM_DEV="${ORIGEM}/../dev"

# --- 2. As imagens têm de existir no GHCR (nunca são construídas na VM) ---
declare -A IMAGEM=()
for servico in "${SERVICOS[@]}"; do
    IMAGEM[$servico]="${REGISTO}-${servico}:${SHA[$servico]}"
    if ! docker manifest inspect "${IMAGEM[$servico]}" >/dev/null 2>&1; then
        erro "A imagem ${IMAGEM[$servico]} não existe no GHCR (ou falta o login no GHCR)."
    fi
    echo "Imagem encontrada: ${IMAGEM[$servico]}"
done

# --- 3. Configuração numa pasta fixa, fora do checkout do runner ---
# O actions/checkout limpa o checkout (git clean) e apagaria o .env; e os contentores não
# ficam com montagens presas a um checkout que muda a cada execução.
# Os ficheiros são reescritos no lugar (cp), sem apagar as pastas: as montagens das pastas
# no nginx continuam válidas e o "nginx -s reload" vê a configuração nova.
echo "A copiar a configuração para ${PASTA}"
mkdir -p "${PASTA}/nginx/conf.d" "${PASTA}/keycloak" \
    "${PASTA}/init-db" "${PASTA}/init-db-bilhetes" "${PASTA}/init-db-notificacoes"
cp -f "${ORIGEM}/docker-compose.yml" "${PASTA}/"
cp -f "${ORIGEM}/nginx/"*.conf "${PASTA}/nginx/"
cp -f "${ORIGEM}/nginx/conf.d/"* "${PASTA}/nginx/conf.d/"
# Esquema das bases: uma só fonte, a de dev (o Postgres só o aplica com o volume vazio)
cp -f "${ORIGEM_DEV}/init-db/"*.sql "${PASTA}/init-db/"
cp -f "${ORIGEM_DEV}/init-db-bilhetes/"*.sql "${PASTA}/init-db-bilhetes/"
cp -f "${ORIGEM_DEV}/init-db-notificacoes/"*.sql "${PASTA}/init-db-notificacoes/"

# Realm: o de dev, com os redirect URIs do cliente "web" trocados pelos de produção
jq --arg url "$URL_PUBLICO" '
    .clients |= map(
        if .clientId == "web" then
            .redirectUris = [$url + "/*"]
            | .webOrigins = [$url]
            | .attributes["post.logout.redirect.uris"] = ($url + "/*")
        else . end
    )' "${ORIGEM_DEV}/keycloak/realm-metroisjustabus.json" >"${PASTA}/keycloak/realm-metroisjustabus.json.novo"
mv -f "${PASTA}/keycloak/realm-metroisjustabus.json.novo" "${PASTA}/keycloak/realm-metroisjustabus.json"

cd "$PASTA"

# --- 4. .env a partir dos segredos (nasce com permissões 600 por causa do umask) ---
(
    umask 077
    printf '%s\n' \
        "# Escrito pelo arrancar.sh a partir dos segredos PROD_* do repositório. Não editar à mão." \
        "CORE_IMAGE=${IMAGEM[core]}" \
        "BILHETES_IMAGE=${IMAGEM[bilhetes]}" \
        "NOTIFICACOES_IMAGE=${IMAGEM[notificacoes]}" \
        "WEB_IMAGE=${IMAGEM[web]}" \
        "URL_PUBLICO=${URL_PUBLICO}" \
        "CORE_DB_USER=core" \
        "CORE_DB_PASSWORD=${PROD_CORE_DB_PASSWORD}" \
        "CORE_DB_NAME=core" \
        "BILHETES_DB_USER=bilhetes" \
        "BILHETES_DB_PASSWORD=${PROD_BILHETES_DB_PASSWORD}" \
        "BILHETES_DB_NAME=bilhetes" \
        "NOTIFICACOES_DB_USER=notificacoes" \
        "NOTIFICACOES_DB_PASSWORD=${PROD_NOTIFICACOES_DB_PASSWORD}" \
        "NOTIFICACOES_DB_NAME=notificacoes" \
        "KEYCLOAK_DB_USER=keycloak" \
        "KEYCLOAK_DB_PASSWORD=${PROD_KEYCLOAK_DB_PASSWORD}" \
        "KEYCLOAK_DB_NAME=keycloak" \
        "RABBITMQ_DEFAULT_USER=metro" \
        "RABBITMQ_DEFAULT_PASS=${PROD_RABBITMQ_PASSWORD}" \
        "KEYCLOAK_ADMIN_USER=admin" \
        "KEYCLOAK_ADMIN_PASSWORD=${PROD_KEYCLOAK_ADMIN_PASSWORD}" >.env.novo
    mv -f .env.novo .env
)
# Só o utilizador do runner pode ler o .env, porque contém as passwords
chmod 600 .env

# --- 5. Arranque de tudo, com as imagens do GHCR ---
mostrar_estado() {
    docker compose ps -a --format "table {{.Service}}\t{{.State}}\t{{.Status}}" || true
}

echo "A descarregar as imagens"
docker compose pull --quiet || erro "Falhou o docker compose pull."

echo "A arrancar o ambiente (à espera dos healthchecks)"
if ! docker compose up -d --no-build --remove-orphans --wait --wait-timeout 300; then
    mostrar_estado
    erro "Há contentores que não ficaram saudáveis. Ver: docker compose logs <serviço> (em ${PASTA})."
fi

# O nginx não é recriado quando só muda a configuração montada: valida-se e recarrega-se
docker compose exec -T nginx nginx -t -q || erro "A configuração do nginx tem erros."
docker compose exec -T nginx nginx -s reload

# --- 6. Verificação pelo nginx, como um browser o veria ---
URL_LOCAL="http://localhost"

# Repete um pedido até ele passar na verificação dada (o nginx resolve os nomes em execução e
# pode precisar de alguns segundos para ver um contentor acabado de criar)
verificar() {
    local descricao="$1" caminho="$2" filtro="$3" i resposta
    for ((i = 1; i <= TENTATIVAS; i++)); do
        if resposta=$(curl -fsS --max-time 5 "${URL_LOCAL}${caminho}" 2>/dev/null) &&
            jq -e "$filtro" >/dev/null 2>&1 <<<"$resposta"; then
            echo "OK: ${descricao}"
            return 0
        fi
        sleep "$INTERVALO_SEGUNDOS"
    done
    mostrar_estado
    erro "Falhou a verificação: ${descricao} (${caminho})."
}

verificar "nginx responde" "/health" '.status == "ok"'
for servico in core bilhetes notificacoes; do
    verificar "${servico} saudável" "/api/${servico}/health" '.status == "ok"'
    verificar "${servico} na versão ${SHA[$servico]}" "/api/${servico}/version" \
        ".servico == \"${servico}\" and .commit == \"${SHA[$servico]}\""
done
verificar "web na versão ${SHA[web]}" "/version" ".servico == \"web\" and .commit == \"${SHA[web]}\""

# O Keycloak tem de anunciar o URL público, sem a porta interna 8080
ISSUER="${URL_PUBLICO}/auth/realms/metroisjustabus"
verificar "Keycloak com o realm e issuer ${ISSUER}" \
    "/auth/realms/metroisjustabus/.well-known/openid-configuration" \
    ".issuer == \"${ISSUER}\" and ([.. | strings | select(test(\":8080\"))] | length == 0)"

# O ID de correlação passa pelo nginx e volta na resposta (RNF-12)
ID_TESTE="arranque-$(date +%s)"
CABECALHOS=$(curl -fsS --max-time 5 -o /dev/null -D - -H "X-Correlation-ID: ${ID_TESTE}" "${URL_LOCAL}/api/core/health")
grep -qi "^x-correlation-id: ${ID_TESTE}" <<<"${CABECALHOS//$'\r'/}" ||
    erro "O nginx não devolveu o X-Correlation-ID enviado."
echo "OK: X-Correlation-ID passa pelo nginx"

mostrar_estado
echo "Produção a correr em ${URL_PUBLICO}"
