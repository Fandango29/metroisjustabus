#!/usr/bin/env bash
# Deploy de um serviço no ambiente de desenvolvimento, com smoke test e rollback automático.
# Usado pela pipeline (job "Deploy em desenvolvimento") no runner Linux da VM metro-dev.
# Cada serviço é implantado sozinho, sem mexer nos outros (RNF-15). Antes do serviço,
# garante que o RabbitMQ partilhado está a correr e saudável (issue #43) e, com o segredo
# GRAFANA_ADMIN_PASSWORD, o Prometheus e o Grafana (issue #74, sem bloquear o deploy). No Core e
# no Bilhetes e nas Notificações, aplica as migrações do esquema antes da versão nova (migrar.sh,
# issues #76 e #92).
# Mesmo comportamento do deploy.ps1 (versão para Windows), exceto o RabbitMQ, que só este
# script garante (ver README.md).
#
# Uso:
#   ./deploy.sh --servico core|bilhetes|notificacoes|web --porta <n> --imagem <imagem> --sha <sha>
#               [--simular-falha] [--tentativas <n>] [--intervalo <segundos>]

set -euo pipefail

erro() {
    echo "$*" >&2
    exit 1
}

e_inteiro() {
    [[ "$1" =~ ^-?[0-9]+$ ]]
}

# --- Argumentos (validados antes de qualquer outra coisa) ---
SERVICO=""
PORTA=""
IMAGEM=""
SHA=""
SIMULAR_FALHA=false
TENTATIVAS=10
INTERVALO_SEGUNDOS=3

while [[ $# -gt 0 ]]; do
    case "$1" in
        --servico | --porta | --imagem | --sha | --tentativas | --intervalo)
            [[ $# -ge 2 ]] || erro "Falta o valor da opção $1."
            case "$1" in
                --servico) SERVICO="$2" ;;
                --porta) PORTA="$2" ;;
                --imagem) IMAGEM="$2" ;;
                --sha) SHA="$2" ;;
                --tentativas) TENTATIVAS="$2" ;;
                --intervalo) INTERVALO_SEGUNDOS="$2" ;;
            esac
            shift 2
            ;;
        --simular-falha)
            SIMULAR_FALHA=true
            shift
            ;;
        *)
            erro "Opção desconhecida: $1"
            ;;
    esac
done

[[ -n "$SERVICO" ]] || erro "Falta a opção obrigatória --servico."
[[ -n "$PORTA" ]] || erro "Falta a opção obrigatória --porta."
[[ -n "$IMAGEM" ]] || erro "Falta a opção obrigatória --imagem."
[[ -n "$SHA" ]] || erro "Falta a opção obrigatória --sha."
case "$SERVICO" in
    core | bilhetes | notificacoes | web) ;;
    *) erro "Serviço inválido: '$SERVICO' (valores aceites: core, bilhetes, notificacoes, web)." ;;
esac
e_inteiro "$PORTA" || erro "Porta inválida: '$PORTA' (tem de ser um número inteiro)."
e_inteiro "$TENTATIVAS" || erro "Número de tentativas inválido: '$TENTATIVAS'."
e_inteiro "$INTERVALO_SEGUNDOS" || erro "Intervalo inválido: '$INTERVALO_SEGUNDOS'."

cd "$(dirname "${BASH_SOURCE[0]}")"

CONTENTOR="metroisjustabus-dev-${SERVICO}-1"
URL_BASE="http://localhost:${PORTA}"
VARIAVEL_IMAGEM="${SERVICO^^}_IMAGE"

# Corre um comando docker e falha o script se o comando falhar
executar_docker() {
    if ! docker "$@"; then
        erro "Falhou o comando: docker $*"
    fi
}

