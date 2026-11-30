#!/usr/bin/env bash
# Confirma que os ficheiros partilhados pelos serviços Python são iguais nos três.
#
# O build de cada serviço só vê a sua pasta, por isso o código comum (logs e ID de correlação,
# RNF-12; validação dos tokens, RNF-09) é copiado. Quem alterar uma cópia altera as três; este
# script, corrido pela pipeline (servico.yml), falha se divergirem.
#
# Uso: bash scripts/verificar-copias.sh [pasta raiz do repositório]
set -euo pipefail

raiz="${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
referencia=core
copias=(bilhetes notificacoes)

# Iguais byte a byte
iguais=(
    app/observabilidade.py
    app/autenticacao.py
    tests/tokens.py
    tests/test_autenticacao.py
)
# Iguais salvo a linha "SERVICO = ..." (o nome do serviço que os logs devem trazer)
iguais_salvo_servico=(
    tests/test_observabilidade.py
)

diferentes=0

for servico in "${copias[@]}"; do
    for ficheiro in "${iguais[@]}"; do
        original="$raiz/services/$referencia/$ficheiro"
        copia="$raiz/services/$servico/$ficheiro"
        if ! cmp -s "$original" "$copia"; then
            echo "::error file=services/$servico/$ficheiro::diferente de services/$referencia/$ficheiro (ou em falta)"
            diferentes=$((diferentes + 1))
        fi
    done
    for ficheiro in "${iguais_salvo_servico[@]}"; do
        original="$raiz/services/$referencia/$ficheiro"
        copia="$raiz/services/$servico/$ficheiro"
        if [ ! -f "$original" ] || [ ! -f "$copia" ] ||
            ! cmp -s <(grep -v '^SERVICO = ' "$original") <(grep -v '^SERVICO = ' "$copia"); then
            echo "::error file=services/$servico/$ficheiro::diferente de services/$referencia/$ficheiro (fora da linha SERVICO, ou em falta)"
            diferentes=$((diferentes + 1))
        fi
    done
done

if [ "$diferentes" -ne 0 ]; then
    echo "$diferentes cópia(s) diferente(s): alterar os três serviços ao mesmo tempo (ver CLAUDE.md)."
    exit 1
fi
echo "Cópias partilhadas iguais nos três serviços."
