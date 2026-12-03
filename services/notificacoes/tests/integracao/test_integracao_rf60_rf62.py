"""RF-60 a RF-62 com o PostgreSQL e o RabbitMQ reais (#96).

Precisa de TESTES_DATABASE_URL (senão são saltados, como os outros) e de TESTES_RABBITMQ_URL
(com a base mas sem o broker, os testes do consumo falham). A fila do consumidor
(notificacoes.eventos) é declarada, esvaziada e apagada pelo teste; o broker de testes é
descartável e só estes testes a usam. O Core é sempre o CoreFalso: nenhum teste sai da máquina.
"""

import json
import os
import time
from concurrent.futures import ThreadPoolExecutor

import pika
import pytest
from fastapi.testclient import TestClient

from app import clientecore, consumidor, eventos, repositorio
from app.main import app
from tests.conftest import SUB_A, SUB_B
from tests.test_rf60_rf62_notificacoes import (
    CoreFalso,
    horario,
    perturbacao,
    rede,
)

cliente = TestClient(app)
LIMITE_S = 15  # tempo máximo de cada espera: passado este tempo o teste falha


def _url_broker() -> str:
    url = os.getenv("TESTES_RABBITMQ_URL")
    if not url:
        pytest.fail("Falta TESTES_RABBITMQ_URL: estes testes precisam do RabbitMQ", pytrace=False)
    return url


class Broker:
    """Declara a fila do consumidor, publica na exchange e vê o que lá ficou."""

    def __init__(self, url):
        self.ligacao = pika.BlockingConnection(pika.URLParameters(url))
        self.canal = self.ligacao.channel()
        self.canal.exchange_declare(consumidor.EXCHANGE, "topic", durable=True)
        # Os mesmos argumentos do consumidor: se forem diferentes, o broker recusa
        self.canal.queue_declare(consumidor.FILA, durable=True)
        for chave in eventos.ROUTING_KEYS:
            self.canal.queue_bind(consumidor.FILA, consumidor.EXCHANGE, chave)
        self.canal.queue_purge(consumidor.FILA)
        # Cada publicação só regressa depois de o broker a confirmar: sem isto, o
        # queue_declare passivo pode contar antes de as mensagens chegarem à fila
        self.canal.confirm_delivery()

    def publicar(self, corpo, chave="core.perturbacao.alterada"):
        if not isinstance(corpo, bytes):
            corpo = json.dumps(corpo).encode()
        self.canal.basic_publish(
            consumidor.EXCHANGE,
            chave,
            corpo,
            pika.BasicProperties(delivery_mode=2, content_type="application/json"),
        )

    def mensagens(self):
        return self.canal.queue_declare(consumidor.FILA, passive=True).method.message_count

    def fechar(self):
        try:
            self.canal.queue_delete(consumidor.FILA)
        finally:
            self.ligacao.close()


@pytest.fixture
def broker():
    broker = Broker(_url_broker())
    yield broker
    broker.fechar()


@pytest.fixture
def core():
    return CoreFalso()


@pytest.fixture
def instancia(base, broker, core):
    """Um consumidor real sobre o PostgreSQL de testes, com o Core falso; pára no fim."""
    instancia = consumidor.Consumidor(_url_broker(), core=core, aleatorio=lambda: 0.0)
    yield instancia
    instancia.parar()


def _esperar(condicao, descricao):
    limite = time.monotonic() + LIMITE_S
    while not condicao() and time.monotonic() < limite:
        time.sleep(0.05)
    assert condicao(), f"passados {LIMITE_S} s: {descricao}"


def _notificacoes(base, passageiro=None):
    filtro, args = ("WHERE passageiro_id = %s", (passageiro,)) if passageiro else ("", ())
    return base.sql(
        f"SELECT passageiro_id, canal, tipo_evento, texto, estado FROM notificacoes {filtro}"
        " ORDER BY id",
        args,
    )


def _tratar(corpo, core=None):
    class Canal:
        acks = []

        def basic_ack(self, tag):
            self.acks.append(tag)

    canal = Canal()
    canal.acks = []
    consumidor.Consumidor("amqp://x", core=core or CoreFalso()).tratar(canal, 1, corpo)
    return canal.acks


# ---- RF-60: afetados, com a base real ----


def test_rf60_subscricao_indireta_linha_para_paragem(base):
    repositorio.criar_subscricao(SUB_A, "linha", "L1")
    repositorio.criar_subscricao(SUB_B, "paragem", "P1")
    repositorio.criar_subscricao("outro", "linha", "L2")
    _tratar(perturbacao("paragem", "P1"), CoreFalso(linhas={"P1": ["L1"]}))
    assert _notificacoes(base) == [
        (SUB_A, "app", "perturbacao", "Perturbação na paragem P1", "entregue"),
        (SUB_B, "app", "perturbacao", "Perturbação na paragem P1", "entregue"),
    ]


