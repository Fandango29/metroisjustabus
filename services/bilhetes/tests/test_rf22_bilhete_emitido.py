"""RF-22, RNF-04: cada compra nova deixa o evento BilheteEmitido no outbox (#59).

Em memória (sem DATABASE_URL), com o outbox em dados.OUTBOX (fixture autouse do conftest). A
transação real (commit e rollback numa base) está em
tests/integracao/test_integracao_rf22_outbox.py, e a publicação no RabbitMQ em
tests/integracao/test_integracao_rabbitmq.py. O relay em si está em tests/test_relay.py
(partilhado com o Core).
"""

import json
import re
import uuid
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from app import dados, envelope, eventos, pagamento, repositorio
from app.main import app
from app.observabilidade import CABECALHO
from tests.conftest import SUB_PASSAGEIRO

cliente = TestClient(app)

CHAVE = "chave-rf22-evento-0001"
_FORMATO_Z = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z")


@pytest.fixture(autouse=True)
def sem_base_de_dados(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv(pagamento.VARIAVEL_FALHA, raising=False)


def _comprar(cabecalhos, corpo=None, chave=CHAVE):
    cabecalhos = {**cabecalhos, "Idempotency-Key": chave}
    corpo = {"tipo_id": "SIMPLES"} if corpo is None else corpo
    return cliente.post("/bilhetes", json=corpo, headers=cabecalhos)


def test_rf22_compra_nova_escreve_exatamente_um_bilhete_emitido(passageiro, relogio):
    resposta = _comprar(passageiro, {"tipo_id": "DEZ_VIAGENS"})
    assert resposta.status_code == 201, resposta.text
    bilhete = resposta.json()
    [linha] = dados.OUTBOX
    evento = linha["conteudo"]
    assert linha["tipo"] == "BilheteEmitido"
    assert linha["publicado_em"] is None
    assert linha["evento_id"] == evento["id_evento"]
    assert set(evento) == {
        "id_evento",
        "tipo",
        "versao",
        "ocorrido_em",
        "origem",
        "correlation_id",
        "dados",
    }
    assert uuid.UUID(evento["id_evento"]).version == 4
    assert evento["tipo"] == "BilheteEmitido"
    assert evento["versao"] == 1
    assert evento["origem"] == "bilhetes"
    # O comprado_em (09:00 de 1 de dezembro em Lisboa, inverno) em UTC com Z
    assert _FORMATO_Z.fullmatch(evento["ocorrido_em"])
    assert evento["ocorrido_em"] == envelope.instante_utc(relogio.agora) == "2026-12-01T09:00:00Z"
    assert evento["dados"] == {
        "bilhete_id": bilhete["id"],
        "tipo_bilhete_id": "DEZ_VIAGENS",
        "preco_pago_centimos": 1200,
    }


def test_rf22_cada_compra_nova_tem_o_seu_evento(passageiro):
    for numero in range(3):
        assert _comprar(passageiro, chave=f"chave-{numero}").status_code == 201
    ids = [linha["evento_id"] for linha in dados.OUTBOX]
    assert len(set(ids)) == len(ids) == 3
    bilhetes = [linha["conteudo"]["dados"]["bilhete_id"] for linha in dados.OUTBOX]
    assert bilhetes == [1, 2, 3]


def test_rf22_correlation_id_do_pedido_passa_para_o_evento(passageiro):
    resposta = cliente.post(
        "/bilhetes",
        json={"tipo_id": "SIMPLES"},
        headers={**passageiro, "Idempotency-Key": CHAVE, CABECALHO: "pedido-de-compra-rf22"},
    )
    assert resposta.status_code == 201
    assert resposta.headers[CABECALHO] == "pedido-de-compra-rf22"
    assert dados.OUTBOX[0]["conteudo"]["correlation_id"] == "pedido-de-compra-rf22"


def test_rf22_sem_pedido_o_evento_leva_um_correlation_id_novo():
    repositorio.comprar_bilhete(SUB_PASSAGEIRO, "chave-a", "SIMPLES")
    repositorio.comprar_bilhete(SUB_PASSAGEIRO, "chave-b", "SIMPLES")
    ids = [linha["conteudo"]["correlation_id"] for linha in dados.OUTBOX]
    assert all(uuid.UUID(valor) for valor in ids)
    assert ids[0] != ids[1]


def test_rf22_routing_key_bilhetes_bilhete_emitido():
    """O relay (cópia partilhada) publica com eventos.ROUTING_KEYS: estes são os valores do
    Bilhetes (o BilheteValidado da #86 também, testado em test_rf34_bilhete_validado.py)."""
    assert eventos.ROUTING_KEYS == {
        "BilheteEmitido": "bilhetes.bilhete.emitido",
        "BilheteValidado": "bilhetes.bilhete.validado",
    }


def test_rnf11_evento_sem_codigo_chave_nem_passageiro(passageiro):
    resposta = _comprar(passageiro)
    codigo = resposta.json()["codigo"]
    texto = json.dumps(dados.OUTBOX[0]["conteudo"], ensure_ascii=False)
    for proibido in (codigo, CHAVE, SUB_PASSAGEIRO, "passageiro", "codigo", "chave"):
        assert proibido not in texto


def test_rf23_compra_repetida_nao_escreve_evento(passageiro):
    assert _comprar(passageiro).status_code == 201
    assert _comprar(passageiro).status_code == 200
    assert len(dados.OUTBOX) == 1


def test_rf23_chave_reutilizada_noutro_tipo_nao_escreve_evento(passageiro):
    assert _comprar(passageiro).status_code == 201
    assert _comprar(passageiro, {"tipo_id": "DIARIO"}).status_code == 409
    assert len(dados.OUTBOX) == 1


def test_a10_pagamento_recusado_nao_escreve_evento(passageiro, monkeypatch):
    monkeypatch.setenv(pagamento.VARIAVEL_FALHA, "1")
    resposta = _comprar(passageiro, {"tipo_id": "SIMPLES", "simular_falha_pagamento": True})
    assert resposta.status_code == 402
    assert dados.OUTBOX == []
    # A chave ficou livre: a compra seguinte, aprovada, escreve o seu evento
    assert _comprar(passageiro).status_code == 201
    assert len(dados.OUTBOX) == 1


def test_rf22_tipo_inexistente_ou_desativado_nao_escreve_evento(passageiro, staff):
    assert _comprar(passageiro, {"tipo_id": "NAO_EXISTE"}).status_code == 404
    assert cliente.post("/tipos-bilhete/DIARIO/desativar", headers=staff).status_code == 200
    assert _comprar(passageiro, {"tipo_id": "DIARIO"}, chave="outra").status_code == 409
    assert dados.OUTBOX == []


def test_rf22_falha_ao_escrever_o_evento_nao_deixa_bilhete(monkeypatch):
    def falhar(_bilhete):
        raise RuntimeError("outbox indisponível")

    monkeypatch.setattr(eventos, "bilhete_emitido", falhar)
    with pytest.raises(RuntimeError):
        repositorio.comprar_bilhete(SUB_PASSAGEIRO, CHAVE, "SIMPLES")
    assert dados.BILHETES == []
    assert dados.OUTBOX == []


class _LigacaoFalsa:
    def __init__(self):
        self.comandos = []

    def execute(self, sql, parametros):
        self.comandos.append((sql, parametros))


def test_rf22_na_base_o_evento_vai_para_a_tabela_outbox():
    """Com uma ligação (o ramo PostgreSQL), _depois_de_emitir escreve um INSERT no outbox com
    parâmetros: o evento_id, o tipo e o envelope em JSONB."""
    ligacao = _LigacaoFalsa()
    bilhete = {
        "id": 7,
        "tipo_id": "SIMPLES",
        "preco_pago_centimos": 150,
        "comprado_em": datetime(2026, 12, 1, 9, 0, tzinfo=UTC),
        "codigo": "nunca-no-evento",
    }
    repositorio._depois_de_emitir(ligacao, bilhete)
    [(sql, (evento_id, tipo, conteudo))] = ligacao.comandos
    assert sql == "INSERT INTO outbox (evento_id, tipo, conteudo) VALUES (%s, %s, %s)"
    assert tipo == "BilheteEmitido"
    assert conteudo.obj["id_evento"] == evento_id
    assert conteudo.obj["dados"] == {
        "bilhete_id": 7,
        "tipo_bilhete_id": "SIMPLES",
        "preco_pago_centimos": 150,
    }
    assert dados.OUTBOX == []


def test_rnf01_compra_sem_broker_fica_no_outbox(passageiro, monkeypatch):
    """O lifespan corre (TestClient como context manager) sem RABBITMQ_URL: a compra é aceite e
    o evento fica no outbox por publicar."""
    monkeypatch.delenv("RABBITMQ_URL", raising=False)
    with TestClient(app) as com_ciclo_de_vida:
        resposta = com_ciclo_de_vida.post(
            "/bilhetes",
            json={"tipo_id": "SIMPLES"},
            headers={**passageiro, "Idempotency-Key": CHAVE},
        )
    assert resposta.status_code == 201
    assert [linha["publicado_em"] for linha in dados.OUTBOX] == [None]
