#!/usr/bin/env bash
# Confirma que os ficheiros partilhados pelos serviços Python são iguais em todos os serviços que
# os têm.
#
# O build de cada serviço só vê a sua pasta, por isso o código comum é copiado:
# - nos três serviços: logs, ID de correlação e métricas (RNF-12) e validação dos tokens (RNF-09);
# - só nos serviços que publicam eventos (Core e Bilhetes): o envelope, a escrita no outbox e o
#   relay (RNF-04), com os seus testes.
# Quem alterar uma cópia altera todas; este script, corrido pela pipeline (servico.yml), falha se
# divergirem.
#
# Uso: bash scripts/verificar-copias.sh [pasta raiz do repositório]
set -euo pipefail

raiz="${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
referencia=core
copias=(bilhetes notificacoes)
# Os serviços que, além do Core, publicam eventos pelo outbox
copias_com_eventos=(bilhetes)

# Iguais byte a byte nos três
iguais=(
    app/observabilidade.py
    app/metricas.py
    app/autenticacao.py
    tests/tokens.py
    tests/test_autenticacao.py
)
# Iguais byte a byte no Core e em copias_com_eventos
iguais_com_eventos=(
    app/envelope.py
    app/relay.py
    tests/test_relay.py
    tests/integracao/apoio_rabbitmq.py
)
# Iguais salvo a linha "SERVICO = ..." (o nome do serviço que os logs devem trazer)
iguais_salvo_servico=(
    tests/test_observabilidade.py
    tests/test_metricas.py
)

diferentes=0

# Compara byte a byte a cópia do serviço com a do Core
comparar() {
    local servico=$1 ficheiro=$2
    local original="$raiz/services/$referencia/$ficheiro"
    local copia="$raiz/services/$servico/$ficheiro"
    if ! cmp -s "$original" "$copia"; then
        echo "::error file=services/$servico/$ficheiro::diferente de services/$referencia/$ficheiro (ou em falta)"
        diferentes=$((diferentes + 1))
    fi
}

for servico in "${copias_com_eventos[@]}"; do
    for ficheiro in "${iguais_com_eventos[@]}"; do
        comparar "$servico" "$ficheiro"
    done
done

for servico in "${copias[@]}"; do
    for ficheiro in "${iguais[@]}"; do
        comparar "$servico" "$ficheiro"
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
    echo "$diferentes cópia(s) diferente(s): alterar todas as cópias ao mesmo tempo (ver CLAUDE.md)."
    exit 1
fi
echo "Cópias partilhadas iguais em todos os serviços que as têm."
