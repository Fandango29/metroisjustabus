#!/usr/bin/env bash
# Arranque do ambiente de produção completo na VM metro-prod (issues #36, #76 e #77).
# Usado pelo workflow "Arranque da produção" (.github/workflows/arranque-prod.yml) no runner
# [self-hosted, prod]. Pode correr outra vez: só recria o que mudou.
#
# Os serviços correm em cores (blue-green, RNF-16) e o esquema do Core, do Bilhetes e das Notificações
# é aplicado pelo migrar.sh (#76, #92). Ver BLUEGREEN.md, "Arranque e ativação".
#
# A primeira execução com este script é a ativação: o nginx/destinos.conf da pasta fixa ainda
# não inclui o cores/ativas.conf. Só nessa execução se fazem as cópias de segurança (passo 2),
# e só no fim dela se removem os contentores antigos sem cor (passo 11).
#
#  1. Valida os argumentos e os segredos PROD_* (vindos do ambiente, nunca de ficheiros), e
#     confirma que as quatro imagens existem no GHCR, antes de mexer em nada.
#  2. Só na ativação: cópias em copias/antes-ativacao-<UTC>/ (o .env, o docker-compose.yml e o
#     nginx/destinos.conf antigos, e o pg_dump das quatro bases). Se uma falhar, nada mudou.
#  3. Copia a configuração para a pasta fixa, fora do checkout do runner. O destinos.conf não é
#     tocado aqui (só no passo 9).
#  4. bluegreen.sh --gerar-inicial: o cores/ativas.conf com tudo a blue, se ainda não existir.
#  5. Escreve o .env (600), com as linhas <SERVIÇO>_BLUE_IMAGE e <SERVIÇO>_GREEN_IMAGE: a cor
#     ativa fica com o SHA dado; a inativa mantém a imagem que tinha.
#  6. pull e up da infraestrutura (bases, rabbitmq, keycloak e nginx), à espera dos healthchecks.
#     Depois, urls-cliente-web.sh: os URLs do cliente "web" do Keycloak ficam iguais ao URL público.
#  7. Migrações do Core, do Bilhetes e das Notificações (deploy/dev/migrar.sh). Se falharem, o nginx não mudou.
#  8. up das cores ativas. Se falhar, o nginx não mudou.
#  9. destinos.conf do blue-green (com cópia .anterior), nginx -t e reload.
# 10. Verifica tudo pelo nginx, como um browser o veria. Se falhar depois de o passo 9 ter trocado
#     o destinos.conf, repõe o anterior (o tráfego volta aos contentores sem cor).
# 11. Remove os contentores antigos sem cor (core, bilhetes, notificacoes e web).
#
# Uso:
#   ./arrancar.sh --core <sha> --bilhetes <sha> --notificacoes <sha> --web <sha>
#                 [--url-publico https://10.17.0.204] [--pasta ~/metroisjustabus-prod]
#                 [--tentativas <n>] [--intervalo <segundos>]
# Só para os testes (testes-bluegreen/testar-ativacao.sh):
#   [--projeto <nome>] [--compose-extra <ficheiro compose>]... [--imagem-local]
#   [--url-local http://127.0.0.1:<porta>] [--registo <registo>]

set -euo pipefail

erro() {
    echo "::error::$*" >&2
    exit 1
}

e_inteiro() {
    [[ "$1" =~ ^[0-9]+$ ]]
}

SERVICOS=(core bilhetes notificacoes web)
INFRAESTRUTURA=(core-db bilhetes-db notificacoes-db keycloak-db rabbitmq keycloak nginx)
BASES=(core-db bilhetes-db notificacoes-db keycloak-db)
INCLUIR_CORES='include /etc/nginx/metro/cores/ativas.conf;'

# --- Argumentos (validados antes de qualquer outra coisa) ---
declare -A SHA=()
URL_PUBLICO="https://10.17.0.204"
PASTA="${HOME}/metroisjustabus-prod"
TENTATIVAS=20
INTERVALO_SEGUNDOS=3
REGISTO="ghcr.io/fandango29/metroisjustabus"
# O 8080 do nginx publica-se só em 127.0.0.1 da VM e serve as rotas em HTTP: a 80 só redireciona (#106)
URL_LOCAL="http://127.0.0.1:8080"
PROJETO=""
COMPOSE_EXTRA=()
IMAGEM_LOCAL=false

