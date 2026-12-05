"""RF-63 e RF-64: histórico das notificações na aplicação e recuperação depois de uma falha."""

import pytest
from fastapi.testclient import TestClient

from app import consumidor, dados
from app.main import app
from tests.conftest import SUB_A
from tests.test_rf60_rf62_notificacoes import CanalFalso, CoreFalso, perturbacao, subscrever, tratar

cliente = TestClient(app)


def test_rf63_passageiro_consulta_o_historico_completo_e_a_consulta_nao_o_consome(passageiro):
    subscrever(SUB_A, "linha", "L1")
    subscrever(SUB_A, "linha", "L2")
    tratar(perturbacao("linha", "L1"))
    tratar(perturbacao("linha", "L2", acao="encerrada"))

    primeira = cliente.get("/notificacoes", headers=passageiro).json()
    segunda = cliente.get("/notificacoes", headers=passageiro).json()

    # Mais recente primeiro, com as duas, e voltar a pedir devolve o mesmo
    assert [n["texto"] for n in primeira["notificacoes"]][1] == "Perturbação na linha L1"
    assert len(primeira["notificacoes"]) == 2
    assert primeira == segunda


def test_rf63_notificacoes_recebidas_antes_continuam_no_historico_com_as_novas(passageiro):
    subscrever(SUB_A, "linha", "L1")
    tratar(perturbacao("linha", "L1"))
    antes = cliente.get("/notificacoes", headers=passageiro).json()["notificacoes"]
    tratar(perturbacao("linha", "L1", acao="alterada"))
    depois = cliente.get("/notificacoes", headers=passageiro).json()["notificacoes"]
    assert len(depois) == 2
    assert antes[0] in depois


def test_rf64_falha_na_base_nao_confirma_e_a_reentrega_e_processada_quando_recupera(passageiro):
    subscrever(SUB_A, "linha", "L1")
    corpo = perturbacao("linha", "L1")

    def base_em_baixo(evento, alvos):
        raise ConnectionError("base em baixo")

    canal = CanalFalso()
    with pytest.raises(ConnectionError):
        consumidor.Consumidor("amqp://x", notificar=base_em_baixo, core=CoreFalso()).tratar(
            canal, 1, corpo
        )
    # Sem ack, o broker mantém a mensagem; nada foi gravado
    assert canal.acks == []
    assert dados.NOTIFICACOES == []

    # O serviço recupera e o broker reentrega a mesma mensagem: é processada e confirmada
    assert tratar(corpo) == [1]
    textos = [
        n["texto"] for n in cliente.get("/notificacoes", headers=passageiro).json()["notificacoes"]
    ]
    assert textos == ["Perturbação na linha L1"]


def test_rf64_reentrega_depois_do_processamento_nao_duplica():
    subscrever(SUB_A, "linha", "L1")
    corpo = perturbacao("linha", "L1")
    assert tratar(corpo) == [1]
    assert tratar(corpo) == [1]
    assert len(dados.NOTIFICACOES) == 1


def test_rf64_a_fila_e_duravel_para_guardar_os_eventos_enquanto_o_servico_esta_em_baixo(
    monkeypatch,
):
    declaradas = []

    class CanalPika:
        def exchange_declare(self, *a, **k):
            pass

        def queue_declare(self, fila, **k):
            declaradas.append((fila, k))

        def queue_bind(self, *a, **k):
            pass

        def basic_qos(self, **k):
            pass

        def consume(self, *a, **k):
            return iter(())

    class LigacaoPika:
        is_open = False

        def channel(self):
            return CanalPika()

    monkeypatch.setattr(consumidor.pika, "BlockingConnection", lambda p: LigacaoPika())
    consumidor.Consumidor("amqp://x:y@h:5672/")._sessao()
    assert declaradas == [(consumidor.FILA, {"durable": True})]