def test_rf60_perturbacao_na_linha_e_horario_com_a_base_real(base):
    repositorio.criar_subscricao(SUB_A, "viagem", "V1")
    repositorio.criar_subscricao(SUB_B, "linha", "L1")
    _tratar(perturbacao("linha", "L1"), CoreFalso(viagens={"L1": ["V1"]}))
    _tratar(horario(viagem_id="V1", linha_id="L1"))
    assert [(n[0], n[2]) for n in _notificacoes(base)] == [
        (SUB_A, "perturbacao"),
        (SUB_B, "perturbacao"),
        (SUB_A, "horario"),
        (SUB_B, "horario"),
    ]


def test_rf60_desativar_na_rede_notifica_e_depois_desativa(base):
    repositorio.criar_subscricao(SUB_A, "paragem", "P1")
    repositorio.criar_subscricao(SUB_A, "paragem", "P2")
    _tratar(rede("paragem_desativada", paragem_id="P1"))
    assert [n[3] for n in _notificacoes(base)] == ["Paragem P1 desativada"]
    assert base.sql("SELECT alvo_id, ativa FROM subscricoes ORDER BY alvo_id") == [
        ("P1", False),
        ("P2", True),
    ]
    _tratar(perturbacao("paragem", "P1"))  # inativa: já não recebe
    assert len(_notificacoes(base)) == 1


def test_rf60_desativar_e_notificar_na_mesma_transacao(base, monkeypatch):
    repositorio.criar_subscricao(SUB_A, "linha", "L1")

    def falhar(self, passageiro_id, texto):
        raise RuntimeError("envio falhou (simulado)")

    monkeypatch.setattr("app.envio.CanalApp.enviar", falhar)
    with pytest.raises(RuntimeError):
        _tratar(rede("linha_desativada", linha_id="L1"))
    assert _notificacoes(base) == []
    assert base.valor("SELECT ativa FROM subscricoes") is True  # nada ficou a meio


# ---- RF-61: preferências ----


def test_rf61_preferencias_com_a_base_real(base):
    repositorio.criar_subscricao(SUB_A, "linha", "L1")
    repositorio.criar_subscricao(SUB_B, "linha", "L1")
    repositorio.guardar_preferencias(SUB_A, ["email"], ["perturbacao"])
    repositorio.guardar_preferencias(SUB_B, ["app", "email"], ["horario"])
    _tratar(perturbacao("linha", "L1"))
    _tratar(horario(linha_id="L1"))
    assert _notificacoes(base) == [
        (SUB_A, "email", "perturbacao", "Perturbação na linha L1", "simulado"),
        (SUB_B, "app", "horario", "Horário alterado na linha L1", "entregue"),
        (SUB_B, "email", "horario", "Horário alterado na linha L1", "simulado"),
    ]


def test_rf61_sem_preferencias_guardadas_nada_se_grava_e_usa_a_omissao(base):
    repositorio.criar_subscricao(SUB_A, "linha", "L1")
    _tratar(rede("linha_alterada", linha_id="L1"))
    assert [(n[1], n[2]) for n in _notificacoes(base)] == [("app", "rede")]
    assert base.valor("SELECT count(*) FROM preferencias") == 0


def test_rf61_caixa_de_entrada_so_do_proprio_com_a_base_real(base, passageiro, outro_passageiro):
    repositorio.criar_subscricao(SUB_A, "linha", "L1")
    repositorio.criar_subscricao(SUB_B, "linha", "L1")
    for _ in range(3):
        _tratar(perturbacao("linha", "L1"))
    resposta = cliente.get("/notificacoes?limite=2", headers=passageiro).json()
    assert len(resposta["notificacoes"]) == 2 and resposta["tem_seguinte"] is True
    ids_a = {n["id"] for n in resposta["notificacoes"]}
    ids_b = {
        n["id"]
        for n in cliente.get("/notificacoes", headers=outro_passageiro).json()["notificacoes"]
    }
    assert not ids_a & ids_b
    assert resposta["notificacoes"][0]["id"] > resposta["notificacoes"][1]["id"]


# ---- RF-62: uma só por passageiro, evento e canal ----


