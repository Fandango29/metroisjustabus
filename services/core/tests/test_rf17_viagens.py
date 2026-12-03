"""RF-17: o staff cria viagens, muda-lhes o tipo de dia e as horas e desativa-as (A-15, A-17,
RNF-09, RNF-03).

Em memória (sem DATABASE_URL); a fixture rede_isolada dá a cada teste uma cópia própria dos
dados. O PostgreSQL está em tests/integracao/test_integracao_rf17_rf18.py.
"""

import pytest
from fastapi.testclient import TestClient

from app import dados
from app.main import app

cliente = TestClient(app)

# Quarta-feira longínqua, sem exceção no calendário (tipo de dia: util)
QUARTA = "2099-01-07"
HORAS = ["07:05", "07:15", "07:30"]


def _corpo(**campos):
    return {"id": "V9", "linha_id": "L1", "tipo_dia_id": "util", "horas": HORAS, **campos}


def _eventos():
    return [linha["conteudo"]["dados"] for linha in dados.OUTBOX]


def _criar(cabecalhos, **campos):
    return cliente.post("/viagens", json=_corpo(**campos), headers=cabecalhos)


def _horas_no_horario(viagem_id, data=QUARTA, linha="L1"):
    viagens = cliente.get(f"/linhas/{linha}/horario", params={"data": data}).json()["viagens"]
    return [
        [p["hora_prevista"] for p in v["passagens"]] for v in viagens if v["id"] == viagem_id
    ]


@pytest.mark.parametrize(
    "pedido",
    [
        lambda c: c.post("/viagens", json=_corpo()),
        lambda c: c.patch("/viagens/L1-U-0700", json={"horas": HORAS}),
        lambda c: c.post("/viagens/L1-U-0700/desativar"),
    ],
)
def test_rf17_viagens_sem_token_dao_401_e_sem_papel_403(pedido, emissor):
    assert pedido(cliente).status_code == 401
    sem_papel = pedido(TestClient(app, headers=emissor.cabecalhos(papeis=["passageiro"])))
    assert sem_papel.status_code == 403
    assert dados.OUTBOX == []


def test_rf17_viagem_criada_aparece_no_horario_e_na_viagem_com_as_horas_certas(staff):
    resposta = _criar(staff)
    assert resposta.status_code == 201
    assert resposta.json() == {
        "id": "V9",
        "linha_id": "L1",
        "tipo_dia_id": "util",
        "capacidade": 80,
        "ativa": True,
        "horas": HORAS,
    }
    assert _horas_no_horario("V9") == [HORAS]
    assert cliente.get("/viagens/V9", params={"data": QUARTA}).status_code == 200
    assert _eventos() == [
        {
            "acao": "viagem_criada",
            "viagem_id": "V9",
            "linha_id": "L1",
            "tipo_dia_id": "util",
            "data": None,
            "campos": ["horas", "linha_id", "tipo_dia_id"],
        }
    ]


def test_rf17_viagem_depois_da_meia_noite_e_do_dia_de_servico_anterior(staff):
    assert _criar(staff, horas=["23:50", "24:00", "24:30"]).status_code == 201
    # A passagem das 24:30 de quarta (00:30 de quinta) é da viagem da quarta (A-17)
    assert _horas_no_horario("V9") == [["23:50", "24:00", "24:30"]]
    detalhe = cliente.get("/viagens/V9", params={"data": QUARTA})
    assert detalhe.status_code == 200
    assert [p["hora_prevista"] for p in detalhe.json()["passagens"]][-1] == "24:30"
    # A viagem de dia útil não circula ao sábado
    assert cliente.get("/viagens/V9", params={"data": "2099-01-10"}).status_code == 404


@pytest.mark.parametrize(
    "campos",
    [
        {"horas": ["07:00", "07:10"]},  # menos horas do que paragens
        {"horas": ["07:00", "07:10", "07:20", "07:30"]},  # mais
        {"horas": ["07:30", "07:10", "07:00"]},  # a diminuir
        {"horas": ["07:00", "07:10", "48:00"]},  # depois de 47:59
        {"horas": ["07:00", "07:10", "07:60"]},  # minutos inválidos
        {"horas": ["7:00", "07:10", "07:20"]},  # formato
        {"horas": ["07:00", 710, "07:20"]},  # não é texto
        {"linha_id": "L7"},  # linha inexistente
        {"tipo_dia_id": "nao_existe"},  # tipo de dia inexistente
        {"id": "com espaço"},
        {"extra": 1},
    ],
)
def test_rf17_viagem_invalida_da_422_sem_escrever(campos, staff):
    resposta = _criar(staff, **campos)
    assert resposta.status_code == 422, resposta.text
    assert dados.OUTBOX == []
    assert all(v["id"] != "V9" for v in dados.VIAGENS)


