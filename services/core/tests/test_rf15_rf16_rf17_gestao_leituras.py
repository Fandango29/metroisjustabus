"""RF-15, RF-16, RF-17: as leituras do staff para a gestão da rede (RNF-09).

Em memória (sem DATABASE_URL). Incluem o que está desativado, ao contrário das consultas
públicas. Na base: tests/integracao/test_integracao_rf15_rf16_rf17_leituras.py.
"""

import pytest
from fastapi.testclient import TestClient

from app import dados
from app.main import app

cliente = TestClient(app)

LEITURAS = ["/gestao/paragens", "/gestao/tipos-dia", "/gestao/viagens?linha_id=L1"]


@pytest.mark.parametrize("caminho", LEITURAS)
def test_rf15_rf16_rf17_leituras_sem_token_dao_401_e_sem_papel_403(caminho, emissor):
    assert cliente.get(caminho).status_code == 401
    for papeis in (["passageiro"], ["administrador"]):
        resposta = cliente.get(caminho, headers=emissor.cabecalhos(papeis=papeis))
        assert resposta.status_code == 403


def test_rf15_lista_todas_as_paragens_tambem_as_inativas(staff):
    cliente.post("/paragens", json={"id": "PX", "nome": "Nova"}, headers=staff)
    cliente.post("/paragens/PX/desativar", headers=staff)

    resposta = cliente.get("/gestao/paragens", headers=staff)

    assert resposta.status_code == 200
    paragens = resposta.json()
    assert [p["id"] for p in paragens] == sorted(p["id"] for p in dados.PARAGENS)
    assert {"id": "PX", "nome": "Nova", "ativa": False} in paragens
    primeira = dados.PARAGENS[0]
    assert {"id": primeira["id"], "nome": primeira["nome"], "ativa": True} in paragens
    assert all(set(p) == {"id", "nome", "ativa"} for p in paragens)


def test_rf17_lista_os_tipos_de_dia_e_as_excecoes_do_calendario(staff):
    cliente.post("/tipos-dia", json={"id": "verao", "nome": "Verão"}, headers=staff)
    cliente.put(
        "/calendario-excecoes/2099-07-01",
        json={"tipo_dia_id": "verao", "descricao": "Início do verão"},
        headers=staff,
    )

    resposta = cliente.get("/gestao/tipos-dia", headers=staff)

    assert resposta.status_code == 200
    corpo = resposta.json()
    assert [t["id"] for t in corpo["tipos_dia"]] == ["domingo_feriado", "sabado", "util", "verao"]
    assert {"id": "verao", "nome": "Verão"} in corpo["tipos_dia"]
    datas = [e["data"] for e in corpo["excecoes"]]
    assert datas == sorted(datas)
    assert {
        "data": "2026-12-25",
        "tipo_dia_id": "domingo_feriado",
        "descricao": "Natal",
    } in corpo["excecoes"]
    assert corpo["excecoes"][-1] == {
        "data": "2099-07-01",
        "tipo_dia_id": "verao",
        "descricao": "Início do verão",
    }


def test_rf17_lista_as_viagens_da_linha_ativas_e_inativas_de_todos_os_tipos_de_dia(staff):
    ativas = cliente.get("/gestao/viagens?linha_id=L1", headers=staff).json()
    cliente.post(
        "/viagens",
        json={
            "id": "VX",
            "linha_id": "L1",
            "tipo_dia_id": "sabado",
            "horas": ["23:50", "24:10", "47:59"],
            "capacidade": 40,
        },
        headers=staff,
    )
    cliente.post(f"/viagens/{ativas[0]['id']}/desativar", headers=staff)

    resposta = cliente.get("/gestao/viagens?linha_id=L1", headers=staff)

    assert resposta.status_code == 200
    viagens = resposta.json()
    assert len(viagens) == len(ativas) + 1
    assert {v["tipo_dia_id"] for v in viagens} >= {"util", "sabado"}
    assert any(not v["ativa"] for v in viagens)
    nova = next(v for v in viagens if v["id"] == "VX")
    assert nova == {
        "id": "VX",
        "linha_id": "L1",
        "tipo_dia_id": "sabado",
        "capacidade": 40,
        "ativa": True,
        "horas": ["23:50", "24:10", "47:59"],
    }
    assert all(v["linha_id"] == "L1" and len(v["horas"]) == len(nova["horas"]) for v in viagens)
    partidas = [v["horas"][0] for v in viagens]
    assert partidas == sorted(partidas)  # pela partida (comparação de "HH:MM")


def test_rf17_viagens_de_uma_linha_desativada_continuam_na_lista(staff):
    cliente.post("/linhas/L2/desativar", headers=staff)
    resposta = cliente.get("/gestao/viagens?linha_id=L2", headers=staff)
    assert resposta.status_code == 200
    assert all(v["linha_id"] == "L2" for v in resposta.json())


@pytest.mark.parametrize(
    ("caminho", "estado"),
    [
        ("/gestao/viagens", 422),
        ("/gestao/viagens?linha_id=", 422),
        ("/gestao/viagens?linha_id=a%20b", 422),
        ("/gestao/viagens?linha_id=NAOEXISTE", 404),
    ],
)
def test_rf17_viagens_sem_linha_valida_ou_inexistente(caminho, estado, staff):
    assert cliente.get(caminho, headers=staff).status_code == estado
