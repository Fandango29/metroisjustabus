#!/usr/bin/env bash
# Prepara as migrações de um SHA para o bluegreen.sh (issues #76 e #77).
# Usado pelo workflow "Promover para produção" (.github/workflows/promover-prod.yml) antes do
# bluegreen.sh, só no core, no bilhetes e nas notificações: a promoção usa o esquema e o migrador do SHA
# promovido, e não os do checkout do workflow.
#
# 1. Obtém o commit (git fetch --depth=1 origin <sha>, só se ainda não estiver no repositório).
# 2. Confirma que o commit tem o deploy/dev/migrar.sh e a pasta de scripts do serviço (com
#    --servico: init-db, init-db-bilhetes ou init-db-notificacoes; sem ele, as duas primeiras,
#    como antes da #92). Um SHA anterior à #76 não os tem: recusa, antes de escrever
#    o que quer que seja (e este script nunca toca no Docker nem na pasta fixa da produção).
# 3. Extrai esses caminhos (git archive) para o destino, que tem de ser uma pasta vazia.
#
# Uso:
#   ./preparar-migracoes.sh <sha> <destino> [--servico core|bilhetes|notificacoes] [--repositorio <checkout>]
# Depois: <destino>/deploy/dev/migrar.sh e <destino>/deploy/dev/init-db[-bilhetes|-notificacoes].

set -euo pipefail

erro() {
    echo "::error::$*" >&2
    exit 1
}

CAMINHOS=(deploy/dev/migrar.sh deploy/dev/init-db deploy/dev/init-db-bilhetes)
REPOSITORIO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
SHA=""
DESTINO=""
SERVICO=""

while [[ $# -gt 0 ]]; do
    case "$1" in
        --repositorio)
            [[ $# -ge 2 ]] || erro "Falta o valor da opção $1."
            REPOSITORIO="$2"
            shift 2
            ;;
        --servico)
            [[ $# -ge 2 ]] || erro "Falta o valor da opção $1."
            SERVICO="$2"
            shift 2
            ;;
        -*)
            erro "Opção desconhecida: $1"
            ;;
        *)
            if [[ -z "$SHA" ]]; then
                SHA="$1"
            elif [[ -z "$DESTINO" ]]; then
                DESTINO="$1"
            else
                erro "Argumento a mais: '$1'."
            fi
            shift
            ;;
    esac
done

case "$SERVICO" in
    "") ;; # sem --servico: o core e o bilhetes (CAMINHOS)
    core) CAMINHOS=(deploy/dev/migrar.sh deploy/dev/init-db) ;;
    bilhetes) CAMINHOS=(deploy/dev/migrar.sh deploy/dev/init-db-bilhetes) ;;
    notificacoes) CAMINHOS=(deploy/dev/migrar.sh deploy/dev/init-db-notificacoes) ;;
    *) erro "Serviço inválido: '${SERVICO}' (valores aceites: core, bilhetes, notificacoes)." ;;
esac
[[ "$SHA" =~ ^[0-9a-f]{40}$ ]] || erro "SHA inválido: '${SHA}' (40 caracteres hexadecimais, em minúsculas)."
[[ -n "$DESTINO" && "$DESTINO" == /* && -d "$DESTINO" ]] ||
    erro "O destino tem de ser uma pasta que já existe, com caminho absoluto: '${DESTINO}'."
[[ -z "$(ls -A "$DESTINO")" ]] || erro "O destino tem de estar vazio: '${DESTINO}'."
git -C "$REPOSITORIO" rev-parse --git-dir >/dev/null 2>&1 ||
    erro "Não é um repositório Git: '${REPOSITORIO}'."

# --- 1. O commit ---
if ! git -C "$REPOSITORIO" cat-file -e "${SHA}^{commit}" 2>/dev/null; then
    echo "A obter o commit ${SHA}"
    git -C "$REPOSITORIO" fetch --quiet --depth=1 origin "$SHA" ||
        erro "Não foi possível obter o commit ${SHA} do origin."
fi

# --- 2. O commit tem o migrador e os scripts? ---
em_falta=()
for caminho in "${CAMINHOS[@]}"; do
    git -C "$REPOSITORIO" cat-file -e "${SHA}:${caminho}" 2>/dev/null || em_falta+=("$caminho")
done
if [[ ${#em_falta[@]} -gt 0 ]]; then
    erro "O commit ${SHA} não tem ${em_falta[*]}: é anterior às migrações automáticas (#76) e não pode ser promovido com o blue-green. Promover um SHA mais recente (ver deploy/prod/BLUEGREEN.md)."
fi

# --- 3. Extrair ---
git -C "$REPOSITORIO" archive --format=tar "$SHA" "${CAMINHOS[@]}" | tar -x -C "$DESTINO" ||
    erro "Falhou a extração das migrações de ${SHA}."
echo "Migrações de ${SHA} em ${DESTINO}/deploy/dev"
