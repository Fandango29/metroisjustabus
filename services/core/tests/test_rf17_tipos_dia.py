"""RF-17: o staff cria tipos de dia, muda-lhes o nome e define exceções do calendário (A-07,
RNF-09, RNF-03).

Em memória (sem DATABASE_URL); a fixture rede_isolada dá a cada teste uma cópia própria dos
dados. O PostgreSQL está em tests/integracao/test_integracao_rf17_rf18.py.
"""

import pytest
from fastapi.testclient import TestClient

from app import dados
from app.main import app

cliente = TestClient(app)

# Quarta-feira longínqua, sem exceção no calendário
QUARTA = "2099-01-07"


def _eventos():
    return [linha["conteudo"]["dados"] for linha in dados.OUTBOX]


def _tipo_do_dia(data):
    return cliente.get(f"/linhas/L1/horario?data={data}").json()["tipo_dia"]["id"]


@pytest.mark.parametrize(
    "pedido",
    [
        lambda c: c.post("/tipos-dia", json={"id": "x", "nome": "X"}),
        lambda c: c.patch("/tipos-dia/util", json={"nome": "X"}),
        lambda c: c.put(
            f"/calendario-excecoes/{QUARTA}", json={"tipo_dia_id": "util", "descricao": "d"}
        ),
    ],
)
def test_rf17_tipos_de_dia_sem_token_dao_401_e_sem_papel_403(pedido, emissor):
    assert pedido(cliente).status_code == 401
    cabecalhos = emissor.cabecalhos(papeis=["passageiro"])
    sem_papel = pedido(TestClient(app, headers=cabecalhos))
    assert sem_papel.status_code == 403
    assert dados.OUTBOX == []


def test_rf17_criar_tipo_de_dia_gera_um_evento_e_repetir_da_409(staff):
    resposta = cliente.post("/tipos-dia", json={"id": "verao", "nome": "Verão"}, headers=staff)
    assert resposta.status_code == 201
    assert resposta.json() == {"id": "verao", "nome": "Verão"}
    assert _eventos() == [
        {
            "acao": "tipo_dia_criado",
            "viagem_id": None,
            "linha_id": None,
            "tipo_dia_id": "verao",
            "data": None,
            "campos": ["nome"],
        }
    ]
    repetido = cliente.post("/tipos-dia", json={"id": "verao", "nome": "Outro"}, headers=staff)
    assert repetido.status_code == 409
    assert len(_eventos()) == 1


@pytest.mark.parametrize(
    "corpo",
    [
        {"id": "com espaço", "nome": "X"},
        {"id": "x" * 21, "nome": "X"},
        {"id": "x", "nome": ""},
        {"id": "x"},
        {"id": "x", "nome": "X", "extra": 1},
    ],
)
def test_rf17_criar_tipo_de_dia_invalido_da_422_sem_escrever(corpo, staff):
    assert cliente.post("/tipos-dia", json=corpo, headers=staff).status_code == 422
    assert dados.OUTBOX == []


def test_rf17_alterar_nome_do_tipo_de_dia_so_gera_evento_se_mudar(staff):
    mudou = cliente.patch("/tipos-dia/sabado", json={"nome": "Sábado novo"}, headers=staff)
    assert mudou.status_code == 200
    assert mudou.json() == {"id": "sabado", "nome": "Sábado novo"}
    igual = cliente.patch("/tipos-dia/sabado", json={"nome": "Sábado novo"}, headers=staff)
    assert igual.status_code == 200
    assert [e["acao"] for e in _eventos()] == ["tipo_dia_alterado"]
    for tipo_dia_id in ("nao_existe", "a b"):
        resposta = cliente.patch(f"/tipos-dia/{tipo_dia_id}", json={"nome": "X"}, headers=staff)
        assert resposta.status_code == 404


def test_rf17_excecao_nova_muda_o_tipo_de_dia_aplicado_nessa_data(staff):
    assert _tipo_do_dia(QUARTA) == "util"
    resposta = cliente.put(
        f"/calendario-excecoes/{QUARTA}",
        json={"tipo_dia_id": "domingo_feriado", "descricao": "Feriado novo"},
        headers=staff,
    )
    assert resposta.status_code == 200
    assert resposta.json() == {
        "data": QUARTA,
        "tipo_dia_id": "domingo_feriado",
        "descricao": "Feriado novo",
    }
    assert _tipo_do_dia(QUARTA) == "domingo_feriado"
    assert _eventos() == [
        {
            "acao": "excecao_definida",
            "viagem_id": None,
            "linha_id": None,
            "tipo_dia_id": "domingo_feriado",
            "data": QUARTA,
            "campos": ["descricao", "tipo_dia_id"],
        }
    ]


def test_rf17_excecao_repetida_nao_gera_evento_e_substituir_corrige(staff):
    url = f"/calendario-excecoes/{QUARTA}"
    corpo = {"tipo_dia_id": "sabado", "descricao": "Dia especial"}
    assert cliente.put(url, json=corpo, headers=staff).status_code == 200
    assert cliente.put(url, json=corpo, headers=staff).status_code == 200
    assert len(_eventos()) == 1
    cliente.put(url, json={"tipo_dia_id": "util", "descricao": "Dia especial"}, headers=staff)
    assert _tipo_do_dia(QUARTA) == "util"
    assert _eventos()[-1]["campos"] == ["tipo_dia_id"]


@pytest.mark.parametrize(
    "data, corpo",
    [
        (QUARTA, {"tipo_dia_id": "nao_existe", "descricao": "d"}),
        (QUARTA, {"tipo_dia_id": "util", "descricao": ""}),
        (QUARTA, {"tipo_dia_id": "util"}),
        ("2099-02-30", {"tipo_dia_id": "util", "descricao": "d"}),
        ("amanha", {"tipo_dia_id": "util", "descricao": "d"}),
    ],
)
def test_rf17_excecao_invalida_da_422_sem_escrever(data, corpo, staff):
    resposta = cliente.put(f"/calendario-excecoes/{data}", json=corpo, headers=staff)
    assert resposta.status_code == 422
    assert dados.OUTBOX == []
    assert "nao_existe" not in resposta.text
