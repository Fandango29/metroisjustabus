"""RF-41, RF-42, RF-44: a lotação das viagens a partir do BilheteValidado.

Em memória (sem DATABASE_URL) e sem RabbitMQ: o consumidor é exercitado pelo `tratar`, com um
canal falso. O PostgreSQL e o RabbitMQ reais estão em tests/integracao/test_integracao_lotacao.py.
"""

import json
import uuid
from datetime import UTC, date, datetime

import pytest
from fastapi.testclient import TestClient

from app import dados, envelope, lotacao, repositorio
from app.main import app

cliente = TestClient(app)
VIAGEM = "L1-U-0700"
DIA = date(2099, 1, 7)
DIA_TEXTO = DIA.isoformat()


def _evento(viagem_id=VIAGEM, data_servico=DIA_TEXTO, **alteracoes):
    evento = envelope.novo(
        "bilhetes",
        "BilheteValidado",
        datetime(2099, 1, 7, 7, 5, tzinfo=UTC),
        {
            "validacao_id": str(uuid.uuid4()),
            "tipo_bilhete_id": "SIMPLES",
            "linha_id": "L1",
            "viagem_id": viagem_id,
            "data_servico": data_servico,
            "paragem_id": "P1",
            "validado_em": "2099-01-07T07:05:00Z",
        },
    )
    evento.update(alteracoes)
    return evento


def _corpo(evento) -> bytes:
    return json.dumps(evento).encode()


class CanalFalso:
    """Regista os acks; `ordem` junta os acks e as contagens pela ordem em que aconteceram."""

    def __init__(self, ordem):
        self.confirmadas = []
        self.ordem = ordem

    def basic_ack(self, tag):
        self.confirmadas.append(tag)
        self.ordem.append(("ack", tag))


@pytest.fixture
def ordem():
    return []


@pytest.fixture
def canal(ordem):
    return CanalFalso(ordem)


@pytest.fixture
def consumidor():
    return lotacao.Consumidor("amqp://sem-uso")


def _ocupacao(cabecalhos, viagem=VIAGEM, data=DIA_TEXTO):
    return cliente.get(f"/viagens/{viagem}/ocupacao", params={"data": data}, headers=cabecalhos)


# ---- RF-41: cada validação nova aumenta a ocupação ----


def test_rf41_cada_validacao_aceite_aumenta_a_ocupacao_da_viagem_nesse_dia(
    consumidor, canal, staff
):
    for tag in (1, 2, 3):
        consumidor.tratar(canal, tag, _corpo(_evento()))
    consumidor.tratar(canal, 4, _corpo(_evento(data_servico="2099-01-08")))
    assert _ocupacao(staff).json()["ocupacao"] == 3
    assert _ocupacao(staff, data="2099-01-08").json()["ocupacao"] == 1
    assert canal.confirmadas == [1, 2, 3, 4]


def test_rf41_so_confirma_a_mensagem_depois_de_a_contagem_terminar(monkeypatch, ordem, canal):
    original = repositorio.contar_validacao

    def contar(*args):
        resultado = original(*args)
        ordem.append(("commit", None))
        return resultado

    monkeypatch.setattr(repositorio, "contar_validacao", contar)
    lotacao.Consumidor("amqp://sem-uso").tratar(canal, 7, _corpo(_evento()))
    assert ordem == [("commit", None), ("ack", 7)]


def test_rf41_se_a_contagem_falhar_a_mensagem_nao_e_confirmada(canal):
    def falhar(*_args):
        raise RuntimeError("base em baixo")

    consumidor = lotacao.Consumidor("amqp://sem-uso", contar=falhar)
    with pytest.raises(RuntimeError):
        consumidor.tratar(canal, 1, _corpo(_evento()))
    assert canal.confirmadas == []


def test_rf41_viagem_desconhecida_e_ignorada_mas_o_evento_conta_como_processado(
    consumidor, canal, caplog
):
    evento = _evento(viagem_id="NAO-EXISTE")
    with caplog.at_level("WARNING"):
        consumidor.tratar(canal, 1, _corpo(evento))
    assert canal.confirmadas == [1]
    assert dados.OCUPACAO == {}
    assert evento["id_evento"] in dados.EVENTOS_PROCESSADOS
    assert any("desconhecida" in registo.getMessage() for registo in caplog.records)


# ---- RF-44: eventos repetidos não alteram a ocupação ----


def test_rf44_evento_repetido_com_o_mesmo_id_evento_nao_conta_duas_vezes(
    consumidor, canal, staff
):
    corpo = _corpo(_evento())
    consumidor.tratar(canal, 1, corpo)
    consumidor.tratar(canal, 2, corpo)
    consumidor.tratar(canal, 3, corpo)
    assert _ocupacao(staff).json()["ocupacao"] == 1
    assert canal.confirmadas == [1, 2, 3]  # as repetições também se confirmam


def test_rf44_eventos_diferentes_da_mesma_validacao_nao_se_confundem_com_repetidos(
    consumidor, canal, staff
):
    consumidor.tratar(canal, 1, _corpo(_evento()))
    consumidor.tratar(canal, 2, _corpo(_evento()))
    assert _ocupacao(staff).json()["ocupacao"] == 2


# ---- Mensagens que não se sabem contar: aviso e ack, sem ciclo ----


