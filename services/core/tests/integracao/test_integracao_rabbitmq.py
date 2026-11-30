"""Relay do outbox com o PostgreSQL e o RabbitMQ reais (RF-13, RNF-04, RNF-01).

Precisa de TESTES_RABBITMQ_URL (o script local e a pipeline do Core definem-no). Como os
outros testes desta pasta, é saltado sem TESTES_DATABASE_URL; com a base mas sem o broker,
falha em vez de ser saltado, para a pipeline nunca passar sem estes testes.

Cada teste liga uma fila própria (exclusiva, apagada no fim) à exchange metro.eventos por
core.perturbacao.*: é a fila de teste, não a das Notificações. Para "parar o broker", o relay
liga-se por um proxy TCP aberto pelo teste: fechar o proxy recusa ligações novas e corta as
abertas, como um broker parado; o contentor do broker nunca é tocado.
"""

import json
import os
import socket
import threading
import time
from datetime import UTC, datetime
from urllib.parse import urlsplit, urlunsplit

import pika
import psycopg
import pytest
from psycopg.rows import dict_row

from app import envelope, repositorio
from app.relay import OutboxPostgres, PublicadorRabbit, Relay

VARIAVEL_MQ = "TESTES_RABBITMQ_URL"
# Tempo máximo de cada espera: passado este tempo o teste falha
LIMITE_S = 15


@pytest.fixture
def url_broker():
    url = os.getenv(VARIAVEL_MQ)
    if not url:
        pytest.fail(f"Falta {VARIAVEL_MQ}: estes testes precisam do RabbitMQ", pytrace=False)
    return url


class FilaDeTeste:
    """Fila exclusiva ligada à exchange; `receber` espera pelas mensagens até LIMITE_S."""

    def __init__(self, url):
        self.ligacao = pika.BlockingConnection(pika.URLParameters(url))
        self.canal = self.ligacao.channel()
        self.canal.exchange_declare(envelope.EXCHANGE, "topic", durable=True)
        self.nome = self.canal.queue_declare("", exclusive=True).method.queue
        self.canal.queue_bind(self.nome, envelope.EXCHANGE, "core.perturbacao.*")

    def receber(self, quantas):
        mensagens = []
        limite = time.monotonic() + LIMITE_S
        while len(mensagens) < quantas and time.monotonic() < limite:
            metodo, propriedades, corpo = self.canal.basic_get(self.nome, auto_ack=True)
            if metodo is None:
                self.ligacao.sleep(0.05)
                continue
            mensagens.append((metodo, propriedades, json.loads(corpo)))
        assert len(mensagens) == quantas, f"chegaram {len(mensagens)} de {quantas} mensagens"
        return mensagens

    def vazia(self, segundos=0.5):
        """Não chega mais nenhuma mensagem durante `segundos`."""
        self.ligacao.sleep(segundos)
        return self.canal.queue_declare(self.nome, passive=True).method.message_count == 0

    def fechar(self):
        if self.ligacao.is_open:
            self.ligacao.close()


@pytest.fixture
def fila(url_broker):
    fila = FilaDeTeste(url_broker)
    yield fila
    fila.fechar()


class ProxyTCP:
    """Proxy entre o relay e o broker; `fechar` simula o broker parado, `abrir` o regresso."""

    def __init__(self, destino):
        self.destino = destino
        self.porta = None
        self._servidor = None
        self._ligacoes = []
        self._trinco = threading.Lock()

    def abrir(self):
        servidor = socket.socket()
        servidor.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        servidor.bind(("127.0.0.1", self.porta or 0))
        servidor.listen()
        self.porta = servidor.getsockname()[1]
        self._servidor = servidor
        threading.Thread(target=self._aceitar, args=(servidor,), daemon=True).start()

    def _aceitar(self, servidor):
        while True:
            try:
                cliente, _ = servidor.accept()
            except OSError:
                return  # proxy fechado
            try:
                broker = socket.create_connection(self.destino, timeout=5)
            except OSError:
                cliente.close()
                continue
            broker.settimeout(None)
            with self._trinco:
                self._ligacoes += [cliente, broker]
            for origem, fim in ((cliente, broker), (broker, cliente)):
                threading.Thread(target=self._copiar, args=(origem, fim), daemon=True).start()

    @staticmethod
    def _copiar(origem, fim):
        try:
            while dados := origem.recv(65536):
                fim.sendall(dados)
        except OSError:
            pass
        for lado in (origem, fim):
            try:
                lado.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def fechar(self):
        if self._servidor is not None:
            # Só o close não chega: com a thread bloqueada no accept, o Linux continuava a
            # aceitar ligações. O shutdown acorda o accept e deixa de escutar.
            try:
                self._servidor.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            self._servidor.close()
            self._servidor = None
        with self._trinco:
            ligacoes, self._ligacoes = self._ligacoes, []
        for lado in ligacoes:
            try:
                lado.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            lado.close()


