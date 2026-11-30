"""Relay do outbox do Bilhetes com o PostgreSQL e o RabbitMQ reais (RF-22, RNF-04, RNF-01).

Precisa de TESTES_RABBITMQ_URL (o script local e a pipeline do Bilhetes definem-no). Como os
outros testes desta pasta, é saltado sem TESTES_DATABASE_URL; com a base mas sem o broker,
falha em vez de ser saltado, para a pipeline nunca passar sem estes testes.

Cada teste liga uma fila própria (exclusiva, apagada no fim) à exchange metro.eventos por
bilhetes.bilhete.*: é a fila de teste, não a de um consumidor. Para "parar o broker", o relay
liga-se por um proxy TCP aberto pelo teste; o contentor do broker nunca é tocado. Os auxiliares
estão em apoio_rabbitmq.py, partilhado com o Core.
"""

import pytest

from app import pagamento, repositorio
from app.pagamento import PagamentoRecusado
from app.relay import OutboxPostgres, Relay
from tests.conftest import SUB_PASSAGEIRO
from tests.integracao import apoio_rabbitmq as apoio


@pytest.fixture
def url_broker():
    return apoio.url_broker()


@pytest.fixture
def fila(url_broker):
    fila = apoio.FilaDeTeste(url_broker, "bilhetes.bilhete.*")
    yield fila
    fila.fechar()


@pytest.fixture
def proxy(url_broker):
    proxy = apoio.ProxyTCP.para(url_broker)
    proxy.abrir()
    yield proxy
    proxy.fechar()


def _comprar(chave, tipo_id="SIMPLES", falha=False):
    return repositorio.comprar_bilhete(SUB_PASSAGEIRO, chave, tipo_id, falha)


def test_rf22_uma_compra_gera_exatamente_uma_mensagem(base, fila, url_broker):
    bilhete, _ = _comprar("chave-uma-mensagem", "DEZ_VIAGENS")
    [linha] = apoio.outbox(base.url)
    relay = apoio.relay_de_teste(base.url, url_broker)
    try:
        relay.passo()
        relay.passo()  # um segundo passo não volta a publicar
    finally:
        relay.publicador.fechar()
    [(metodo, propriedades, corpo)] = fila.receber(1)
    assert fila.vazia()
    assert corpo == linha["conteudo"]
    assert corpo["dados"] == {
        "bilhete_id": bilhete["id"],
        "tipo_bilhete_id": "DEZ_VIAGENS",
        "preco_pago_centimos": 1200,
    }
    assert bilhete["codigo"] not in str(corpo)
    assert metodo.exchange == "metro.eventos"
    assert metodo.routing_key == "bilhetes.bilhete.emitido"
    assert propriedades.delivery_mode == 2
    assert propriedades.content_type == "application/json"
    assert propriedades.message_id == str(linha["evento_id"]) == corpo["id_evento"]
    assert propriedades.correlation_id == corpo["correlation_id"]
    assert propriedades.type == "BilheteEmitido"
    assert apoio.por_publicar(base.url) == []


def test_rf23_repeticao_e_pagamento_falhado_nao_geram_mensagens(
    base, fila, url_broker, monkeypatch
):
    monkeypatch.setenv(pagamento.VARIAVEL_FALHA, "1")
    _comprar("chave-repetida")
    _, criado = _comprar("chave-repetida")
    assert criado is False
    with pytest.raises(PagamentoRecusado):
        _comprar("chave-pagamento-falhado", falha=True)
    relay = apoio.relay_de_teste(base.url, url_broker)
    try:
        relay.passo()
    finally:
        relay.publicador.fechar()
    fila.receber(1)  # só a da primeira compra
    assert fila.vazia()


def test_rf22_exchange_declarada_e_duravel(base, url_broker):
    relay = apoio.relay_de_teste(base.url, url_broker)
    try:
        relay.passo()
    finally:
        relay.publicador.fechar()
    apoio.exchange_declarada_e_duravel(url_broker)


def test_rnf01_broker_parado_a_compra_e_aceite_e_a_mensagem_sai_depois(
    base, fila, proxy, url_broker
):
    relay = apoio.relay_de_teste(base.url, apoio.url_pelo_proxy(url_broker, proxy.porta))
    try:
        # Broker a funcionar: uma primeira mensagem sai e a ligação fica aberta
        _comprar("antes-da-falha")
        relay.passo()
        fila.receber(1)
        assert relay.falhas == 0

        # Broker parado (cai a ligação aberta): a compra é aceite e o evento fica no outbox
        proxy.fechar()
        bilhete, criado = _comprar("durante-a-falha")
        assert criado is True
        # A espera de 1 s é também o INTERVALO_S de um passo com sucesso: as falhas desfazem
        # a dúvida
        assert relay.passo() == 1.0
        assert relay.falhas == 1
        assert relay.passo() == 2.0  # espera crescente; ligações novas são recusadas
        assert relay.falhas == 2
        pendentes = apoio.por_publicar(base.url)
        assert [linha["conteudo"]["dados"]["bilhete_id"] for linha in pendentes] == [
            bilhete["id"]
        ]
        assert fila.vazia()

        # Broker de volta: a mensagem sai e a linha fica publicada
        proxy.abrir()
        relay.passo()
        [(_, propriedades, corpo)] = fila.receber(1)
        assert corpo["dados"]["bilhete_id"] == bilhete["id"]
        assert propriedades.message_id == str(pendentes[0]["evento_id"])
        assert apoio.por_publicar(base.url) == []
        assert relay.falhas == 0
    finally:
        relay.publicador.fechar()


def test_rnf04_relay_em_thread_publica_quando_o_broker_volta(base, fila, proxy, url_broker):
    """O mesmo, com o relay na thread (como no Bilhetes): sai sozinho depois da espera."""
    proxy.fechar()
    bilhete, _ = _comprar("com-o-relay-na-thread")
    relay = apoio.relay_de_teste(base.url, apoio.url_pelo_proxy(url_broker, proxy.porta))
    relay.iniciar()
    try:
        apoio.esperar_falha(relay)
        proxy.abrir()
        [(_, _, corpo)] = fila.receber(1)
        assert corpo["dados"]["bilhete_id"] == bilhete["id"]
    finally:
        relay.parar()
    assert apoio.por_publicar(base.url) == []


def test_rnf04_duas_instancias_do_relay_nao_publicam_a_mesma_linha(base, fila, url_broker):
    quantas = 50
    for numero in range(quantas):
        _comprar(f"compra-{numero}")
    instancias = [
        Relay(OutboxPostgres(base.url), apoio.PublicadorLento(url_broker), limite=5)
        for _ in range(2)
    ]
    for instancia in instancias:
        instancia.iniciar()
    try:
        mensagens = fila.receber(quantas)
    finally:
        for instancia in instancias:
            instancia.parar()
    assert fila.vazia()
    ids = [propriedades.message_id for _, propriedades, _ in mensagens]
    assert len(set(ids)) == quantas
    assert set(ids) == {str(linha["evento_id"]) for linha in apoio.outbox(base.url)}
    assert apoio.por_publicar(base.url) == []
    # As duas publicaram: houve mesmo concorrência
    assert all(instancia.publicador.publicadas > 0 for instancia in instancias)
    assert sum(instancia.publicador.publicadas for instancia in instancias) == quantas
