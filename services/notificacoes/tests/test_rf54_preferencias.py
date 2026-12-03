"""RF-54: preferências de notificação (em memória, sem base de dados)."""

import pytest
from fastapi.testclient import TestClient

from app.main import app

cliente = TestClient(app)
POR_OMISSAO = {"canais": ["app"], "tipos_evento": ["perturbacao", "horario", "rede"]}


def test_rf54_sem_token_da_401(jwks):
    assert cliente.get("/preferencias").status_code == 401
    assert cliente.put("/preferencias", json=POR_OMISSAO).status_code == 401


def test_rf54_sem_papel_passageiro_da_403(so_staff):
    assert cliente.get("/preferencias", headers=so_staff).status_code == 403
    assert cliente.put("/preferencias", json=POR_OMISSAO, headers=so_staff).status_code == 403


def test_rf54_sem_registo_devolve_os_valores_por_omissao(passageiro):
    resposta = cliente.get("/preferencias", headers=passageiro)
    assert resposta.status_code == 200
    assert resposta.json() == POR_OMISSAO


def test_rf54_definir_e_ler_as_preferencias(passageiro):
    novas = {"canais": ["app", "email"], "tipos_evento": ["perturbacao"]}
    resposta = cliente.put("/preferencias", json=novas, headers=passageiro)
    assert resposta.status_code == 200
    assert resposta.json() == novas
    assert cliente.get("/preferencias", headers=passageiro).json() == novas


def test_rf54_definir_outra_vez_substitui(passageiro):
    cliente.put(
        "/preferencias",
        json={"canais": ["email"], "tipos_evento": ["rede"]},
        headers=passageiro,
    )
    cliente.put("/preferencias", json=POR_OMISSAO, headers=passageiro)
    assert cliente.get("/preferencias", headers=passageiro).json() == POR_OMISSAO


def test_rf54_repeticoes_e_ordem_sao_normalizadas(passageiro):
    resposta = cliente.put(
        "/preferencias",
        json={"canais": ["email", "app", "email"], "tipos_evento": ["rede", "horario"]},
        headers=passageiro,
    )
    assert resposta.json() == {"canais": ["app", "email"], "tipos_evento": ["horario", "rede"]}


def test_rf54_cada_passageiro_so_ve_as_suas(passageiro, outro_passageiro):
    cliente.put(
        "/preferencias",
        json={"canais": ["email"], "tipos_evento": ["rede"]},
        headers=passageiro,
    )
    assert cliente.get("/preferencias", headers=outro_passageiro).json() == POR_OMISSAO


@pytest.mark.parametrize(
    "corpo",
    [
        {},
        {"canais": ["app"]},
        {"tipos_evento": ["rede"]},
        {"canais": [], "tipos_evento": ["rede"]},
        {"canais": ["app"], "tipos_evento": []},
        {"canais": ["sms"], "tipos_evento": ["rede"]},
        {"canais": ["app"], "tipos_evento": ["bilhete"]},
        {"canais": "app", "tipos_evento": ["rede"]},
        {"canais": [1], "tipos_evento": ["rede"]},
        {"canais": ["app"], "tipos_evento": ["rede"], "extra": 1},
        [],
    ],
)
def test_rf54_valores_invalidos_dao_422_e_nao_guardam(passageiro, corpo):
    assert cliente.put("/preferencias", json=corpo, headers=passageiro).status_code == 422
    assert cliente.get("/preferencias", headers=passageiro).json() == POR_OMISSAO