@pytest.fixture
def proxy(url_broker):
    partes = urlsplit(url_broker)
    proxy = ProxyTCP((partes.hostname, partes.port or 5672))
    proxy.abrir()
    yield proxy
    proxy.fechar()


def _url_pelo_proxy(url_broker, porta):
    partes = urlsplit(url_broker)
    credenciais = partes.netloc.rsplit("@", 1)[0]
    return urlunsplit(partes._replace(netloc=f"{credenciais}@127.0.0.1:{porta}"))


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


def _outbox(base):
    with psycopg.connect(base.url, row_factory=dict_row) as ligacao:
        return ligacao.execute(
            "SELECT evento_id, conteudo, publicado_em FROM outbox ORDER BY criado_em, evento_id"
        ).fetchall()


def _relay(base, url, **opcoes):
    return Relay(OutboxPostgres(base.url), PublicadorRabbit(url), aleatorio=lambda: 0.0, **opcoes)


def test_rf13_uma_escrita_gera_exatamente_uma_mensagem(base, fila, url_broker):
    repositorio.registar_perturbacao(_nova())
    [linha] = _outbox(base)
    relay = _relay(base, url_broker)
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
    assert _outbox(base)[0]["publicado_em"] is not None


def test_rf13_exchange_declarada_e_duravel(base, url_broker):
    relay = _relay(base, url_broker)
    try:
        relay.passo()
    finally:
        relay.publicador.fechar()
    ligacao = pika.BlockingConnection(pika.URLParameters(url_broker))
    try:
        canal = ligacao.channel()
        # Declarar outra vez com os mesmos argumentos é aceite; com outros, o broker recusaria
        canal.exchange_declare(envelope.EXCHANGE, "topic", durable=True)
    finally:
        ligacao.close()


def test_rnf04_broker_parado_e_depois_arrancado_a_mensagem_sai(base, fila, proxy, url_broker):
    relay = _relay(base, _url_pelo_proxy(url_broker, proxy.porta))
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
        pendentes = [linha for linha in _outbox(base) if linha["publicado_em"] is None]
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
        assert all(linha["publicado_em"] is not None for linha in _outbox(base))
        assert relay.falhas == 0
    finally:
        relay.publicador.fechar()


def test_rnf04_relay_em_thread_publica_quando_o_broker_volta(base, fila, proxy, url_broker):
    """O mesmo, com o relay na thread (como no Core): sai sozinho depois da espera."""
    proxy.fechar()
    repositorio.registar_perturbacao(_nova("Com o relay na thread"))
    relay = _relay(base, _url_pelo_proxy(url_broker, proxy.porta))
    relay.iniciar()
    try:
        limite = time.monotonic() + LIMITE_S
        while relay.falhas == 0 and time.monotonic() < limite:
            time.sleep(0.05)
        assert relay.falhas >= 1
        proxy.abrir()
        [(_, _, corpo)] = fila.receber(1)
        assert corpo["dados"]["descricao"] == "Com o relay na thread"
    finally:
        relay.parar()
    assert all(linha["publicado_em"] is not None for linha in _outbox(base))


class PublicadorLento(PublicadorRabbit):
    """Abranda cada publicação, para as duas instâncias estarem a meio de lotes ao mesmo tempo."""

    def __init__(self, url):
        super().__init__(url)
        self.publicadas = 0

    def publicar(self, linha):
        time.sleep(0.01)
        super().publicar(linha)
        self.publicadas += 1


def test_rf13_duas_instancias_do_relay_nao_publicam_a_mesma_linha(base, fila, url_broker):
    quantas = 50
    for numero in range(quantas):
        repositorio.registar_perturbacao(_nova(f"Perturbação {numero}"))
    instancias = [
        Relay(OutboxPostgres(base.url), PublicadorLento(url_broker), limite=5) for _ in range(2)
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
    assert set(ids) == {str(linha["evento_id"]) for linha in _outbox(base)}
    assert all(linha["publicado_em"] is not None for linha in _outbox(base))
    # As duas publicaram: houve mesmo concorrência
    assert all(instancia.publicador.publicadas > 0 for instancia in instancias)
    assert sum(instancia.publicador.publicadas for instancia in instancias) == quantas
