#!/usr/bin/env bash
# Acrescenta o papel validador e o cliente validador a um realm metroisjustabus que já existe
# (issue #86), na metro-dev ou no portátil. O realm só é importado no primeiro arranque do
# Keycloak, por isso um Keycloak que já estava a correr não os tem.
#
# O que faz, dentro do contentor do Keycloak (kcadm.sh):
#   1. partialImport do realm-metroisjustabus.json com ifResourceExists=SKIP: só acrescenta o que
#      falta (o papel validador, o cliente validador e a sua conta de serviço); o que já existe
#      fica igual. Nunca OVERWRITE (tira os papéis aos utilizadores, ver deploy/prod/README.md).
#   2. Dá o papel validador à conta de serviço do cliente (service-account-validador).
#   3. Confirma que a conta de serviço tem o papel.
# É idempotente: pode correr várias vezes.
#
# O segredo do cliente validador é gerado pelo Keycloak e este script nunca o mostra: não o lê,
# manda para /dev/null todas as saídas do kcadm (algumas trazem a representação do cliente) e só
# escreve mensagens fixas. Quando for preciso (simulador, RF-36), lê-se à parte e vai para os
# segredos do GitHub ou para o .env, nunca para o repositório (ver keycloak/README.md).
#
# Variáveis obrigatórias:
#   KEYCLOAK_ADMIN_USER          administrador do Keycloak (realm master)
#   KEYCLOAK_ADMIN_PASSWORD      password desse administrador
#
# Uso (em deploy/dev, com o Keycloak a correr; a password é lida sem eco nem histórico):
#   read -rp  "Admin Keycloak: " KEYCLOAK_ADMIN_USER
#   read -rsp "Password admin: " KEYCLOAK_ADMIN_PASSWORD; echo
#   export KEYCLOAK_ADMIN_USER KEYCLOAK_ADMIN_PASSWORD
#   ./keycloak/criar-validador.sh
#   unset KEYCLOAK_ADMIN_PASSWORD
#
# As variáveis passam para o contentor com "docker compose exec -e NOME" (sem valor), por isso
# a password não aparece na linha de comandos do anfitrião.

set -euo pipefail

erro() {
    echo "$*" >&2
    exit 1
}

for variavel in KEYCLOAK_ADMIN_USER KEYCLOAK_ADMIN_PASSWORD; do
    [[ -n "${!variavel:-}" ]] || erro "Falta a variável de ambiente ${variavel}."
done
export KEYCLOAK_ADMIN_USER KEYCLOAK_ADMIN_PASSWORD

# O docker-compose.yml está na pasta acima deste script
cd "$(dirname "${BASH_SOURCE[0]}")/.."

if [[ -z "$(docker compose ps -q --status running keycloak)" ]]; then
    erro "O Keycloak não está a correr. Arranca-o primeiro com: docker compose up -d keycloak"
fi

# O script abaixo corre dentro do contentor. Lê as variáveis do ambiente, nunca de argumentos.
docker compose exec -T -e KEYCLOAK_ADMIN_USER -e KEYCLOAK_ADMIN_PASSWORD \
    keycloak bash -s <<'DENTRO_DO_CONTENTOR'
set -euo pipefail
KCADM=/opt/keycloak/bin/kcadm.sh
REALM=metroisjustabus
FICHEIRO=/opt/keycloak/data/import/realm-metroisjustabus.json
CONTA=service-account-validador
CONFIG="/tmp/kcadm-$$.config"
# A config do kcadm guarda o token de admin: apagá-la sempre no fim
trap 'rm -f "$CONFIG"' EXIT

kc() {
    "$KCADM" "$@" --config "$CONFIG"
}

falhou() {
    echo "$*" >&2
    exit 1
}

# Esperar que o Keycloak aceite o login (pode estar ainda a arrancar)
for tentativa in $(seq 1 30); do
    if "$KCADM" config credentials --config "$CONFIG" --server http://localhost:8080 \
        --realm master --user "$KEYCLOAK_ADMIN_USER" --password "$KEYCLOAK_ADMIN_PASSWORD" \
        >/dev/null 2>&1; then
        break
    fi
    if [[ "$tentativa" -eq 30 ]]; then
        falhou "Não foi possível entrar como administrador (o Keycloak não responde ou as credenciais estão erradas)."
    fi
    sleep 2
done

[[ -f "$FICHEIRO" ]] || falhou "Não encontrei o ficheiro do realm no contentor."

# 1. Só acrescenta o que falta; a saída (que pode descrever o cliente) não se mostra
kc create partialImport -r "$REALM" -s ifResourceExists=SKIP -f "$FICHEIRO" >/dev/null 2>&1 ||
    falhou "O partialImport do realm falhou."
echo "Realm atualizado (só o que faltava)."

# 2. A conta de serviço tem de existir (o Keycloak cria-a com o cliente)
conta_id=$(kc get users -r "$REALM" -q username="$CONTA" -q exact=true \
    --fields id --format csv --noquotes 2>/dev/null) ||
    falhou "Não foi possível procurar a conta de serviço do cliente validador."
[[ -n "$conta_id" ]] || falhou "A conta de serviço do cliente validador não existe."

kc add-roles -r "$REALM" --uusername "$CONTA" --rolename validador >/dev/null 2>&1 ||
    falhou "Não foi possível dar o papel validador à conta de serviço."

# 3. Confirmar (só os nomes dos papéis, e nada é mostrado)
papeis=$(kc get-roles -r "$REALM" --uusername "$CONTA" --effective \
    --fields name --format csv --noquotes 2>/dev/null) ||
    falhou "Não foi possível ler os papéis da conta de serviço."
grep -qx validador <<<"$(tr -d '\r' <<<"$papeis")" ||
    falhou "A conta de serviço do cliente validador não ficou com o papel validador."
echo "Cliente validador pronto: a conta de serviço tem o papel validador."
DENTRO_DO_CONTENTOR
