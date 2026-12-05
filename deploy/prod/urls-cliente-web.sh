#!/usr/bin/env bash
# Põe os URLs do cliente "web" do Keycloak iguais ao URL público (issue #106).
# Chamado pelo arrancar.sh em todos os arranques, depois de o Keycloak estar saudável e antes da
# verificação pelo nginx. Atualiza no lugar só redirectUris, webOrigins e o atributo
# post.logout.redirect.uris, com o kcadm.sh dentro do contentor (as credenciais do admin vêm do
# ambiente do contentor, como a função kc do README). Nunca partialImport: com OVERWRITE tira os
# papéis aos utilizadores.
#
# Idempotente: se os URLs já são os certos (p. ex. no primeiro arranque, com o realm acabado de
# importar), não escreve nada. No fim confirma e falha se não ficarem iguais.
# O kcadm só mostra o conteúdo de "attributes" com a lista de chaves: attributes(<chave>); só com "attributes" devolve {}.
# Nunca se lê "clients" sem --fields: o cliente "validador" traz o segredo.
#
# Uso: ./urls-cliente-web.sh --url-publico https://10.17.0.204 [--pasta ~/metroisjustabus-prod]
# Só para os testes: [--projeto <nome>] [--compose-extra <ficheiro compose>]...

set -euo pipefail

erro() {
    echo "::error::$*" >&2
    exit 1
}

URL_PUBLICO=""
PASTA="${HOME}/metroisjustabus-prod"
PROJETO=""
COMPOSE_EXTRA=()

while [[ $# -gt 0 ]]; do
    case "$1" in
        --url-publico | --pasta | --projeto | --compose-extra)
            [[ $# -ge 2 ]] || erro "Falta o valor da opção $1."
            case "$1" in
                --url-publico) URL_PUBLICO="$2" ;;
                --pasta) PASTA="$2" ;;
                --projeto) PROJETO="$2" ;;
                --compose-extra) COMPOSE_EXTRA+=("$2") ;;
            esac
            shift 2
            ;;
        *) erro "Opção desconhecida: $1" ;;
    esac
done

[[ "$URL_PUBLICO" =~ ^https?://[^/[:space:]\"\'\]+$ ]] ||
    erro "URL público inválido: '${URL_PUBLICO}' (p. ex. https://10.17.0.204, sem barra final)."
[[ -n "$PASTA" && "$PASTA" == /* ]] || erro "A pasta tem de ser um caminho absoluto: '${PASTA}'."
[[ -z "$PROJETO" || "$PROJETO" =~ ^[a-z0-9][a-z0-9_-]*$ ]] || erro "Projeto inválido: '${PROJETO}'."
for extra in "${COMPOSE_EXTRA[@]}"; do
    [[ "$extra" == /* && -f "$extra" ]] || erro "Ficheiro compose extra inválido: '${extra}'."
done
for comando in docker jq; do
    command -v "$comando" >/dev/null || erro "Falta o comando '${comando}'."
done

PREFIXO=()
[[ -z "$PROJETO" ]] || PREFIXO=(-p "$PROJETO")
COMPOSE=("${PREFIXO[@]}" --env-file "${PASTA}/.env" -f "${PASTA}/docker-compose.yml"
    -f "${PASTA}/docker-compose.cores.yml")
for extra in "${COMPOSE_EXTRA[@]}"; do
    COMPOSE+=(-f "$extra")
done

# kcadm.sh no contentor do Keycloak, com as credenciais do ambiente dele (nunca passam por aqui).
# O stdin é sempre /dev/null: o exec -T leria o do pipe de quem chama.
kc() {
    docker compose "${COMPOSE[@]}" exec -T keycloak bash -c \
        'K=/opt/keycloak/bin/kcadm.sh; C="--config /tmp/kc.cfg"
         $K config credentials $C --server http://localhost:8080/auth --realm master \
           --user "$KC_BOOTSTRAP_ADMIN_USERNAME" --password "$KC_BOOTSTRAP_ADMIN_PASSWORD" >/dev/null &&
         $K "$@" $C; r=$?; rm -f /tmp/kc.cfg; exit $r' kc "$@" </dev/null
}

ID_WEB=$(kc get clients -r metroisjustabus -q clientId=web --fields id --format csv --noquotes | tr -d '\r') ||
    erro "Não foi possível obter o cliente web do Keycloak."
[[ "$ID_WEB" =~ ^[0-9a-f-]{36}$ ]] || erro "O Keycloak não devolveu um ID válido para o cliente web."

# Só os campos pedidos; devolve 0 se já são os certos
estao_certos() {
    local atual
    atual=$(kc get "clients/${ID_WEB}" -r metroisjustabus --fields "redirectUris,webOrigins,attributes(post.logout.redirect.uris)" |
        tr -d '\r') || return 2
    jq -e --arg url "$URL_PUBLICO" '
        .redirectUris == [$url + "/*"]
        and .webOrigins == [$url]
        and .attributes["post.logout.redirect.uris"] == ($url + "/*")' >/dev/null <<<"$atual"
}

if estao_certos; then
    echo "Cliente web do Keycloak: os URLs já são os de ${URL_PUBLICO}"
    exit 0
fi

echo "Cliente web do Keycloak: a atualizar redirectUris, webOrigins e post.logout.redirect.uris para ${URL_PUBLICO}"
kc update "clients/${ID_WEB}" -r metroisjustabus \
    -s "redirectUris=[\"${URL_PUBLICO}/*\"]" \
    -s "webOrigins=[\"${URL_PUBLICO}\"]" \
    -s "attributes.\"post.logout.redirect.uris\"=${URL_PUBLICO}/*" ||
    erro "Falhou a atualização do cliente web do Keycloak."

estao_certos || erro "Os URLs do cliente web do Keycloak não ficaram iguais a ${URL_PUBLICO}."
echo "Cliente web do Keycloak: atualizado e confirmado"