while [[ $# -gt 0 ]]; do
    case "$1" in
        --core | --bilhetes | --notificacoes | --web | --url-publico | --pasta | --tentativas | \
            --intervalo | --registo | --url-local | --projeto | --compose-extra)
            [[ $# -ge 2 ]] || erro "Falta o valor da opção $1."
            case "$1" in
                --url-publico) URL_PUBLICO="$2" ;;
                --pasta) PASTA="$2" ;;
                --tentativas) TENTATIVAS="$2" ;;
                --intervalo) INTERVALO_SEGUNDOS="$2" ;;
                --registo) REGISTO="$2" ;;
                --url-local) URL_LOCAL="$2" ;;
                --projeto) PROJETO="$2" ;;
                --compose-extra) COMPOSE_EXTRA+=("$2") ;;
                *) SHA["${1#--}"]="$2" ;;
            esac
            shift 2
            ;;
        --imagem-local)
            IMAGEM_LOCAL=true
            shift
            ;;
        *)
            erro "Opção desconhecida: $1"
            ;;
    esac
done

for servico in "${SERVICOS[@]}"; do
    [[ -n "${SHA[$servico]:-}" ]] || erro "Falta a opção obrigatória --${servico}."
    [[ "${SHA[$servico]}" =~ ^[0-9a-f]{40}$ ]] ||
        erro "SHA inválido para ${servico}: '${SHA[$servico]}' (40 caracteres hexadecimais, em minúsculas)."
