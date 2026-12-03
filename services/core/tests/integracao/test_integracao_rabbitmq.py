"""Relay do outbox com o PostgreSQL e o RabbitMQ reais (RF-13, RNF-04, RNF-01).

Precisa de TESTES_RABBITMQ_URL (o script local e a pipeline do Core definem-no). Como os
outros testes desta pasta, é saltado sem TESTES_DATABASE_URL; com a base mas sem o broker,
falha em vez de ser saltado, para a pipeline nunca passar sem estes testes.

Cada teste liga uma fila própria (exclusiva, apagada no fim) à exchange metro.eventos por
core.perturbacao.*: é a fila de teste, não a das Notificações. Para "parar o broker", o relay
liga-se por um proxy TCP aberto pelo teste: fechar o proxy recusa ligações novas e corta as
abertas, como um broker parado; o contentor do broker nunca é tocado. Os auxiliares (fila,
proxy, leitura do outbox) estão em apoio_rabbitmq.py, partilhado com o Bilhetes.
"""

from datetime import UTC, datetime

import pytest

from app import repositorio
from app.relay import OutboxPostgres, Relay
from tests.integracao import apoio_rabbitmq as apoio


@pytest.fixture
def url_broker():
    return apoio.url_broker()


@pytest.fixture
def fila(url_broker):
    fila = apoio.FilaDeTeste(url_broker, "core.perturbacao.*")
    yield fila
    fila.fechar()


@pytest.fixture
def proxy(url_broker):
    proxy = apoio.ProxyTCP.para(url_broker)
    proxy.abrir()
    yield proxy
    proxy.fechar()


def _nova(descricao="Atraso publicado no RabbitMQ"):
    return {
        "tipo": "atraso",
        "ambito": "linha",
        "elemento_id": "L1",
        "descricao": descricao,
        "inicio": datetime(2026, 12, 2, 8, 0, tzinfo=UTC),
        "fim_previsto": None,
        "atraso_min": 10,
        "paragens_nao_servidas": [],
    }


def test_rf13_uma_escrita_gera_exatamente_uma_mensagem(base, fila, url_broker):
    repositorio.registar_perturbacao(_nova())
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
    assert metodo.exchange == "metro.eventos"
    assert metodo.routing_key == "core.perturbacao.alterada"
    assert propriedades.delivery_mode == 2
    assert propriedades.content_type == "application/json"
    assert propriedades.message_id == str(linha["evento_id"]) == corpo["id_evento"]
    assert propriedades.correlation_id == corpo["correlation_id"]
    assert propriedades.type == "PerturbacaoAlterada"
    assert apoio.outbox(base.url)[0]["publicado_em"] is not None


def test_rf13_exchange_declarada_e_duravel(base, url_broker):
    relay = apoio.relay_de_teste(base.url, url_broker)
    try:
        relay.passo()
    finally:
        relay.publicador.fechar()
    apoio.exchange_declarada_e_duravel(url_broker)


def test_rnf04_broker_parado_e_depois_arrancado_a_mensagem_sai(base, fila, proxy, url_broker):
    relay = apoio.relay_de_teste(base.url, apoio.url_pelo_proxy(url_broker, proxy.porta))
    try:
        # Broker a funcionar: uma primeira mensagem sai e a ligação fica aberta
        repositorio.registar_perturbacao(_nova("Antes da falha"))
        relay.passo()
        fila.receber(1)
        assert relay.falhas == 0

        # Broker parado (cai a ligação aberta): o Core aceita a escrita e o evento fica
        proxy.fechar()
        perturbacao = repositorio.registar_perturbacao(_nova("Durante a falha"))
        assert relay.passo() == 1.0
        assert relay.passo() == 2.0  # espera crescente; ligações novas são recusadas
        pendentes = apoio.por_publicar(base.url)
        assert [linha["conteudo"]["dados"]["perturbacao_id"] for linha in pendentes] == [
            perturbacao["id"]
        ]
        assert fila.vazia()

        # Broker de volta: a mensagem sai e a linha fica publicada
        proxy.abrir()
        relay.passo()
        [(_, propriedades, corpo)] = fila.receber(1)
        assert corpo["dados"]["descricao"] == "Durante a falha"
        assert propriedades.message_id == str(pendentes[0]["evento_id"])
        assert apoio.por_publicar(base.url) == []
        assert relay.falhas == 0
    finally:
        relay.publicador.fechar()


def test_rnf04_relay_em_thread_publica_quando_o_broker_volta(base, fila, proxy, url_broker):
    """O mesmo, com o relay na thread (como no Core): sai sozinho depois da espera."""
    proxy.fechar()
    repositorio.registar_perturbacao(_nova("Com o relay na thread"))
    relay = apoio.relay_de_teste(base.url, apoio.url_pelo_proxy(url_broker, proxy.porta))
    relay.iniciar()
    try:
        apoio.esperar_falha(relay)
        proxy.abrir()
        [(_, _, corpo)] = fila.receber(1)
        assert corpo["dados"]["descricao"] == "Com o relay na thread"
    finally:
        relay.parar()
    assert apoio.por_publicar(base.url) == []


def test_rf13_duas_instancias_do_relay_nao_publicam_a_mesma_linha(base, fila, url_broker):
    quantas = 50
    for numero in range(quantas):
        repositorio.registar_perturbacao(_nova(f"Perturbação {numero}"))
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


@pytest.fixture
def fila_rede_e_horarios(url_broker):
    """Fila de teste para o RedeAlterada e o HorarioAlterado (e mais nada do Core)."""
    fila = apoio.FilaDeTeste(url_broker, "core.rede.*")
    fila.canal.queue_bind(fila.nome, "metro.eventos", "core.horario.*")
    yield fila
    fila.fechar()


def test_rf18_relay_publica_a_rede_alterada_e_o_horario_alterado(
    base, fila_rede_e_horarios, url_broker
):
    repositorio.criar_paragem({"id": "P10", "nome": "Mercado"})
    repositorio.criar_tipo_dia({"id": "verao", "nome": "Verão"})
    relay = apoio.relay_de_teste(base.url, url_broker)
    try:
        relay.passo()
        relay.passo()  # um segundo passo não volta a publicar
    finally:
        relay.publicador.fechar()
    mensagens = fila_rede_e_horarios.receber(2)
    assert fila_rede_e_horarios.vazia()
    por_chave = {m.routing_key: (propriedades, corpo) for m, propriedades, corpo in mensagens}
    assert set(por_chave) == {"core.rede.alterada", "core.horario.alterado"}
    propriedades, corpo = por_chave["core.rede.alterada"]
    assert propriedades.type == corpo["tipo"] == "RedeAlterada"
    assert corpo["dados"]["acao"] == "paragem_criada"
    propriedades, corpo = por_chave["core.horario.alterado"]
    assert propriedades.type == corpo["tipo"] == "HorarioAlterado"
    assert corpo["dados"]["acao"] == "tipo_dia_criado"
    assert propriedades.message_id == corpo["id_evento"]
    assert apoio.por_publicar(base.url) == []
