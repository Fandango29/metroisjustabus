#!/usr/bin/env bash
# Prova da monitorização da produção (observabilidade.sh, RNF-12, issue #139) fora de produção.
#
# Uso, na metro-dev (precisa de docker, git e openssl):
#   bash deploy/prod/testes-observabilidade/testar.sh
#   OBS_ETIQUETA=obs-metrodev bash deploy/prod/testes-observabilidade/testar.sh
#
# Tudo num projeto próprio (-p metro-obs-teste-<etiqueta>), com a sobreposição compose.teste.yml
# (sem portas, label metro.testes=<OBS_ETIQUETA>), uma rede de teste própria no lugar da rede da
# produção, uma pasta fixa e um ativas.conf falsos numa pasta temporária. A password do Grafana
# é gerada aqui e nunca impressa. Nunca usa o projeto de dev nem a produção.
#
# Imitações das cores: prom/prometheus:v3.16.0 (a imagem já fixada) com --web.listen-address=:9000,
# que serve /metrics na 9000, com os aliases core-blue, bilhetes-blue e notificacoes-blue (a
# correr) e core-green (criado e parado).
#
# Casos:
#   (a) ligar + verificar OK; core-green (parado) não aparece nos alvos;
#   (b) troca: core-green arranca, core-blue para, ativas.conf com o core a green: verificar OK
#       sem reconfigurar;
#   (c) ativas.conf a apontar para uma cor parada: verificar falha;
#   (d) Grafana: fonte de dados prometheus OK, sem acesso anónimo (401); sem password, o ligar
#       recusa;
#   (e) desligar mantém o volume; no fim nada fica com a label e os ficheiros de deploy não mudam.
#
# Limpeza no fim, também quando falha: down -v do projeto, rm -f dos contentores com a label,
# a rede de teste e a pasta temporária. No início, apaga os restos com a mesma label.

set -euo pipefail

DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
PROD=$(cd "$DIR/.." && pwd)
REPO=$(cd "$PROD/../.." && pwd)
OBS="$PROD/observabilidade.sh"
ETIQUETA=${OBS_ETIQUETA:-observabilidade-local}
[[ "$ETIQUETA" =~ ^[a-z0-9-]+$ ]] || { echo "OBS_ETIQUETA inválida: $ETIQUETA" >&2; exit 1; }
export OBS_ETIQUETA="$ETIQUETA"
LABEL="metro.testes=${ETIQUETA}"
IMAGEM=prom/prometheus:v3.16.0

for comando in docker git openssl; do
    command -v "$comando" >/dev/null || { echo "Falta o comando '${comando}'." >&2; exit 1; }
done

PROJETO="metro-obs-teste-${ETIQUETA}"
REDE="${PROJETO}-rede"
TMP=$(mktemp -d)
PASTA="$TMP/obs"
ATIVAS="$TMP/ativas.conf"
GRAFANA_ADMIN_PASSWORD=$(openssl rand -hex 16)
export GRAFANA_ADMIN_PASSWORD

compose() {
    docker compose -p "$PROJETO" --project-directory "$PASTA" -f "$PASTA/docker-compose.yml" \
        -f "$DIR/compose.teste.yml" --env-file "$PASTA/.env" "$@"
}

obs() {
    bash "$OBS" "$@" --pasta "$PASTA" --projeto "$PROJETO" --rede "$REDE" --ativas "$ATIVAS" \
        --compose-extra "$DIR/compose.teste.yml"
}

limpar_restos() {
    local ids
    ids=$(docker ps -aq --filter "label=${LABEL}")
    # -v: também os volumes anónimos das imitações (o /prometheus da imagem), que não têm a label
    [[ -z "$ids" ]] || docker rm -fv $ids >/dev/null 2>&1 || true
    ids=$(docker volume ls -q --filter "label=${LABEL}")
    [[ -z "$ids" ]] || docker volume rm -f $ids >/dev/null 2>&1 || true
    ids=$(docker network ls -q --filter "label=${LABEL}")
    [[ -z "$ids" ]] || docker network rm $ids >/dev/null 2>&1 || true
}

limpar() {
    [[ ! -f "$PASTA/docker-compose.yml" ]] || compose down -v --remove-orphans >/dev/null 2>&1 || true
    limpar_restos
    rm -rf "$TMP"
}
trap limpar EXIT

OK=0
TOTAL=0
FALHAS=()
caso() {
    TOTAL=$((TOTAL + 1))
    if [[ "$2" == ok ]]; then
        OK=$((OK + 1))
        echo "OK    $1"
    else
        FALHAS+=("$1")
        echo "FALHA $1"
    fi
}

