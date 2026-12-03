# ---- Base: dependências e código da aplicação ----
FROM python:3.13-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Dependências primeiro: esta camada só é reconstruída quando o requirements.txt muda
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app/ ./app/

# ---- Testes: usada pela pipeline para correr o ruff e o pytest ----
FROM base AS teste

COPY requirements-dev.txt pyproject.toml ./
RUN pip install --no-cache-dir -r requirements-dev.txt

COPY tests/ ./tests/
# Simulador de validador (RF-36): só dev e testes, nunca na imagem final
COPY simulador/ ./simulador/

# ---- Final: a imagem que é publicada e implantada (sem testes nem ferramentas de dev) ----
FROM base AS final

# Não correr como root dentro do contentor
RUN useradd --create-home appuser
USER appuser

# SHA do commit, passado pela pipeline no build (RNF-17)
ARG APP_COMMIT_SHA=desconhecido
ENV APP_COMMIT_SHA=${APP_COMMIT_SHA}

# Porta interna das métricas para o Prometheus (RNF-12, #74): nunca publicada nem encaminhada
# pelo nginx. Um só processo uvicorn (sem --workers): ver app/metricas.py
ENV METRICAS_PORTA=9000

EXPOSE 8000 9000

# Sem logs de acesso em texto: a linha de acesso em JSON é escrita pela app (RNF-12)
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
