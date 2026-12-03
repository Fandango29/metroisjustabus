"""RF-40: o staff define a capacidade de cada viagem (1 a 2000) ao criá-la e ao alterá-la.

Em memória (sem DATABASE_URL). O acesso sem token e sem o papel staff das escritas das viagens
está em test_rf17_viagens.py (as mesmas rotas).
"""

import pytest
from fastapi.testclient import TestClient

from app import dados
from app.main import app

cliente = TestClient(app)
HORAS = ["07:05", "07:15", "07:30"]


def _criar(cabecalhos, **campos):
    corpo = {"id": "V9", "linha_id": "L1", "tipo_dia_id": "util", "horas": HORAS, **campos}
    return cliente.post("/viagens", json=corpo, headers=cabecalhos)


def _eventos():
    return [linha["conteudo"]["dados"] for linha in dados.OUTBOX]


def test_rf40_viagem_criada_com_capacidade_guarda_e_devolve_a_capacidade(staff):
    resposta = _criar(staff, capacidade=45)
    assert resposta.status_code == 201
    assert resposta.json()["capacidade"] == 45
    assert next(v for v in dados.VIAGENS if v["id"] == "V9")["capacidade"] == 45
    assert _eventos()[-1]["campos"] == ["capacidade", "horas", "linha_id", "tipo_dia_id"]


def test_rf40_viagem_criada_sem_capacidade_fica_com_a_por_omissao(staff):
    assert _criar(staff).json()["capacidade"] == 80


@pytest.mark.parametrize("valor", [1, 2000])
def test_rf40_limites_da_capacidade_sao_aceites(valor, staff):
    assert _criar(staff, capacidade=valor).status_code == 201


@pytest.mark.parametrize("valor", [0, -5, 2001, "40", 40.5, True, None, [40]])
def test_rf40_capacidade_invalida_da_422_sem_escrever(valor, staff):
    resposta = _criar(staff, capacidade=valor)
    assert resposta.status_code == 422
    assert dados.OUTBOX == []
    assert all(v["id"] != "V9" for v in dados.VIAGENS)
    assert "capacidade" in resposta.json()["detail"]


def test_rf40_patch_so_com_capacidade_gera_horario_alterado_com_esse_campo(staff):
    resposta = cliente.patch("/viagens/L1-U-0700", json={"capacidade": 30}, headers=staff)
    assert resposta.status_code == 200
    assert resposta.json()["capacidade"] == 30
    assert resposta.json()["horas"] == ["07:00", "07:10", "07:25"]  # as horas não mudam
    [evento] = _eventos()
    assert evento["acao"] == "viagem_alterada"
    assert evento["campos"] == ["capacidade"]
    assert evento["viagem_id"] == "L1-U-0700"


def test_rf40_patch_com_a_mesma_capacidade_nao_gera_evento(staff):
    resposta = cliente.patch("/viagens/L1-U-0700", json={"capacidade": 80}, headers=staff)
    assert resposta.status_code == 200
    assert dados.OUTBOX == []


@pytest.mark.parametrize("valor", [0, 2001, "10", 1.5, False, None])
def test_rf40_patch_com_capacidade_invalida_da_422(valor, staff):
    resposta = cliente.patch("/viagens/L1-U-0700", json={"capacidade": valor}, headers=staff)
    assert resposta.status_code == 422
    assert dados.OUTBOX == []
    assert next(v for v in dados.VIAGENS if v["id"] == "L1-U-0700")["capacidade"] == 80


def test_rf40_patch_de_viagem_desativada_da_409_e_inexistente_404(staff):
    cliente.post("/viagens/L1-U-0700/desativar", headers=staff)
    antes = len(dados.OUTBOX)
    pedido = {"capacidade": 5}
    assert cliente.patch("/viagens/L1-U-0700", json=pedido, headers=staff).status_code == 409
    assert cliente.patch("/viagens/NAO", json=pedido, headers=staff).status_code == 404
    assert len(dados.OUTBOX) == antes
