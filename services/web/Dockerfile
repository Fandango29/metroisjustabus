# ---- Base: dependências e código da aplicação ----
FROM node:24.22.3-alpine AS base

WORKDIR /app

# Dependências primeiro: esta camada só é reconstruída quando o package-lock.json muda
COPY package.json package-lock.json ./
RUN npm ci --no-fund --no-audit

COPY . .

# ---- Testes: usada pela pipeline para correr o ESLint e o Vitest ----
FROM base AS teste

# ---- Build: gera os ficheiros estáticos em dist/ ----
FROM base AS build

RUN npm run build

# ---- Final: a imagem que é publicada e implantada (só nginx e os ficheiros estáticos) ----
# Imagem do nginx que não corre como root e escuta na porta 8080
FROM nginxinc/nginx-unprivileged:1.30.6-alpine AS final

# SHA do commit, passado pela pipeline no build (RNF-17)
ARG APP_COMMIT_SHA=desconhecido

# Login (RF-50): o /config.json diz à Web App onde está o Keycloak. Por omissão, o da
# produção (/auth no mesmo site); a metro-dev muda-os no compose, sem reconstruir a imagem.
# O envsubst da imagem só troca as variáveis WEB_* no template do nginx.
ENV NGINX_ENVSUBST_FILTER=^WEB_ \
    WEB_KEYCLOAK_URL=/auth \
    WEB_KEYCLOAK_REALM=metroisjustabus \
    WEB_KEYCLOAK_CLIENTE=web

USER root
RUN mkdir -p /usr/share/nginx/metro \
    && printf '{"servico":"web","commit":"%s"}' "$APP_COMMIT_SHA" > /usr/share/nginx/metro/version.json \
    # Sem o default.conf da imagem: se o template não for escrito, o nginx não serve uma
    # página por omissão e o /health falha (em vez de parecer que está tudo bem)
    && rm -f /etc/nginx/conf.d/default.conf
USER nginx

COPY nginx.conf /etc/nginx/templates/default.conf.template
COPY --chmod=755 docker-entrypoint.d/12-validar-login-web.sh /docker-entrypoint.d/
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 8080
