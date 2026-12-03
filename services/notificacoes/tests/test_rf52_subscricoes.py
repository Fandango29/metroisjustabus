"""RF-52, RF-53: subscrever, listar e remover subscrições (em memória, sem base de dados)."""

import pytest
from fastapi.testclient import TestClient

from app import dados, subscricoes
from app.main import app

cliente = TestClient(app)


def _subscrever(cabecalhos, tipo="linha", alvo_id="L1"):
    return cliente.post("/subscricoes", json={"tipo": tipo, "alvo_id": alvo_id}, headers=cabecalhos)


# Segurança (RNF-09)


def test_rf52_subscrever_sem_token_da_401(jwks):
    assert cliente.post("/subscricoes", json={"tipo": "linha", "alvo_id": "L1"}).status_code == 401


def test_rf53_listar_sem_token_da_401(jwks):
    assert cliente.get("/subscricoes").status_code == 401


def test_rf53_remover_sem_token_da_401(jwks):
    assert cliente.delete("/subscricoes/1").status_code == 401


def test_rf52_staff_sem_papel_passageiro_da_403(so_staff):
    assert _subscrever(so_staff).status_code == 403
    assert cliente.get("/subscricoes", headers=so_staff).status_code == 403
    assert cliente.delete("/subscricoes/1", headers=so_staff).status_code == 403


# RF-52


@pytest.mark.parametrize(
    ("tipo", "alvo_id"), [("linha", "L1"), ("paragem", "P-01"), ("viagem", "V_" + "9" * 18)]
)
def test_rf52_subscrever_cria_com_201(passageiro, tipo, alvo_id):
    resposta = _subscrever(passageiro, tipo, alvo_id)
    assert resposta.status_code == 201
    corpo = resposta.json()
    assert (corpo["tipo"], corpo["alvo_id"], corpo["ativa"]) == (tipo, alvo_id, True)
    assert "passageiro_id" not in corpo


def test_rf52_identidade_vem_do_token_e_nao_do_pedido(passageiro):
    resposta = cliente.post(
        "/subscricoes",
        json={"tipo": "linha", "alvo_id": "L1", "passageiro_id": "outro"},
        headers=passageiro,
    )
    assert resposta.status_code == 422
    _subscrever(passageiro)
    assert [s["passageiro_id"] for s in dados.SUBSCRICOES] == [
        "aaaaaaaa-0000-4000-8000-000000000001"
    ]


def test_rf52_subscrever_duas_vezes_devolve_a_existente_com_200(passageiro):
    primeira = _subscrever(passageiro)
    segunda = _subscrever(passageiro)
    assert (primeira.status_code, segunda.status_code) == (201, 200)
    assert segunda.json() == primeira.json()
    assert len(dados.SUBSCRICOES) == 1


def test_rf52_mesmo_alvo_em_passageiros_diferentes_nao_e_duplicado(passageiro, outro_passageiro):
    assert _subscrever(passageiro).status_code == 201
    assert _subscrever(outro_passageiro).status_code == 201
    assert len(dados.SUBSCRICOES) == 2


@pytest.mark.parametrize(
    "corpo",
    [
        {},
        {"tipo": "linha"},
        {"alvo_id": "L1"},
        {"tipo": "autocarro", "alvo_id": "L1"},
        {"tipo": 1, "alvo_id": "L1"},
        {"tipo": "linha", "alvo_id": 1},
        {"tipo": "linha", "alvo_id": ""},
        {"tipo": "linha", "alvo_id": "L" * 11},  # linhas até 10 caracteres
        {"tipo": "paragem", "alvo_id": "P 1"},
        {"tipo": "viagem", "alvo_id": "V" * 21},  # viagens até 20 caracteres
        {"tipo": "linha", "alvo_id": "L1; DROP"},
        [],
    ],
)
def test_rf52_corpo_invalido_da_422_sem_repetir_o_valor(passageiro, corpo):
    resposta = cliente.post("/subscricoes", json=corpo, headers=passageiro)
    assert resposta.status_code == 422
    assert "DROP" not in resposta.text
    assert dados.SUBSCRICOES == []


def test_rf52_corpo_que_nao_e_json_da_422(passageiro):
    resposta = cliente.post(
        "/subscricoes", content=b"{nao json", headers={**passageiro, "Content-Type": "text/plain"}
    )
    assert resposta.status_code == 422


def test_rf52_viagem_aceita_ids_ate_20_caracteres(passageiro):
    assert _subscrever(passageiro, "viagem", "V" * 20).status_code == 201


def test_rf52_limite_de_100_subscricoes_por_passageiro(passageiro, outro_passageiro):
    for numero in range(subscricoes.MAX_SUBSCRICOES):
        assert _subscrever(passageiro, "linha", f"L{numero}").status_code == 201
    acima = _subscrever(passageiro, "linha", "EXTRA")
    assert acima.status_code == 422
    # Repetir uma que já existe continua a dar 200, e outro passageiro não é afetado
    assert _subscrever(passageiro, "linha", "L0").status_code == 200
    assert _subscrever(outro_passageiro, "linha", "EXTRA").status_code == 201


# RF-53


def test_rf53_listar_so_devolve_as_proprias(passageiro, outro_passageiro):
    _subscrever(passageiro, "linha", "L1")
    _subscrever(passageiro, "paragem", "P1")
    _subscrever(outro_passageiro, "linha", "L9")
    resposta = cliente.get("/subscricoes", headers=passageiro)
    assert resposta.status_code == 200
    assert [(s["tipo"], s["alvo_id"]) for s in resposta.json()] == [
        ("paragem", "P1"),
        ("linha", "L1"),
    ]


def test_rf53_listar_sem_subscricoes_da_lista_vazia(passageiro):
    assert cliente.get("/subscricoes", headers=passageiro).json() == []


def test_rf53_remover_apaga_a_subscricao_com_204(passageiro):
    identificador = _subscrever(passageiro).json()["id"]
    resposta = cliente.delete(f"/subscricoes/{identificador}", headers=passageiro)
    assert resposta.status_code == 204
    assert resposta.content == b""
    assert cliente.get("/subscricoes", headers=passageiro).json() == []
    # Pode voltar a subscrever
    assert _subscrever(passageiro).status_code == 201


def test_rf53_remover_subscricao_de_outro_da_404_e_nao_a_apaga(passageiro, outro_passageiro):
    identificador = _subscrever(passageiro).json()["id"]
    resposta = cliente.delete(f"/subscricoes/{identificador}", headers=outro_passageiro)
    assert resposta.status_code == 404
    inexistente = cliente.delete("/subscricoes/999999", headers=outro_passageiro)
    assert resposta.json() == inexistente.json()  # não revela que existe
    assert len(cliente.get("/subscricoes", headers=passageiro).json()) == 1


@pytest.mark.parametrize("identificador", ["0", "abc", "-1", "1.5", "99999999999", "2147483648"])
def test_rf53_remover_com_id_invalido_da_404(passageiro, identificador):
    assert cliente.delete(f"/subscricoes/{identificador}", headers=passageiro).status_code == 404


def test_rf53_remover_duas_vezes_da_404_na_segunda(passageiro):
    identificador = _subscrever(passageiro).json()["id"]
    assert cliente.delete(f"/subscricoes/{identificador}", headers=passageiro).status_code == 204
    assert cliente.delete(f"/subscricoes/{identificador}", headers=passageiro).status_code == 404
