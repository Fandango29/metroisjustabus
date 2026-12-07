#!/usr/bin/env bash
# Monitorização da produção (RNF-12, issue #139): Prometheus e Grafana num projeto próprio
# (metro-observabilidade), sem tocar nos serviços em execução. Ver deploy/prod/README.md,
# "Monitorização".
#
# Uso (no runner [self-hosted, prod], pelo workflow observabilidade-prod.yml):
#   GRAFANA_ADMIN_PASSWORD=... deploy/prod/observabilidade.sh ligar
#   deploy/prod/observabilidade.sh verificar
#   deploy/prod/observabilidade.sh desligar
#
#   ligar      Copia o compose e a configuração para a pasta fixa, escreve o .env (600, só a
#              password do Grafana, nunca mostrada), arranca (up -d --wait) e, se a configuração
#              do Prometheus mudou, recarrega-a com SIGHUP. Recusa sem a password ou sem a rede
#              da produção.
#   desligar   compose down sem -v: o histórico do Prometheus fica no volume.
#   verificar  Lê o ativas.conf (só leitura) e confirma no Prometheus que a cor ativa de cada
#              serviço está a 1 (up{job="servicos"}), até 90 s. Confirma o Grafana (healthy e
#              /api/health). O RabbitMQ é só informativo.
#
# Opções só para os testes (deploy/prod/testes-observabilidade/testar.sh):
#   --pasta <dir>          pasta fixa (omissão ~/metroisjustabus-observabilidade)
#   --projeto <nome>       projeto compose (omissão metro-observabilidade)
#   --rede <nome>          rede da produção (omissão metroisjustabus-prod_metro-interna)
#   --ativas <ficheiro>    ativas.conf (omissão ~/metroisjustabus-prod/nginx/cores/ativas.conf)
#   --compose-extra <yml>  sobreposição compose (caminho absoluto)

set -euo pipefail
umask 022

DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
REPO=$(cd "$DIR/../.." && pwd)

PASTA="$HOME/metroisjustabus-observabilidade"
PROJETO="metro-observabilidade"
REDE="metroisjustabus-prod_metro-interna"
ATIVAS="$HOME/metroisjustabus-prod/nginx/cores/ativas.conf"
COMPOSE_EXTRA=""
ESPERA=90
SERVICOS=(core bilhetes notificacoes)

erro() {
    echo "::error::$*" >&2
    exit 1
}

uso() {
    echo "Uso: $0 ligar|desligar|verificar [--pasta D] [--projeto P] [--rede R] [--ativas F] [--compose-extra F]" >&2
    exit 2
}

[[ $# -ge 1 ]] || uso
ACAO="$1"
shift
case "$ACAO" in
    ligar | desligar | verificar) ;;
    *) uso ;;
esac
while [[ $# -gt 0 ]]; do
    [[ $# -ge 2 ]] || uso
    case "$1" in
        --pasta) PASTA="$2" ;;
        --projeto) PROJETO="$2" ;;
        --rede) REDE="$2" ;;
        --ativas) ATIVAS="$2" ;;
        --compose-extra) COMPOSE_EXTRA="$2" ;;
        *) uso ;;
    esac
    shift 2