@pytest.mark.parametrize(
    "corpo",
    [
        b"isto nao e json",
        b"\xff\xfe",
        b"[1, 2]",
        b"null",
        _corpo({}),
        _corpo(_evento(versao=2)),
        _corpo(_evento(versao=True)),
        _corpo(_evento(versao="1")),
        _corpo(_evento(tipo="BilheteEmitido")),
        _corpo(_evento(id_evento="nao-e-uuid")),
        _corpo(_evento(id_evento=7)),
        _corpo(_evento(dados=None)),
        _corpo(_evento(viagem_id="com espaço")),
        _corpo(_evento(viagem_id=None)),
        _corpo(_evento(data_servico="2099-02-30")),
        _corpo(_evento(data_servico="07/01/2099")),
    ],
)
def test_rf41_mensagem_malformada_ou_de_versao_desconhecida_avisa_e_confirma(
    corpo, consumidor, canal, caplog
):
    with caplog.at_level("WARNING"):
        consumidor.tratar(canal, 1, corpo)
    assert canal.confirmadas == [1]
    assert dados.OCUPACAO == {}
    assert dados.EVENTOS_PROCESSADOS == set()
    avisos = [r for r in caplog.records if r.levelname == "WARNING"]
    assert len(avisos) == 1
    assert "com espaço" not in avisos[0].getMessage() + json.dumps(
        getattr(avisos[0], "dados", {}), ensure_ascii=False
    )


# ---- Espera entre tentativas ----


def test_rf41_espera_do_consumidor_cresce_ate_ao_limite():
    consumidor = lotacao.Consumidor("amqp://sem-uso", aleatorio=lambda: 0.0)
    esperas = []
    for falhas in (1, 2, 3, 4, 7, 20):
        consumidor.falhas = falhas
        esperas.append(consumidor._espera_depois_de_falhar())
    assert esperas == [1.0, 2.0, 4.0, 8.0, 60.0, 60.0]


def test_rf41_sem_base_ou_sem_broker_o_consumidor_nao_arranca(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("RABBITMQ_URL", raising=False)
    assert lotacao.arrancar() is None
    monkeypatch.setenv("DATABASE_URL", "postgresql://nao-usado")
    assert lotacao.arrancar() is None


# ---- RF-42: consulta só para o staff ----


def test_rf42_ocupacao_sem_token_da_401_e_sem_o_papel_staff_403(emissor):
    caminho = f"/viagens/{VIAGEM}/ocupacao"
    assert cliente.get(caminho).status_code == 401
    for papeis in (["passageiro"], ["administrador"], ["validador"]):
        resposta = cliente.get(caminho, headers=emissor.cabecalhos(papeis=papeis))
        assert resposta.status_code == 403


def test_rf42_viagem_sem_validacoes_tem_ocupacao_zero_e_tudo_disponivel(staff):
    resposta = _ocupacao(staff)
    assert resposta.status_code == 200
    assert resposta.json() == {
        "viagem_id": VIAGEM,
        "data": DIA.isoformat(),
        "capacidade": 80,
        "ocupacao": 0,
        "disponivel": 80,
        "percentagem": 0.0,
    }


def test_rf42_ocupacao_mostra_capacidade_disponivel_e_percentagem(consumidor, canal, staff):
    cliente.patch(f"/viagens/{VIAGEM}", json={"capacidade": 4}, headers=staff)
    consumidor.tratar(canal, 1, _corpo(_evento()))
    assert _ocupacao(staff).json() == {
        "viagem_id": VIAGEM,
        "data": DIA.isoformat(),
        "capacidade": 4,
        "ocupacao": 1,
        "disponivel": 3,
        "percentagem": 25.0,
    }


def test_rf42_disponivel_nunca_e_negativo_com_mais_validacoes_do_que_lugares(
    consumidor, canal, staff
):
    cliente.patch(f"/viagens/{VIAGEM}", json={"capacidade": 2}, headers=staff)
    for tag in range(3):
        consumidor.tratar(canal, tag, _corpo(_evento()))
    resposta = _ocupacao(staff).json()
    assert resposta["ocupacao"] == 3
    assert resposta["disponivel"] == 0
    assert resposta["percentagem"] == 150.0


def test_rf42_sem_data_usa_a_data_de_hoje(monkeypatch, consumidor, canal, staff):
    monkeypatch.setattr("app.main._hoje", lambda: DIA)
    consumidor.tratar(canal, 1, _corpo(_evento()))
    resposta = cliente.get(f"/viagens/{VIAGEM}/ocupacao", headers=staff)
    assert resposta.status_code == 200
    assert resposta.json()["data"] == DIA.isoformat()
    assert resposta.json()["ocupacao"] == 1


def test_rf42_viagem_inexistente_ou_com_id_invalido_da_404(staff):
    assert _ocupacao(staff, viagem="NAO-EXISTE").status_code == 404
    assert _ocupacao(staff, viagem="id%20invalido").status_code == 404


@pytest.mark.parametrize("data", ["2099-02-30", "ontem", "07-01-2099", ""])
def test_rf42_data_invalida_da_422(data, staff):
    resposta = _ocupacao(staff, data=data)
    assert resposta.status_code == 422
    assert data not in resposta.json()["detail"] or data == ""


def test_rf42_viagem_desativada_continua_a_consultar_se(consumidor, canal, staff):
    consumidor.tratar(canal, 1, _corpo(_evento()))
    cliente.post(f"/viagens/{VIAGEM}/desativar", headers=staff)
    assert _ocupacao(staff).json()["ocupacao"] == 1