def test_rf62_o_unique_da_base_recusa_a_segunda(base):
    base.sql(
        "INSERT INTO notificacoes (passageiro_id, id_evento, canal, tipo_evento, texto, estado)"
        " VALUES ('p', gen_random_uuid(), 'app', 'rede', 't', 'entregue')"
    )
    import psycopg

    with pytest.raises(psycopg.errors.UniqueViolation):
        base.sql(
            "INSERT INTO notificacoes (passageiro_id, id_evento, canal, tipo_evento, texto,"
            " estado) SELECT passageiro_id, id_evento, canal, tipo_evento, texto, estado"
            " FROM notificacoes"
        )


def test_rf62_evento_repetido_e_em_simultaneo_cria_uma_so_por_canal(base):
    repositorio.criar_subscricao(SUB_A, "linha", "L1")
    repositorio.criar_subscricao(SUB_A, "viagem", "V1")
    repositorio.guardar_preferencias(SUB_A, ["app", "email"], ["perturbacao"])
    corpo = perturbacao("linha", "L1")
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(lambda _: _tratar(corpo, CoreFalso(viagens={"L1": ["V1"]})), range(8)))
    assert sorted(n[1] for n in _notificacoes(base)) == ["app", "email"]


# ---- O consumo com o RabbitMQ real ----


def test_rf60_fila_duravel_ligada_so_aos_tres_eventos_do_core(base, broker):
    broker.publicar(perturbacao("linha", "L1"), chave="bilhetes.bilhete.emitido")  # não é desta
    assert broker.mensagens() == 0
    for corpo, chave in (
        (perturbacao("linha", "L1"), "core.perturbacao.alterada"),
        (horario(linha_id="L1"), "core.horario.alterado"),
        (rede("linha_alterada", linha_id="L1"), "core.rede.alterada"),
    ):
        broker.publicar(corpo, chave=chave)
    assert broker.mensagens() == 3
    broker.canal.queue_declare(consumidor.FILA, durable=True)  # o broker recusa se não for durável


def test_rf60_consome_os_tres_eventos_do_core_e_notifica(base, broker, instancia):
    repositorio.criar_subscricao(SUB_A, "linha", "L1")
    broker.publicar(perturbacao("linha", "L1"), chave="core.perturbacao.alterada")
    broker.publicar(horario(linha_id="L1"), chave="core.horario.alterado")
    broker.publicar(rede("linha_alterada", linha_id="L1"), chave="core.rede.alterada")
    instancia.iniciar()
    _esperar(lambda: len(_notificacoes(base)) == 3, "devia haver 3 notificações")
    _esperar(lambda: broker.mensagens() == 0, "tudo confirmado")


def test_rf62_o_mesmo_evento_entregue_duas_vezes_notifica_uma_so(base, broker, instancia):
    repositorio.criar_subscricao(SUB_A, "linha", "L1")
    corpo = perturbacao("linha", "L1")
    broker.publicar(corpo)
    broker.publicar(corpo)  # a entrega pelo menos uma vez pode repeti-lo
    fim = perturbacao("linha", "L1")
    broker.publicar(fim)
    instancia.iniciar()
    _esperar(lambda: len(_notificacoes(base)) == 2, "dois eventos diferentes: 2 notificações")
    _esperar(lambda: broker.mensagens() == 0, "a repetição também é confirmada")
    assert len(_notificacoes(base)) == 2


def test_rf60_mensagem_malformada_e_de_outra_versao_sao_confirmadas(base, broker, instancia):
    repositorio.criar_subscricao(SUB_A, "linha", "L1")
    broker.publicar(b"nao e json")
    broker.publicar(perturbacao("linha", "L1").replace(b'"versao": 1', b'"versao": 2'))
    broker.publicar(perturbacao("linha", "L1"))  # depois delas, a boa continua a notificar
    instancia.iniciar()
    _esperar(lambda: len(_notificacoes(base)) == 1, "o evento bom devia notificar")
    _esperar(lambda: broker.mensagens() == 0, "as más também se confirmam (sem ciclo)")


def test_rf60_core_em_baixo_nao_confirma_e_a_mensagem_volta_a_ser_tratada(
    base, broker, instancia, core
):
    repositorio.criar_subscricao(SUB_A, "linha", "L1")
    core.linhas = {"P1": ["L1"]}
    core.erro = clientecore.CoreIndisponivel("tempo")
    broker.publicar(perturbacao("paragem", "P1"))
    instancia.iniciar()
    _esperar(lambda: instancia.falhas >= 1, "o consumidor devia registar a falha")
    assert _notificacoes(base) == []  # sem ack e sem notificação
    core.erro = None  # o Core volta
    _esperar(lambda: len(_notificacoes(base)) == 1, "a mensagem devia voltar e notificar")
    _esperar(lambda: broker.mensagens() == 0, "agora sim, confirmada")
