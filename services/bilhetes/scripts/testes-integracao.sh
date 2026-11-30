#!/usr/bin/env bash
# Testes do Bilhetes (unitários e de integração) com um PostgreSQL e um RabbitMQ descartáveis
# (#25 e #59, como o script do Core da #52 e da #16).
#
# Uso, em qualquer pasta (Linux ou Git Bash no Windows):
#   bash services/bilhetes/scripts/testes-integracao.sh [argumentos extra do pytest]
#
# Constrói a imagem de testes, arranca um postgres:16.16 e um rabbitmq:4.1.8-management (as
# imagens do dev) numa rede própria, sem portas publicadas e com passwords geradas aqui, corre
# o pytest com cobertura e remove os contentores e a rede no fim, também quando os testes
# falham. Não lê nenhum .env e não usa o compose. Os restos de execuções que morreram a meio
# (label metro.testes=bilhetes-local) são apagados no início; nenhum outro contentor é tocado.

set -euo pipefail

RAIZ=$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)
cd "$RAIZ"
# Git Bash: não converter /init-db e afins em caminhos do Windows (os caminhos daqui são relativos)
export MSYS_NO_PATHCONV=1

LABEL=metro.testes=bilhetes-local
IMAGEM_PG=postgres:16.16                 # a mesma de deploy/dev/docker-compose.yml
IMAGEM_MQ=rabbitmq:4.1.8-management      # a mesma de deploy/dev/docker-compose.yml
IMAGEM_TESTES=metroisjustabus-bilhetes-testes:integracao
BASE=metro_testes         # o conftest recusa apagar o esquema noutra base
NOME=bilhetes-testes-int-$(openssl rand -hex 4)
MQ=$NOME-mq
PYTEST=$NOME-pytest
ENV_PG=$(mktemp)
ENV_MQ=$(mktemp)
ENV_TESTES=$(mktemp)

# Caminho de um ficheiro temporário como o docker o entende (no Git Bash, em formato Windows)
caminho_docker() {
  if command -v cygpath >/dev/null 2>&1; then cygpath -w "$1"; else printf '%s\n' "$1"; fi
}

limpar() {
  docker rm -fv "$PYTEST" "$NOME" "$MQ" >/dev/null 2>&1 || true
  docker network rm "$NOME" >/dev/null 2>&1 || true
  rm -f "$ENV_PG" "$ENV_MQ" "$ENV_TESTES"
}
trap limpar EXIT

echo "A apagar restos de execuções anteriores (label $LABEL)..."
docker ps -aq --filter "label=$LABEL" | xargs -r docker rm -fv >/dev/null
docker network ls -q --filter "label=$LABEL" | xargs -r docker network rm >/dev/null

docker build --target teste -t "$IMAGEM_TESTES" services/bilhetes

# As passwords vão só nos ficheiros temporários (600), nunca na linha de comandos
password=$(openssl rand -hex 24)
printf 'POSTGRES_USER=%s\nPOSTGRES_DB=%s\nPOSTGRES_PASSWORD=%s\n' "$BASE" "$BASE" "$password" \
  >"$ENV_PG"
printf 'TESTES_DATABASE_URL=postgresql://%s:%s@%s:5432/%s\nTESTES_INIT_DB=/init-db\n' \
  "$BASE" "$password" "$NOME" "$BASE" >"$ENV_TESTES"
password=$(openssl rand -hex 24)
printf 'RABBITMQ_DEFAULT_USER=%s\nRABBITMQ_DEFAULT_PASS=%s\n' "$BASE" "$password" >"$ENV_MQ"
printf 'TESTES_RABBITMQ_URL=amqp://%s:%s@%s:5672/\n' "$BASE" "$password" "$MQ" >>"$ENV_TESTES"
unset password

docker network create --label "$LABEL" "$NOME" >/dev/null
docker run -d --name "$NOME" --label "$LABEL" --network "$NOME" \
  --tmpfs /var/lib/postgresql/data --env-file "$(caminho_docker "$ENV_PG")" "$IMAGEM_PG" >/dev/null
# tmpfs do utilizador rabbitmq (uid 999 na imagem): com o dono root, o broker não lê o cookie
docker run -d --name "$MQ" --hostname "$MQ" --label "$LABEL" --network "$NOME" \
  --tmpfs /var/lib/rabbitmq:uid=999,gid=999,mode=0700 \
  --env-file "$(caminho_docker "$ENV_MQ")" "$IMAGEM_MQ" >/dev/null

# Pela rede (127.0.0.1): o servidor temporário do arranque só ouve no socket local
pronto() { docker exec "$NOME" pg_isready -q -h 127.0.0.1 -U "$BASE" -d "$BASE"; }
for _ in $(seq 60); do
  pronto && break
  sleep 1
done
pronto || { echo "O PostgreSQL de testes não ficou pronto em 60 s" >&2; exit 1; }

# O RabbitMQ demora mais a arrancar: pronto quando aceita ligações AMQP. O diagnóstico corre
# como rabbitmq: como root, podia criar o cookie do Erlang antes do broker e ele deixava de o ler
mq_pronto() {
  docker exec -u rabbitmq "$MQ" rabbitmq-diagnostics -q check_port_connectivity >/dev/null 2>&1
}
for _ in $(seq 90); do
  mq_pronto && break
  sleep 1
done
mq_pronto || { echo "O RabbitMQ de testes não ficou pronto em 90 s" >&2; exit 1; }

docker create --name "$PYTEST" --label "$LABEL" --network "$NOME" \
  --env-file "$(caminho_docker "$ENV_TESTES")" "$IMAGEM_TESTES" \
  pytest -v --cov=app --cov-report=term-missing --cov-fail-under=70 "$@" >/dev/null
docker cp deploy/dev/init-db-bilhetes "$PYTEST:/init-db"
docker start -a "$PYTEST"