# Smoke test: /health responde ok e /version mostra o serviço e o SHA esperados.
# As comparações não distinguem maiúsculas de minúsculas, como o -eq do PowerShell.
testar_servico() {
    local sha_esperado="$1" caminho_health="$2"
    local i health versao estado servico commit
    for ((i = 1; i <= TENTATIVAS; i++)); do
        if health=$(curl -fsS --max-time 5 "${URL_BASE}${caminho_health}" 2>&1) &&
            versao=$(curl -fsS --max-time 5 "${URL_BASE}/version" 2>&1); then
            estado=$(jq -r '.status // empty' <<<"$health" 2>/dev/null || true)
            servico=$(jq -r '.servico // empty' <<<"$versao" 2>/dev/null || true)
            commit=$(jq -r '.commit // empty' <<<"$versao" 2>/dev/null || true)
            if [[ "${estado,,}" == "ok" && "${servico,,}" == "${SERVICO,,}" && "${commit,,}" == "${sha_esperado,,}" ]]; then
                echo "Smoke test OK (tentativa ${i}): ${SERVICO} na versão ${commit}"
                return 0
            fi
            echo "Tentativa ${i}: resposta inesperada (${servico}, ${commit})"
        else
            # Quando o curl falha, $health ou $versao contém a mensagem de erro do curl
            local mensagem="${versao:-$health}"
            echo "Tentativa ${i}: o serviço ainda não responde (${mensagem})"
        fi
        versao=""
        sleep "$INTERVALO_SEGUNDOS"
    done
    return 1
}

# 1. Guardar a versão que está a correr agora, para o rollback
IMAGEM_ANTERIOR=$(docker ps -a --filter "name=^${CONTENTOR}\$" --format "{{.Image}}" || true)
if [[ -n "$IMAGEM_ANTERIOR" ]]; then
    echo "Versão atualmente em execução: ${IMAGEM_ANTERIOR}"
else
    echo "Não há nenhuma versão de ${SERVICO} em execução (primeiro deploy)."
fi

# 2. Criar o .env a partir do segredo da pipeline (nunca vem do repositório)
if [[ -z "${POSTGRES_PASSWORD:-}" ]]; then
    erro "O segredo POSTGRES_PASSWORD não está definido."
fi
if [[ "$SERVICO" == bilhetes && -z "${BILHETES_DB_PASSWORD:-}" ]]; then
    erro "O segredo BILHETES_DB_PASSWORD não está definido."
fi
if [[ "$SERVICO" == notificacoes && -z "${NOTIFICACOES_DB_PASSWORD:-}" ]]; then
    erro "O segredo NOTIFICACOES_DB_PASSWORD não está definido."
fi
# O RabbitMQ é partilhado por todos os serviços: o segredo é obrigatório em todos os deploys.
# Só se mostra o nome do segredo, nunca o valor.
if [[ -z "${RABBITMQ_PASSWORD:-}" ]]; then
    erro "O segredo RABBITMQ_PASSWORD não está definido."
fi
# Símbolos como @, / ou : quebram o RABBITMQ_URL (a mesma regra do deploy/prod/arrancar.sh)
if [[ ! "$RABBITMQ_PASSWORD" =~ ^[A-Za-z0-9]+$ ]]; then
    erro "O segredo RABBITMQ_PASSWORD só pode ter letras e números."
fi
RABBITMQ_UTILIZADOR="metro"

# Observabilidade (#74): o segredo GRAFANA_ADMIN_PASSWORD é opcional para o deploy. Sem ele, ou
# com um valor inválido, só um aviso: o Prometheus e o Grafana não são garantidos neste deploy e
# o serviço é implantado na mesma. Só se mostra o nome do segredo, nunca o valor.
OBSERVABILIDADE=true
if [[ -z "${GRAFANA_ADMIN_PASSWORD:-}" ]]; then
    echo "::warning::O segredo GRAFANA_ADMIN_PASSWORD não está definido: o Prometheus e o Grafana não são garantidos neste deploy."
    OBSERVABILIDADE=false
