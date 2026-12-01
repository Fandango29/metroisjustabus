#!/bin/sh
# Valida a configuração do login da Web App (RF-50) antes de o envsubst (20-envsubst-on-
# templates.sh) a pôr no /config.json. Um valor inválido impede o contentor de arrancar, em vez
# de dar um JSON partido ou um nginx.conf com aspas a mais.
#
# WEB_KEYCLOAK_URL aceita três formas:
#   /auth                      caminho no próprio site (produção, atrás do nginx da frente)
#   :8080                      o host por onde o browser abriu a página, nesta porta (metro-dev)
#   http(s)://host[:porta]/... URL absoluto
set -eu

falhar() {
    echo "$(basename "$0"): $1" >&2
    exit 1
}

corresponde() {
    printf '%s' "$1" | grep -Eqx "$2"
}

URL_VALIDO='/[A-Za-z0-9._~/-]*|:[0-9]{1,5}|https?://[A-Za-z0-9.-]+(:[0-9]{1,5})?(/[A-Za-z0-9._~/-]*)?'
NOME_VALIDO='[A-Za-z0-9._-]{1,100}'

corresponde "${WEB_KEYCLOAK_URL:-}" "$URL_VALIDO" ||
    falhar "WEB_KEYCLOAK_URL inválido: usar /caminho, :porta ou http(s)://host[:porta][/caminho]."
case "$WEB_KEYCLOAK_URL" in
    //*) falhar "WEB_KEYCLOAK_URL inválido: um caminho não pode começar por //." ;;
esac
corresponde "${WEB_KEYCLOAK_REALM:-}" "$NOME_VALIDO" ||
    falhar "WEB_KEYCLOAK_REALM inválido: só letras, algarismos, '.', '_' e '-'."
corresponde "${WEB_KEYCLOAK_CLIENTE:-}" "$NOME_VALIDO" ||
    falhar "WEB_KEYCLOAK_CLIENTE inválido: só letras, algarismos, '.', '_' e '-'."
