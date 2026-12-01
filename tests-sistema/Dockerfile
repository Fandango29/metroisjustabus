# Testes de sistema do ambiente de dev (#75). Corre na metro-dev, depois do deploy, com
# --network host (chega a localhost:8000-8003) e --read-only: ver README.md.
FROM python:3.13.18-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /testes

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY pytest.ini apoio.py conftest.py test_*.py ./

# Sem privilégios: os testes só fazem pedidos HTTP
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin testes
USER testes

CMD ["pytest"]