elif [[ ! "$GRAFANA_ADMIN_PASSWORD" =~ ^[A-Za-z0-9]+$ ]]; then
    echo "::warning::O segredo GRAFANA_ADMIN_PASSWORD só pode ter letras e números: o Prometheus e o Grafana não são garantidos neste deploy."
    OBSERVABILIDADE=false
fi

# O .env nasce com permissões 600 (umask) e só substitui o anterior quando está completo
(
    umask 077
    printf '%s\n' \
        "POSTGRES_USER=core" \
        "POSTGRES_PASSWORD=${POSTGRES_PASSWORD}" \
        "POSTGRES_DB=core" \
        "RABBITMQ_DEFAULT_USER=${RABBITMQ_UTILIZADOR}" \
        "RABBITMQ_DEFAULT_PASS=${RABBITMQ_PASSWORD}" >.env.novo
    # A password da base do Bilhetes é escrita sempre que o segredo existe, para que o
    # deploy de outro serviço não a apague do .env
    if [[ -n "${BILHETES_DB_PASSWORD:-}" ]]; then
        printf '%s\n' \
            "BILHETES_DB_USER=bilhetes" \
            "BILHETES_DB_PASSWORD=${BILHETES_DB_PASSWORD}" \
            "BILHETES_DB_NAME=bilhetes" >>.env.novo
    fi
    # A password da base das Notificações é escrita sempre que o segredo existe, para que o
    # deploy de outro serviço não a apague do .env
    if [[ -n "${NOTIFICACOES_DB_PASSWORD:-}" ]]; then
        printf '%s\n' \
            "NOTIFICACOES_DB_USER=notificacoes" \
            "NOTIFICACOES_DB_PASSWORD=${NOTIFICACOES_DB_PASSWORD}" \
            "NOTIFICACOES_DB_NAME=notificacoes" >>.env.novo
    fi
    # A password do Grafana só é escrita quando o segredo é válido
    if [[ "$OBSERVABILIDADE" == true ]]; then
        printf '%s\n' "GRAFANA_ADMIN_PASSWORD=${GRAFANA_ADMIN_PASSWORD}" >>.env.novo
    fi
    mv -f .env.novo .env
)
# Só o utilizador do runner pode ler o .env, porque contém as passwords
chmod 600 .env

# 3. Garantir que o RabbitMQ está a correr e saudável, antes de mexer no serviço.
# Se o contentor já existe com a mesma configuração, o compose não o recria: só o arranca
# se estiver parado e espera pelo healthcheck.
echo "A garantir o RabbitMQ (à espera do healthcheck)"
if ! docker compose up -d --no-build --wait --wait-timeout 180 rabbitmq; then
    docker compose ps -a rabbitmq || true
    erro "O RabbitMQ não ficou saudável. Ver: docker compose logs rabbitmq (em deploy/dev)."
fi

# O healthcheck não testa as credenciais, e o RABBITMQ_DEFAULT_PASS só é aplicado com o
# volume vazio. A password vai para o curl pelo stdin (printf é builtin): não aparece na
# lista de processos nem no log.
rabbitmq_aceita_credenciais() {
    printf 'user = "%s:%s"\n' "$RABBITMQ_UTILIZADOR" "$RABBITMQ_PASSWORD" |
        curl -fsS --max-time 5 -o /dev/null -K - "http://localhost:15672/api/whoami" 2>/dev/null
}
CREDENCIAIS_OK=false
for ((i = 1; i <= TENTATIVAS; i++)); do
    if rabbitmq_aceita_credenciais; then
        CREDENCIAIS_OK=true
        break
    fi
    sleep "$INTERVALO_SEGUNDOS"
done
if [[ "$CREDENCIAIS_OK" != true ]]; then
    erro "O RabbitMQ não aceita o utilizador ${RABBITMQ_UTILIZADOR} com o segredo RABBITMQ_PASSWORD. O volume foi provavelmente criado com outra password (ver deploy/dev/README.md)."
fi
echo "RabbitMQ saudável e com as credenciais do segredo RABBITMQ_PASSWORD"