def test_rf17_viagem_com_id_repetido_ou_em_linha_inativa_da_409(staff):
    assert _criar(staff).status_code == 201
    assert _criar(staff).status_code == 409
    cliente.post("/linhas/L2/desativar", headers=staff)
    antes = len(dados.OUTBOX)
    resposta = _criar(staff, id="V8", linha_id="L2")
    assert resposta.status_code == 409
    assert len(dados.OUTBOX) == antes


def test_rf17_alterar_horas_e_tipo_de_dia_gera_um_evento(staff):
    _criar(staff)
    resposta = cliente.patch(
        "/viagens/V9", json={"horas": ["08:00", "08:10", "08:20"], "tipo_dia_id": "sabado"},
        headers=staff,
    )
    assert resposta.status_code == 200
    assert resposta.json()["horas"] == ["08:00", "08:10", "08:20"]
    assert resposta.json()["linha_id"] == "L1"
    assert _horas_no_horario("V9") == []  # já não é dia útil
    assert _horas_no_horario("V9", data="2099-01-09") == []  # sexta, útil
    assert _horas_no_horario("V9", data="2099-01-10") == [["08:00", "08:10", "08:20"]]
    ultimo = _eventos()[-1]
    assert ultimo["acao"] == "viagem_alterada"
    assert ultimo["campos"] == ["horas", "tipo_dia_id"]
    assert len(_eventos()) == 2


def test_rf17_alterar_sem_diferencas_nao_gera_evento(staff):
    _criar(staff)
    corpo = {"horas": HORAS, "tipo_dia_id": "util"}
    resposta = cliente.patch("/viagens/V9", json=corpo, headers=staff)
    assert resposta.status_code == 200
    assert len(_eventos()) == 1


@pytest.mark.parametrize(
    "corpo",
    [
        {},
        {"linha_id": "L2"},  # a linha não muda
        {"horas": ["07:00", "07:10"]},
        {"horas": ["09:00", "08:00", "10:00"]},
        {"tipo_dia_id": "nao_existe"},
        {"horas": None},
    ],
)
def test_rf17_alterar_viagem_invalido_da_422_e_nao_muda_nada(corpo, staff):
    _criar(staff)
    resposta = cliente.patch("/viagens/V9", json=corpo, headers=staff)
    assert resposta.status_code == 422
    assert _horas_no_horario("V9") == [HORAS]
    assert len(_eventos()) == 1


def test_rf17_alterar_viagem_inexistente_da_404_e_desativada_ou_linha_inativa_da_409(staff):
    for viagem_id in ("nao_existe", "a b"):
        resposta = cliente.patch(f"/viagens/{viagem_id}", json={"horas": HORAS}, headers=staff)
        assert resposta.status_code == 404
    _criar(staff)
    cliente.post("/linhas/L1/desativar", headers=staff)
    antes = len(_eventos())
    horas_novas = {"horas": ["09:00", "09:10", "09:20"]}
    assert cliente.patch("/viagens/V9", json=horas_novas, headers=staff).status_code == 409
    assert len(_eventos()) == antes
    cliente.post("/viagens/V9/desativar", headers=staff)
    outro_dia = cliente.patch("/viagens/V9", json={"tipo_dia_id": "sabado"}, headers=staff)
    assert outro_dia.status_code == 409


def test_rf17_viagem_desativada_sai_das_consultas_mas_fica_nos_dados(staff):
    assert cliente.get("/viagens/L1-U-0700", params={"data": QUARTA}).status_code == 200
    resposta = cliente.post("/viagens/L1-U-0700/desativar", headers=staff)
    assert resposta.status_code == 200
    assert resposta.json()["ativa"] is False
    assert cliente.get("/viagens/L1-U-0700", params={"data": QUARTA}).status_code == 404
    assert _horas_no_horario("L1-U-0700") == []
    assert any(v["id"] == "L1-U-0700" and not v["ativa"] for v in dados.VIAGENS)
    assert _eventos()[-1]["acao"] == "viagem_desativada"


def test_rf17_desativar_de_novo_nao_gera_evento_e_inexistente_da_404(staff):
    cliente.post("/viagens/L1-U-0700/desativar", headers=staff)
    repetido = cliente.post("/viagens/L1-U-0700/desativar", headers=staff)
    assert repetido.status_code == 200
    assert len(_eventos()) == 1
    assert cliente.post("/viagens/nao_existe/desativar", headers=staff).status_code == 404


def test_rf17_sequencia_de_linha_com_viagem_nova_da_409(staff):
    _criar(staff)
    resposta = cliente.put("/linhas/L1/paragens", json={"paragens": ["P01", "P03"]}, headers=staff)
    assert resposta.status_code == 409
