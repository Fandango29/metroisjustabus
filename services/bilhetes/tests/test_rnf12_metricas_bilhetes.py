"""RNF-12, RNF-11: o código do bilhete, o token e a chave de idempotência fora das métricas.

Em memória (sem DATABASE_URL). Compra e consulta um bilhete pela API e procura os valores
sensíveis em toda a exposição do Prometheus e nas etiquetas das métricas do Bilhetes.
"""

import pytest
from fastapi.testclient import TestClient
from prometheus_client import REGISTRY, generate_latest

from app.main import app

cliente = TestClient(app)
CHAVE = "chave-metricas-rnf12-xyz"


@pytest.fixture(autouse=True)
def sem_base_de_dados(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)


def _etiquetas_do_bilhetes():
    return [
        amostra.labels
        for familia in REGISTRY.collect()
        if familia.name.startswith("metro_http_")
        for amostra in familia.samples
        if amostra.labels.get("servico") == "bilhetes"
    ]


def test_rnf12_codigo_e_token_do_bilhete_nao_vao_para_as_metricas(passageiro):
    compra = cliente.post(
        "/bilhetes",
        json={"tipo_id": "SIMPLES"},
        headers={**passageiro, "Idempotency-Key": CHAVE},
    )
    assert compra.status_code == 201, compra.text
    bilhete = compra.json()
    detalhe = cliente.get(f"/bilhetes/{bilhete['id']}", headers=passageiro)
    assert detalhe.status_code == 200
    assert detalhe.json()["codigo"] == bilhete["codigo"]

    token = passageiro["Authorization"].removeprefix("Bearer ")
    sensiveis = (bilhete["codigo"], token, CHAVE)
    exposicao = generate_latest(REGISTRY).decode("utf-8")
    for valor in sensiveis:
        assert valor not in exposicao

    etiquetas = _etiquetas_do_bilhetes()
    rotas = {e["rota"] for e in etiquetas}
    assert {"/bilhetes", "/bilhetes/{bilhete_id}"} <= rotas
    # O ID do bilhete também não entra nas etiquetas: só o modelo da rota
    for valores in etiquetas:
        assert f"/bilhetes/{bilhete['id']}" not in valores.values()
        for valor in valores.values():
            assert not any(sensivel in valor for sensivel in sensiveis)