# 3b. Garantir o Prometheus e o Grafana (#74). A monitorização não está no caminho crítico: se
# não ficarem saudáveis, só um aviso, e o deploy do serviço continua.
if [[ "$OBSERVABILIDADE" == true ]]; then
    echo "A garantir o Prometheus e o Grafana (à espera do healthcheck)"
    if docker compose --profile observabilidade up -d --no-build --wait --wait-timeout 120 prometheus grafana; then
        # A configuração e as regras vêm montadas do checkout: quando só o conteúdo muda, o
        # contentor não é recriado. O SIGHUP recarrega-as (uma configuração inválida é recusada
        # pelo Prometheus, que fica com a anterior; a pipeline já a validou com o promtool).
        if docker compose --profile observabilidade kill -s SIGHUP prometheus >/dev/null; then
            echo "Prometheus e Grafana saudáveis; configuração do Prometheus recarregada"
        else
            echo "::warning::Não foi possível recarregar a configuração do Prometheus."
        fi
    else
        docker compose --profile observabilidade ps -a prometheus grafana || true
        echo "::warning::O Prometheus ou o Grafana não ficaram saudáveis. Ver: docker compose logs prometheus grafana (em deploy/dev). O deploy de ${SERVICO} continua."
    fi
fi

# 3c. Migrações do esquema (#76, #92), só no Core, no Bilhetes e nas Notificações: a base tem de estar saudável e os
# scripts por aplicar correm antes de a versão nova arrancar. Se falharem, o deploy para aqui e
# a versão anterior do serviço continua a correr (os scripts são compatíveis com ela).
if [[ "$SERVICO" == core || "$SERVICO" == bilhetes || "$SERVICO" == notificacoes ]]; then
    BASE_DADOS="${SERVICO}-db"
    echo "A garantir ${BASE_DADOS} (à espera do healthcheck)"
    if ! docker compose up -d --no-build --wait --wait-timeout 120 "$BASE_DADOS"; then
        docker compose ps -a "$BASE_DADOS" || true
        erro "A base ${BASE_DADOS} não ficou saudável: o deploy parou e a versão anterior de ${SERVICO} continua a correr."
    fi
    echo "A migrar o esquema de ${SERVICO}"
    if ! bash ./migrar.sh --servico "$SERVICO"; then
        erro "A migração do esquema falhou: o deploy parou e a versão anterior de ${SERVICO} continua a correr."
    fi
fi

# 4. Implantar só este serviço, com a imagem publicada no GHCR (sem a reconstruir)
IMAGEM_NOVA="${IMAGEM}:${SHA}"
export "${VARIAVEL_IMAGEM}=${IMAGEM_NOVA}"
echo "A implantar ${IMAGEM_NOVA}"
executar_docker compose pull "$SERVICO"
executar_docker compose up -d --no-build "$SERVICO"

# 5. Smoke test
CAMINHO_HEALTH="/health"
if [[ "$SIMULAR_FALHA" == true ]]; then
    echo "ATENÇÃO: falha do smoke test simulada (demonstração do rollback)"
    CAMINHO_HEALTH="/health-simulacao-de-falha"
fi

if testar_servico "$SHA" "$CAMINHO_HEALTH"; then
    echo "Deploy concluído: ${IMAGEM_NOVA}"
    exit 0
fi

# 6. Rollback para a versão anterior deste serviço
echo "::error::O smoke test falhou para ${IMAGEM_NOVA}"
if [[ -z "$IMAGEM_ANTERIOR" ]]; then
    echo "::error::Não há versão anterior de ${SERVICO} para repor."
    exit 1
fi
echo "A repor a versão anterior: ${IMAGEM_ANTERIOR}"
export "${VARIAVEL_IMAGEM}=${IMAGEM_ANTERIOR}"
executar_docker compose up -d --no-build "$SERVICO"
echo "::warning::Rollback concluído. Em execução: ${IMAGEM_ANTERIOR}"
exit 1