done
[[ "$URL_PUBLICO" =~ ^https?://[^/[:space:]]+$ ]] ||
    erro "URL público inválido: '${URL_PUBLICO}' (p. ex. https://10.17.0.204, sem barra final)."
[[ "$URL_LOCAL" =~ ^https?://[^/[:space:]]+$ ]] ||
    erro "URL local inválido: '${URL_LOCAL}' (p. ex. http://127.0.0.1:8080, sem barra final)."
[[ -n "$PASTA" && "$PASTA" == /* ]] || erro "A pasta tem de ser um caminho absoluto: '${PASTA}'."
e_inteiro "$TENTATIVAS" || erro "Número de tentativas inválido: '${TENTATIVAS}'."
e_inteiro "$INTERVALO_SEGUNDOS" || erro "Intervalo inválido: '${INTERVALO_SEGUNDOS}'."
[[ "$REGISTO" =~ ^[a-z0-9][a-z0-9./:_-]*$ ]] || erro "Registo inválido: '${REGISTO}'."
[[ -z "$PROJETO" || "$PROJETO" =~ ^[a-z0-9][a-z0-9_-]*$ ]] || erro "Projeto inválido: '${PROJETO}'."
for extra in "${COMPOSE_EXTRA[@]}"; do
    [[ "$extra" == /* && -f "$extra" ]] || erro "Ficheiro compose extra inválido: '${extra}'."
done

for comando in docker jq curl awk cmp; do
    command -v "$comando" >/dev/null || erro "Falta o comando '${comando}' na VM (ver README.md, pré-requisitos)."
done

# --- Segredos: vêm do ambiente (o workflow passa-os a partir dos segredos PROD_*) ---
SEGREDOS=(
    PROD_CORE_DB_PASSWORD
    PROD_BILHETES_DB_PASSWORD
    PROD_NOTIFICACOES_DB_PASSWORD
    PROD_KEYCLOAK_DB_PASSWORD
    PROD_RABBITMQ_PASSWORD
    PROD_KEYCLOAK_ADMIN_PASSWORD
)
for segredo in "${SEGREDOS[@]}"; do
    # Só se mostra o nome do segredo, nunca o valor
    [[ -n "${!segredo:-}" ]] || erro "O segredo ${segredo} não está definido."
    # Símbolos como @, / ou : quebram o DATABASE_URL (o README gera-os em hexadecimal)
    [[ "${!segredo}" =~ ^[A-Za-z0-9]+$ ]] || erro "O segredo ${segredo} só pode ter letras e números."
done

ORIGEM="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ORIGEM_DEV="${ORIGEM}/../dev"
AMBIENTE="${PASTA}/.env"

# --- HTTPS (#106): o certificado e a chave ficam na VM, fora do checkout; só se lê o dono e as
# permissões da chave, nunca o conteúdo. Com http:// (testes, reversão) não se exige nada. ---
CERTIFICADOS="${PASTA}/certs"
NGINX_USER="101:0"
if [[ "$URL_PUBLICO" == https://* ]]; then
    [[ -f "${CERTIFICADOS}/fullchain.pem" ]] ||
        erro "Falta ${CERTIFICADOS}/fullchain.pem (ver README.md, \"Ativar o HTTPS\"). Nada foi feito."
    [[ -f "${CERTIFICADOS}/privkey.pem" ]] ||
        erro "Falta ${CERTIFICADOS}/privkey.pem (ver README.md, \"Ativar o HTTPS\"). Nada foi feito."
    [[ "$(stat -c %a "${CERTIFICADOS}/privkey.pem")" == 600 ]] ||
        erro "A chave ${CERTIFICADOS}/privkey.pem tem de ter as permissões 600. Nada foi feito."
    dono_chave=$(stat -c %u "${CERTIFICADOS}/privkey.pem")
    [[ "$dono_chave" =~ ^[0-9]+$ && "$dono_chave" != 0 ]] ||
        erro "A chave ${CERTIFICADOS}/privkey.pem não pode ser do root (UID 0): tem de ser do utilizador do runner. Nada foi feito."
    certificados_reais=$(cd "$CERTIFICADOS" && pwd -P)
    checkout_real=$(cd "${ORIGEM}/../.." && pwd -P)
    if [[ "$certificados_reais" == "$checkout_real" || "$certificados_reais" == "$checkout_real"/* ]]; then
        erro "A pasta ${CERTIFICADOS} está dentro do checkout do repositório. Nada foi feito."
    fi
    NGINX_USER="${dono_chave}:0"
fi
DESTINOS="${PASTA}/nginx/destinos.conf"
ATIVAS="${PASTA}/nginx/cores/ativas.conf"

# --- 1. As imagens têm de existir no GHCR (nunca são construídas na VM) ---
declare -A IMAGEM=()
for servico in "${SERVICOS[@]}"; do
    IMAGEM[$servico]="${REGISTO}-${servico}:${SHA[$servico]}"
    if [[ "$IMAGEM_LOCAL" == true ]]; then
        docker image inspect "${IMAGEM[$servico]}" >/dev/null 2>&1 ||
            erro "A imagem local ${IMAGEM[$servico]} não existe."
    elif ! docker manifest inspect "${IMAGEM[$servico]}" >/dev/null 2>&1; then
        erro "A imagem ${IMAGEM[$servico]} não existe no GHCR (ou falta o login no GHCR)."
    fi
    echo "Imagem encontrada: ${IMAGEM[$servico]}"
done

# --- Docker compose ---
# Antigo: só o docker-compose.yml que está na pasta (o de antes da ativação), para as cópias.
# Novo: o docker-compose.yml e o docker-compose.cores.yml (e os extras dos testes).
PREFIXO=()
[[ -z "$PROJETO" ]] || PREFIXO=(-p "$PROJETO")
COMPOSE_ANTIGO=("${PREFIXO[@]}" --env-file "$AMBIENTE" -f "${PASTA}/docker-compose.yml")
COMPOSE=("${PREFIXO[@]}" --env-file "$AMBIENTE" -f "${PASTA}/docker-compose.yml"
    -f "${PASTA}/docker-compose.cores.yml")
for extra in "${COMPOSE_EXTRA[@]}"; do
    COMPOSE+=(-f "$extra")
done

compose() {
    docker compose "${COMPOSE[@]}" "$@"
}

mostrar_estado() {
    compose ps -a --format "table {{.Service}}\t{{.Image}}\t{{.State}}\t{{.Status}}" || true
}

# Uma operação de cada vez na pasta fixa: o mesmo trinco do bluegreen.sh (ver BLUEGREEN.md,
# "Trinco"). O --gerar-inicial do bluegreen.sh não o usa, por isso pode ser chamado daqui.
mkdir -p "$PASTA"
TRINCO="${PASTA}/.bluegreen.trinco"
mkdir "$TRINCO" 2>/dev/null ||
    erro "Outra operação blue-green está a correr (${TRINCO}). Se nenhuma estiver, ver BLUEGREEN.md, \"Trinco\"."
trap 'rmdir "$TRINCO" 2>/dev/null || true' EXIT
# Um job cancelado envia SIGTERM: sair pelo exit para o trap acima correr
trap 'exit 143' TERM INT

# --- Ativação: o destinos.conf da pasta fixa ainda não é o do blue-green ---
ATIVACAO=false
if [[ -f "$DESTINOS" ]] && ! grep -qxF "$INCLUIR_CORES" "$DESTINOS"; then
    ATIVACAO=true
    echo "Ativação do blue-green e das migrações: o ${DESTINOS} ainda não usa as cores."
    [[ -f "${PASTA}/docker-compose.yml" && -f "$AMBIENTE" ]] ||
        erro "Há um ${DESTINOS} sem cores, mas falta o docker-compose.yml ou o .env em ${PASTA}."
fi

# --- 2. Cópias de segurança (só na ativação) ---
# Caminho comparável entre o do Docker e o desta shell (no Git Bash, os do Docker vêm em C:\...;
# no Docker Desktop, às vezes com /run/desktop/mnt/host). Na VM fica igual.
normalizar() {
    local caminho="$1"
    if command -v cygpath >/dev/null; then
        caminho=$(cygpath -m "$caminho")
    fi
    caminho="${caminho//\\//}"
    caminho="${caminho#/run/desktop/mnt/host}"
    caminho="${caminho,,}"
    if [[ "$caminho" =~ ^([a-z]):(.*)$ ]]; then
        caminho="/${BASH_REMATCH[1]}${BASH_REMATCH[2]}"
    fi
    printf '%s' "${caminho%/}"
}

# Recusa se a pasta das cópias ficar dentro de alguma montagem de um contentor (com o compose
# antigo e com o novo): os dumps e o .env nunca podem ser vistos por um contentor.
verificar_fora_das_montagens() {
    local copias origem saida
    copias=$(normalizar "$1")
    saida=$(
        {
            docker compose "${COMPOSE_ANTIGO[@]}" config --format json
            # O .env ainda é o de antes (escreve-se no passo 5) e não tem o NGINX_USER, que o compose
            # novo exige (":?"): dá-se só a este comando, pelo ambiente (tem precedência sobre o
            # --env-file), e o compose continua a falhar se a variável faltar.
            NGINX_USER="$NGINX_USER" docker compose "${PREFIXO[@]}" --env-file "$AMBIENTE" \
                --project-directory "$PASTA" -f "${ORIGEM}/docker-compose.yml" config --format json
        } | jq -r '.services[] | .volumes[]? | select(.type == "bind") | .source'
    ) || erro "Não foi possível ler as montagens dos contentores. Nada foi feito."
    [[ -n "$saida" ]] || erro "Não encontrei nenhuma montagem no compose (não é de esperar). Nada foi feito."
    while IFS= read -r origem; do
        origem=$(normalizar "$origem")
        if [[ "$copias" == "$origem" || "$copias" == "$origem"/* ]]; then
            erro "A pasta das cópias (${1}) ficaria dentro da montagem ${origem}. Nada foi feito."
        fi
    done <<<"$saida"
}

COPIAS=""

falhou_copia() {
    rm -rf "$COPIAS"
    erro "$1 Nada foi alterado (a pasta destas cópias foi apagada)."
}

fazer_copias() {
    local nome base ficheiro
    COPIAS="${PASTA}/copias/antes-ativacao-$(date -u +%Y%m%dT%H%M%SZ)"
    verificar_fora_das_montagens "${PASTA}/copias"
    echo "A fazer as cópias de segurança em ${COPIAS}"
    (umask 077 && mkdir -p "${PASTA}/copias" && mkdir "$COPIAS") ||
        erro "Não foi possível criar ${COPIAS}."
    chmod 700 "${PASTA}/copias" "$COPIAS"
    for ficheiro in .env docker-compose.yml nginx/destinos.conf; do
        nome=$(basename "$ficheiro")
        if ! cp "${PASTA}/${ficheiro}" "${COPIAS}/${nome}" || ! chmod 600 "${COPIAS}/${nome}"; then
            falhou_copia "Falhou a cópia de ${ficheiro}."
        fi
    done
    for base in "${BASES[@]}"; do
        ficheiro="${COPIAS}/${base%-db}.dump"
        # pg_dump dentro do contentor da base, pelo socket local e com o utilizador e a base
        # do próprio contentor: nenhuma password passa pelos argumentos
        # shellcheck disable=SC2016
        if ! (umask 077 && docker compose "${COMPOSE_ANTIGO[@]}" exec -T "$base" \
            sh -c 'exec pg_dump -Fc -U "$POSTGRES_USER" -d "$POSTGRES_DB"' >"$ficheiro"); then
            falhou_copia "Falhou o pg_dump de ${base}."
        fi
        [[ -s "$ficheiro" ]] || falhou_copia "O pg_dump de ${base} ficou vazio."
        chmod 600 "$ficheiro"
        echo "Cópia: ${ficheiro} ($(wc -c <"$ficheiro" | tr -d ' ') bytes)"
    done
}

if [[ "$ATIVACAO" == true ]]; then
    fazer_copias
fi

# --- 3. Configuração numa pasta fixa, fora do checkout do runner ---
# O actions/checkout limpa o checkout (git clean) e apagaria o .env; e os contentores não
# ficam com montagens presas a um checkout que muda a cada execução.
# Os ficheiros são reescritos no lugar (cp), sem apagar as pastas: as montagens das pastas
# no nginx continuam válidas e o "nginx -s reload" vê a configuração nova.
echo "A copiar a configuração para ${PASTA}"
mkdir -p "${PASTA}/nginx/conf.d" "${PASTA}/keycloak" \
    "${PASTA}/init-db" "${PASTA}/init-db-bilhetes" "${PASTA}/init-db-notificacoes"
cp -f "${ORIGEM}/docker-compose.yml" "${ORIGEM}/docker-compose.cores.yml" "${PASTA}/"
# O destinos.conf da pasta só muda no passo 9 (o do repositório é o de antes do blue-green)
for ficheiro in "${ORIGEM}/nginx/"*.conf; do
    [[ "$(basename "$ficheiro")" == destinos.conf ]] || cp -f "$ficheiro" "${PASTA}/nginx/"
done
cp -f "${ORIGEM}/nginx/conf.d/"* "${PASTA}/nginx/conf.d/"
# Sem https:// não há certificados: o metro_https.conf não se carrega (o nginx não arrancava)
if [[ "$URL_PUBLICO" != https://* ]]; then
    rm -f "${PASTA}/nginx/conf.d/metro_https.conf"
fi
# Esquema das bases: uma só fonte, a de dev. Todos são aplicados pelo migrar.sh (passo 7).
cp -f "${ORIGEM_DEV}/init-db/"*.sql "${PASTA}/init-db/"
cp -f "${ORIGEM_DEV}/init-db-bilhetes/"*.sql "${PASTA}/init-db-bilhetes/"
cp -f "${ORIGEM_DEV}/init-db-notificacoes/"*.sql "${PASTA}/init-db-notificacoes/"

# Realm: o de dev, com os redirect URIs do cliente "web" trocados pelos de produção
jq --arg url "$URL_PUBLICO" '
    .clients |= map(
        if .clientId == "web" then
            .redirectUris = [$url + "/*"]
            | .webOrigins = [$url]
            | .attributes["post.logout.redirect.uris"] = ($url + "/*")
        else . end
    )' "${ORIGEM_DEV}/keycloak/realm-metroisjustabus.json" >"${PASTA}/keycloak/realm-metroisjustabus.json.novo"
mv -f "${PASTA}/keycloak/realm-metroisjustabus.json.novo" "${PASTA}/keycloak/realm-metroisjustabus.json"

cd "$PASTA"

# Numa pasta nova (sem produção anterior) não há tráfego a manter: o destinos.conf do blue-green
# entra já, porque o nginx não arranca sem ele
if [[ ! -f "$DESTINOS" ]]; then
    cp "${PASTA}/nginx/destinos-bluegreen.conf" "$DESTINOS"
fi

# --- 4. Cor ativa de cada serviço ---
bash "${ORIGEM}/bluegreen.sh" --gerar-inicial --pasta "$PASTA" ||
    erro "Falhou o bluegreen.sh --gerar-inicial."
declare -A COR_ATIVA=()
while IFS= read -r linha; do
    if [[ "$linha" =~ ^\ {4}server\ (core|bilhetes|notificacoes|web)-(blue|green):(8000|8080)\ resolve\;$ ]]; then
        COR_ATIVA[${BASH_REMATCH[1]}]="${BASH_REMATCH[2]}"
    fi
done <"$ATIVAS"
for servico in "${SERVICOS[@]}"; do
    [[ -n "${COR_ATIVA[$servico]:-}" ]] || erro "O ${ATIVAS} não tem a cor do ${servico}."
done

# --- 5. .env a partir dos segredos (nasce com permissões 600 por causa do umask) ---
# Do .env anterior só se lê a linha da cor inativa de cada serviço (nunca se mostra)
ler_do_ambiente() {
    [[ -f "$AMBIENTE" ]] || return 0
    awk -v chave="$1" 'index($0, chave "=") == 1 { print substr($0, length(chave) + 2); exit }' "$AMBIENTE"
}

LINHAS_CORES=()
for servico in "${SERVICOS[@]}"; do
    ativa="${COR_ATIVA[$servico]}"
    if [[ "$ativa" == blue ]]; then inativa=green; else inativa=blue; fi
    chave_inativa="${servico^^}_${inativa^^}_IMAGE"
    anterior=$(ler_do_ambiente "$chave_inativa")
    padrao="^${REGISTO//./\\.}-${servico}:[0-9a-f]{40}$"
    # A cor inativa guarda a versão para o rollback manual; sem uma imagem válida, a mesma da ativa
    [[ "$anterior" =~ $padrao ]] || anterior="${IMAGEM[$servico]}"
    LINHAS_CORES+=("${servico^^}_${ativa^^}_IMAGE=${IMAGEM[$servico]}" "${chave_inativa}=${anterior}")
    echo "Cores do ${servico}: ${ativa} (ativa) com ${SHA[$servico]}; ${inativa} com ${anterior##*:}"
done

(
    umask 077
    printf '%s\n' \
        "# Escrito pelo arrancar.sh a partir dos segredos PROD_* do repositório. Não editar à mão." \
        "# As linhas <SERVIÇO>_<COR>_IMAGE são depois mudadas só pelo bluegreen.sh." \
        "CORE_IMAGE=${IMAGEM[core]}" \
        "BILHETES_IMAGE=${IMAGEM[bilhetes]}" \
        "NOTIFICACOES_IMAGE=${IMAGEM[notificacoes]}" \
        "WEB_IMAGE=${IMAGEM[web]}" \
        "${LINHAS_CORES[@]}" \
        "URL_PUBLICO=${URL_PUBLICO}"         "NGINX_USER=${NGINX_USER}" \
        "CORE_DB_USER=core" \
        "CORE_DB_PASSWORD=${PROD_CORE_DB_PASSWORD}" \
        "CORE_DB_NAME=core" \
        "BILHETES_DB_USER=bilhetes" \
        "BILHETES_DB_PASSWORD=${PROD_BILHETES_DB_PASSWORD}" \
        "BILHETES_DB_NAME=bilhetes" \
        "NOTIFICACOES_DB_USER=notificacoes" \
        "NOTIFICACOES_DB_PASSWORD=${PROD_NOTIFICACOES_DB_PASSWORD}" \
        "NOTIFICACOES_DB_NAME=notificacoes" \
        "KEYCLOAK_DB_USER=keycloak" \
        "KEYCLOAK_DB_PASSWORD=${PROD_KEYCLOAK_DB_PASSWORD}" \
        "KEYCLOAK_DB_NAME=keycloak" \
        "RABBITMQ_DEFAULT_USER=metro" \
        "RABBITMQ_DEFAULT_PASS=${PROD_RABBITMQ_PASSWORD}" \
        "KEYCLOAK_ADMIN_USER=admin" \
        "KEYCLOAK_ADMIN_PASSWORD=${PROD_KEYCLOAK_ADMIN_PASSWORD}" >"${AMBIENTE}.novo"
    mv -f "${AMBIENTE}.novo" "$AMBIENTE"
)
# Só o utilizador do runner pode ler o .env, porque contém as passwords
chmod 600 "$AMBIENTE"

CORES_ATIVAS=()
for servico in "${SERVICOS[@]}"; do
    CORES_ATIVAS+=("${servico}-${COR_ATIVA[$servico]}")
done

# --- 6. Infraestrutura: bases, broker, Keycloak e nginx ---
# Na ativação, o core-db e o bilhetes-db são recriados uma vez (perdem a montagem do initdb.d; o
# volume fica); o notificacoes-db também, na primeira vez depois da #92. Os contentores sem cor continuam a correr e a receber o tráfego.
echo "A descarregar as imagens"
if [[ "$IMAGEM_LOCAL" == true ]]; then
    compose pull --quiet "${INFRAESTRUTURA[@]}" || erro "Falhou o docker compose pull."
else
    compose pull --quiet "${INFRAESTRUTURA[@]}" "${CORES_ATIVAS[@]}" || erro "Falhou o docker compose pull."
fi

echo "A arrancar a infraestrutura (à espera dos healthchecks)"
if ! compose up -d --no-build --wait --wait-timeout 300 "${INFRAESTRUTURA[@]}"; then
    mostrar_estado
    erro "Há contentores da infraestrutura que não ficaram saudáveis. Ver: docker compose logs <serviço> (em ${PASTA})."
fi

# O cliente "web" do Keycloak passa a ter os URLs do URL_PUBLICO (sem partialImport: #106)
echo "A atualizar os URLs do cliente web do Keycloak"
URLS_ARGS=(--url-publico "$URL_PUBLICO" --pasta "$PASTA")
[[ -z "$PROJETO" ]] || URLS_ARGS+=(--projeto "$PROJETO")
for extra in "${COMPOSE_EXTRA[@]}"; do
    URLS_ARGS+=(--compose-extra "$extra")
done
bash "${ORIGEM}/urls-cliente-web.sh" "${URLS_ARGS[@]}" ||
    erro "Falhou o urls-cliente-web.sh. O nginx não mudou: os serviços que estavam a correr continuam."

# --- 7. Migrações (o nginx ainda não mudou: se falharem, quem servia continua a servir) ---
for servico in core bilhetes notificacoes; do
    case "$servico" in
        core) pasta_esquema=init-db ;;
        bilhetes) pasta_esquema=init-db-bilhetes ;;
        notificacoes) pasta_esquema=init-db-notificacoes ;;
    esac
    echo "A aplicar as migrações do ${servico}"
    bash "${ORIGEM_DEV}/migrar.sh" --servico "$servico" --pasta "${PASTA}/${pasta_esquema}" -- "${COMPOSE[@]}" ||
        erro "As migrações do ${servico} falharam. O nginx não mudou: os serviços que estavam a correr continuam."
done

# --- 8. Cores ativas ---
echo "A arrancar as cores ativas: ${CORES_ATIVAS[*]}"
if ! compose up -d --no-build --no-deps --wait --wait-timeout 300 "${CORES_ATIVAS[@]}"; then
    mostrar_estado
    erro "Há cores que não ficaram saudáveis. O nginx não mudou: os serviços que estavam a correr continuam."
fi

# --- 9. nginx: destinos.conf do blue-green, nginx -t e reload ---
TROCADO=false
if ! cmp -s "${PASTA}/nginx/destinos-bluegreen.conf" "$DESTINOS"; then
    cp -p "$DESTINOS" "${DESTINOS}.anterior"
    cp "${PASTA}/nginx/destinos-bluegreen.conf" "${DESTINOS}.novo"
    chmod 644 "${DESTINOS}.novo"
    mv -f "${DESTINOS}.novo" "$DESTINOS"
    TROCADO=true
    echo "destinos.conf do blue-green no lugar (cópia do anterior em ${DESTINOS}.anterior)"
fi

repor_destinos() {
    mv -f "${DESTINOS}.anterior" "$DESTINOS"
    if compose exec -T nginx nginx -t -q && compose exec -T nginx nginx -s reload; then
        echo "::error::Reposto o destinos.conf anterior: o tráfego voltou aos contentores sem cor." >&2
    else
        echo "::error::Não foi possível recarregar o nginx com o destinos.conf anterior." >&2
    fi
}

# O nginx não é recriado quando só muda a configuração montada: valida-se e recarrega-se
if ! compose exec -T nginx nginx -t -q; then
    if [[ "$TROCADO" == true ]]; then
        mv -f "${DESTINOS}.anterior" "$DESTINOS"
        erro "A configuração do nginx tem erros. Reposto o destinos.conf anterior, sem reload."
    fi
    erro "A configuração do nginx tem erros."
fi
compose exec -T nginx nginx -s reload

# --- 10. Verificação pelo nginx, como um browser o veria ---
# Repete um pedido até ele passar na verificação dada (o nginx resolve os nomes em execução e
# pode precisar de alguns segundos para ver um contentor acabado de criar)
verificar() {
    local descricao="$1" caminho="$2" filtro="$3" i resposta
    for ((i = 1; i <= TENTATIVAS; i++)); do
        if resposta=$(curl -fsS --max-time 5 "${URL_LOCAL}${caminho}" 2>/dev/null) &&
            jq -e "$filtro" >/dev/null 2>&1 <<<"$resposta"; then
            echo "OK: ${descricao}"
            return 0
        fi
        sleep "$INTERVALO_SEGUNDOS"
    done
    echo "::error::Falhou a verificação: ${descricao} (${caminho})." >&2
    return 1
}

verificar_tudo() {
    local servico id_teste cabecalhos issuer
    verificar "nginx responde" "/health" '.status == "ok"' || return 1
    for servico in core bilhetes notificacoes; do
        verificar "${servico} saudável" "/api/${servico}/health" '.status == "ok"' || return 1
        verificar "${servico} na versão ${SHA[$servico]}" "/api/${servico}/version" \
            ".servico == \"${servico}\" and .commit == \"${SHA[$servico]}\"" || return 1
    done
    verificar "web na versão ${SHA[web]}" "/version" ".servico == \"web\" and .commit == \"${SHA[web]}\"" ||
        return 1

    # O Keycloak tem de anunciar o URL público, sem a porta interna 8080
    issuer="${URL_PUBLICO}/auth/realms/metroisjustabus"
    verificar "Keycloak com o realm e issuer ${issuer}" \
        "/auth/realms/metroisjustabus/.well-known/openid-configuration" \
        ".issuer == \"${issuer}\" and ([.. | strings | select(test(\":8080\"))] | length == 0)" || return 1

    # O ID de correlação passa pelo nginx e volta na resposta (RNF-12)
    id_teste="arranque-$(date +%s)"
    cabecalhos=$(curl -fsS --max-time 5 -o /dev/null -D - -H "X-Correlation-ID: ${id_teste}" \
        "${URL_LOCAL}/api/core/health") || return 1
    if ! grep -qi "^x-correlation-id: ${id_teste}" <<<"${cabecalhos//$'\r'/}"; then
        echo "::error::O nginx não devolveu o X-Correlation-ID enviado." >&2
        return 1
    fi
    echo "OK: X-Correlation-ID passa pelo nginx"
}

if ! verificar_tudo; then
    mostrar_estado
    if [[ "$TROCADO" == true ]]; then
        repor_destinos
    fi
    erro "A verificação pelo nginx falhou."
fi

# --- 11. Contentores antigos sem cor (só existem até à ativação) ---
echo "A remover os contentores sem cor (se ainda existirem)"
compose rm -sf core bilhetes notificacoes web

mostrar_estado

# --- Resumo (também no resumo do job) ---
esquema() {
    # As variáveis expandem-se dentro do contentor (as dele), não aqui
    # shellcheck disable=SC2016
    printf '%s\n' "SELECT nome, modo, to_char(aplicada_em AT TIME ZONE 'Europe/Lisbon', 'YYYY-MM-DD HH24:MI') FROM esquema_migracoes ORDER BY nome;" |
        compose exec -T "$1" sh -c 'exec psql -X -q -At -F " | " -U "$POSTGRES_USER" -d "$POSTGRES_DB"' ||
        echo "(não foi possível ler a esquema_migracoes)"
}

TITULO="Arranque da produção"
[[ "$ATIVACAO" == false ]] || TITULO+=" (ativação do blue-green e das migrações)"
# Os acentos graves nos printf são Markdown do resumo, não substituições de comandos
# shellcheck disable=SC2016
RESUMO=$(
    printf '### %s\n\n' "$TITULO"
    printf '| Serviço | Cor ativa | SHA |\n| --- | --- | --- |\n'
    for servico in "${SERVICOS[@]}"; do
        printf '| %s | %s | `%s` |\n' "$servico" "${COR_ATIVA[$servico]}" "${SHA[$servico]}"
    done
    if [[ -n "$COPIAS" ]]; then
        printf '\nCópias de segurança em `%s` (pasta 700, ficheiros 600):\n\n' "$COPIAS"
        for ficheiro in "$COPIAS"/.env "$COPIAS"/*; do
            printf -- '- `%s` (%s bytes)\n' "$(basename "$ficheiro")" "$(wc -c <"$ficheiro" | tr -d ' ')"
        done
    fi
    for servico in core bilhetes notificacoes; do
        printf '\n`esquema_migracoes` do %s (nome | modo | data em Lisboa):\n\n```\n%s\n```\n' \
            "$servico" "$(esquema "${servico}-db")"
    done
)
printf '%s\n' "$RESUMO"
if [[ -n "${GITHUB_STEP_SUMMARY:-}" ]]; then
    printf '%s\n' "$RESUMO" >>"$GITHUB_STEP_SUMMARY"
fi
echo "Produção a correr em ${URL_PUBLICO}"