imitacao() {
    # $1 = create|run, $2 = alias da cor
    local extra=()
    [[ "$1" == run ]] && extra=(-d)
    docker "$1" "${extra[@]}" --name "${PROJETO}-$2" --label "$LABEL" \
        --network "$REDE" --network-alias "$2" "$IMAGEM" \
        --config.file=/etc/prometheus/prometheus.yml --storage.tsdb.path=/prometheus \
        --web.listen-address=:9000 >/dev/null
}

escrever_ativas() {
    # $1 = cor do core (as outras ficam a blue), no formato gerado pelo bluegreen.sh
    printf '    server %s resolve;\n' "core-$1:8000" bilhetes-blue:8000 notificacoes-blue:8000 web-blue:8080 >"$ATIVAS"
}

limpar_restos
docker network create --label "$LABEL" "$REDE" >/dev/null

imitacao run core-blue
imitacao run bilhetes-blue
imitacao run notificacoes-blue
imitacao create core-green
escrever_ativas blue

# (a) ligar + verificar; o core-green parado não aparece nos alvos
SAIDA="$TMP/verificar.txt"
if obs ligar && obs verificar >"$SAIDA"; then
    if grep -q '^Alvos descobertos: .*core-blue' "$SAIDA" && ! grep -q 'core-green' "$SAIDA"; then
        caso "(a) ligar e verificar; core-green parado fora dos alvos" ok
    else
        caso "(a) ligar e verificar; core-green parado fora dos alvos" falha
    fi
else
    caso "(a) ligar e verificar; core-green parado fora dos alvos" falha
fi

# (b) troca sem reconfigurar
ANTES=$(cat "$PASTA/prometheus/prometheus.yml")
docker start "${PROJETO}-core-green" >/dev/null
docker stop "${PROJETO}-core-blue" >/dev/null
escrever_ativas green
if obs verificar >"$SAIDA" && grep -q 'core-green' "$SAIDA" &&
    [[ "$(cat "$PASTA/prometheus/prometheus.yml")" == "$ANTES" ]]; then
    caso "(b) troca para core-green sem reconfigurar" ok
else
    caso "(b) troca para core-green sem reconfigurar" falha
fi

# (c) ativas.conf a apontar para a cor parada
escrever_ativas blue
if obs verificar >/dev/null 2>&1; then
    caso "(c) cor ativa parada faz falhar o verificar" falha
else
    caso "(c) cor ativa parada faz falhar o verificar" ok
fi
escrever_ativas green

# (d) Grafana: fonte de dados OK (credenciais lidas dentro do contentor), sem anónimo (401) e
# o ligar recusa sem password
# shellcheck disable=SC2016
FONTE=$(compose exec -T grafana sh -c 'wget -qO- --header "Authorization: Basic $(printf "admin:%s" "$GF_SECURITY_ADMIN_PASSWORD" | base64)" http://localhost:3000/api/datasources/uid/prometheus/health' 2>/dev/null || true)
if grep -Eq '"status": ?"OK"' <<<"$FONTE"; then
    caso "(d) fonte de dados prometheus OK" ok
else
    caso "(d) fonte de dados prometheus OK" falha
fi
ANONIMO=$(compose exec -T grafana wget -qO- http://localhost:3000/api/dashboards/home 2>&1 || true)
if grep -q '401' <<<"$ANONIMO"; then
    caso "(d) sem credenciais: 401" ok
else
    caso "(d) sem credenciais: 401" falha
fi
if GRAFANA_ADMIN_PASSWORD="" obs ligar >/dev/null 2>&1; then
    caso "(d) ligar sem password recusa" falha
else
    caso "(d) ligar sem password recusa" ok
fi

# (e) desligar mantém o volume; no fim nada com a label e os ficheiros de deploy sem mudanças
if obs desligar >/dev/null && [[ -z "$(docker ps -aq --filter "label=com.docker.compose.project=${PROJETO}")" ]] &&
    docker volume inspect "${PROJETO}_prometheus-dados" >/dev/null 2>&1; then
    caso "(e) desligar mantém o volume" ok
else
    caso "(e) desligar mantém o volume" falha
fi
limpar
if [[ -z "$(docker ps -aq --filter "label=${LABEL}")$(docker volume ls -q --filter "label=${LABEL}")$(docker network ls -q --filter "label=${LABEL}")" ]] &&
    git -C "$REPO" diff --quiet -- deploy/prod deploy/dev; then
    caso "(e) tudo removido e ficheiros de deploy sem mudanças" ok
else
    caso "(e) tudo removido e ficheiros de deploy sem mudanças" falha
fi

if [[ ${#FALHAS[@]} -eq 0 ]]; then
    echo "OK ${OK}/${TOTAL}"
else
    echo "Falharam ${#FALHAS[@]} de ${TOTAL}:"
    printf '  %s\n' "${FALHAS[@]}"
    exit 1
fi