done
[[ "$PROJETO" =~ ^[a-z0-9][a-z0-9_-]*$ ]] || erro "Nome de projeto inválido: ${PROJETO}"
[[ -z "$COMPOSE_EXTRA" || ( "$COMPOSE_EXTRA" == /* && -f "$COMPOSE_EXTRA" ) ]] ||
    erro "--compose-extra tem de ser um ficheiro com caminho absoluto."

# Usada pela interpolação do compose (networks.producao.name)
export REDE_PRODUCAO="$REDE"

compose() {
    local args=(-p "$PROJETO" --project-directory "$PASTA" -f "$PASTA/docker-compose.yml")
    [[ -z "$COMPOSE_EXTRA" ]] || args+=(-f "$COMPOSE_EXTRA")
    [[ ! -f "$PASTA/.env" ]] || args+=(--env-file "$PASTA/.env")
    docker compose "${args[@]}" "$@"
}

# Resumo da configuração do Prometheus (ficheiros e conteúdo), para saber se mudou
resumo_config() {
    if [[ -d "$PASTA/prometheus" ]]; then
        (cd "$PASTA/prometheus" && find . -type f | LC_ALL=C sort | xargs sha256sum) | sha256sum
    else
        echo nenhuma
    fi
}

copiar() {
    mkdir -p "$PASTA/prometheus" "$PASTA/grafana"
    cp "$DIR/docker-compose.observabilidade.yml" "$PASTA/docker-compose.yml"
    cp "$DIR/prometheus/prometheus.yml" "$PASTA/prometheus/prometheus.yml"
    # As pastas copiadas inteiras: um ficheiro apagado no repositório desaparece também aqui
    rm -rf "$PASTA/prometheus/regras" "$PASTA/grafana/provisioning" "$PASTA/grafana/paineis"
    cp -R "$REPO/deploy/dev/prometheus/regras" "$PASTA/prometheus/regras"
    cp -R "$REPO/deploy/dev/grafana/provisioning" "$PASTA/grafana/provisioning"
    cp -R "$REPO/deploy/dev/grafana/paineis" "$PASTA/grafana/paineis"
}

escrever_env() {
    (
        umask 077
        rm -f "$PASTA/.env.novo"
        printf '%s\n' "GRAFANA_ADMIN_PASSWORD=${GRAFANA_ADMIN_PASSWORD}" >"$PASTA/.env.novo"
        chmod 600 "$PASTA/.env.novo"
        mv -f "$PASTA/.env.novo" "$PASTA/.env"
    )
}

ligar() {
    # Só se mostra o nome do segredo, nunca o valor. Só letras e números, como no dev: vai sem
    # aspas para o .env, onde um $ seria interpolado pelo compose.
    [[ -n "${GRAFANA_ADMIN_PASSWORD:-}" ]] ||
        erro "Falta GRAFANA_ADMIN_PASSWORD (segredo PROD_GRAFANA_ADMIN_PASSWORD): o Grafana não arranca sem password."
    [[ "$GRAFANA_ADMIN_PASSWORD" =~ ^[A-Za-z0-9]+$ ]] ||
        erro "GRAFANA_ADMIN_PASSWORD só pode ter letras e números."
    docker network inspect "$REDE" >/dev/null 2>&1 ||
        erro "A rede da produção ${REDE} não existe: arrancar primeiro a produção (arranque-prod.yml)."

    local antes depois
    antes=$(resumo_config)
    copiar
    escrever_env
    depois=$(resumo_config)

    compose up -d --wait --wait-timeout 120 prometheus grafana ||
        { compose ps -a || true; erro "O Prometheus ou o Grafana não ficaram saudáveis. Ver: docker compose -p ${PROJETO} logs (em ${PASTA})."; }

    # A configuração vem montada da pasta: quando só o conteúdo muda, o contentor não é
    # recriado. O SIGHUP recarrega-a (uma configuração inválida é recusada pelo Prometheus, que
    # fica com a anterior; a pipeline já a validou com o promtool).
    if [[ "$antes" != "$depois" ]]; then
        compose kill -s SIGHUP prometheus >/dev/null ||
            erro "Não foi possível recarregar a configuração do Prometheus."
        echo "Configuração do Prometheus recarregada."
    fi
    echo "Prometheus e Grafana saudáveis (projeto ${PROJETO})."
}

desligar() {
    if [[ ! -f "$PASTA/docker-compose.yml" ]]; then
        echo "Nada a desligar: ${PASTA}/docker-compose.yml não existe."
        return 0
    fi
    compose down
    echo "Prometheus e Grafana desligados; o histórico fica no volume prometheus-dados."
}

# Cor ativa de cada serviço, lida do ativas.conf (mesmo formato do ler_ativas do bluegreen.sh).
# O web não serve métricas e fica de fora.
declare -A COR=()
ler_ativas() {
    local linha s
    [[ -f "$ATIVAS" ]] || erro "Não existe ${ATIVAS}."
    while IFS= read -r linha; do
        if [[ "$linha" =~ ^\ {4}server\ (core|bilhetes|notificacoes|web)-(blue|green):(8000|8080)\ resolve\;$ ]]; then
            COR[${BASH_REMATCH[1]}]="${BASH_REMATCH[2]}"
        fi
    done <"$ATIVAS"
    for s in "${SERVICOS[@]}"; do
        [[ -n "${COR[$s]:-}" ]] || erro "O ${ATIVAS} não tem a cor do ${s}."
    done
}

# Consulta instantânea ao Prometheus, de dentro do contentor (a 9090 só está no loopback).
# A expressão é codificada à mão: só tem letras, _, {, }, ", = e ,.
consultar() {
    local q="$1"
    q=${q//\{/%7B}
    q=${q//\}/%7D}
    q=${q//\"/%22}
    q=${q//=/%3D}
    q=${q//,/%2C}
    compose exec -T prometheus wget -qO- "http://localhost:9090/api/v1/query?query=${q}" 2>/dev/null
}

# 0 se a série tiver o valor 1 (sem jq: o valor lido com grep)
esta_a_um() {
    consultar "$1" | grep -Eq '"value":\[[0-9.e+]+,"1"\]'
}

resumo() {
    [[ -z "${GITHUB_STEP_SUMMARY:-}" ]] || printf '%s\n' "$@" >>"$GITHUB_STEP_SUMMARY"
}

verificar() {
    ler_ativas
    local s alvo falta inicio
    inicio=$SECONDS
    while :; do
        falta=()
        for s in "${SERVICOS[@]}"; do
            alvo="${s}-${COR[$s]}"
            esta_a_um "up{job=\"servicos\",instance=\"${alvo}\"}" || falta+=("$alvo")
        done
        [[ ${#falta[@]} -gt 0 ]] || break
        if ((SECONDS - inicio >= ESPERA)); then
            echo "::error::Sem métricas da cor ativa ao fim de ${ESPERA} s: ${falta[*]}" >&2
            resumo "### Monitorização: falhou" "" "Sem métricas da cor ativa: ${falta[*]}"
            exit 1
        fi
        sleep 5
    done

    local descobertos
    descobertos=$(consultar 'up{job="servicos"}' | grep -o '"instance":"[^"]*"' | cut -d'"' -f4 | LC_ALL=C sort | tr '\n' ' ' || true)
    echo "Alvos descobertos: ${descobertos}"

    local estado
    estado=$(compose ps --format '{{.Health}}' grafana 2>/dev/null || true)
    [[ "$estado" == healthy ]] || erro "O Grafana não está healthy (estado: ${estado:-sem contentor})."
    compose exec -T grafana wget -qO- http://localhost:3000/api/health 2>/dev/null | grep -Eq '"database": ?"ok"' ||
        erro "O /api/health do Grafana não respondeu ok."

    local rabbitmq="sem métricas (plugin rabbitmq_prometheus inativo na imagem?)"
    if esta_a_um 'up{job="rabbitmq"}'; then rabbitmq="OK"; fi

    resumo "### Monitorização da produção" "" "| Serviço | Cor ativa | Alvo | up |" "| --- | --- | --- | --- |"
    for s in "${SERVICOS[@]}"; do
        echo "OK ${s}: ${s}-${COR[$s]} (cor ${COR[$s]}) up=1"
        resumo "| ${s} | ${COR[$s]} | \`${s}-${COR[$s]}\` | 1 |"
    done
    echo "Grafana: healthy; RabbitMQ: ${rabbitmq}"
    resumo "" "Alvos descobertos: ${descobertos}" "" "Grafana: healthy. RabbitMQ (informativo): ${rabbitmq}."
}

"$ACAO"
