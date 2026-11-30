"""Apoio aos testes do relay com o RabbitMQ real (RNF-04, RNF-01). Importar como
tests.integracao.apoio_rabbitmq.

Cópia igual no Core e no Bilhetes (scripts/verificar-copias.sh), como o app/relay.py. Os
testes e as fixtures ficam no test_integracao_rabbitmq.py de cada serviço.

- FilaDeTeste: uma fila própria (exclusiva, apagada no fim) ligada à exchange metro.eventos pela
  chave do serviço; é a fila de teste, não a de um consumidor.
- ProxyTCP: para "parar o broker", o relay liga-se por este proxy; fechá-lo recusa ligações
  novas e corta as abertas, como um broker parado. O contentor do broker nunca é tocado (o
  contentor de testes não tem acesso ao Docker).

Todas as esperas têm o limite LIMITE_S: passado esse tempo, o teste falha.
"""

import json
import os
import socket
import threading
import time
from urllib.parse import urlsplit, urlunsplit

import pika
import psycopg
import pytest
from psycopg.rows import dict_row

from app import envelope
from app.relay import OutboxPostgres, PublicadorRabbit, Relay

VARIAVEL_MQ = "TESTES_RABBITMQ_URL"
# Tempo máximo de cada espera: passado este tempo o teste falha
LIMITE_S = 15


def url_broker() -> str:
    """O URL do RabbitMQ de testes; sem ele o teste falha (nunca é saltado)."""
    url = os.getenv(VARIAVEL_MQ)
    if not url:
        pytest.fail(f"Falta {VARIAVEL_MQ}: estes testes precisam do RabbitMQ", pytrace=False)
    return url


class FilaDeTeste:
    """Fila exclusiva ligada à exchange; `receber` espera pelas mensagens até LIMITE_S."""

    def __init__(self, url, chave):
        self.ligacao = pika.BlockingConnection(pika.URLParameters(url))
        self.canal = self.ligacao.channel()
        self.canal.exchange_declare(envelope.EXCHANGE, "topic", durable=True)
        self.nome = self.canal.queue_declare("", exclusive=True).method.queue
        self.canal.queue_bind(self.nome, envelope.EXCHANGE, chave)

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


def exchange_declarada_e_duravel(url):
    """Declara outra vez a exchange com os mesmos argumentos: o broker aceita se ela já for
    topic e durável (com outros argumentos, recusaria e fecharia o canal)."""
    ligacao = pika.BlockingConnection(pika.URLParameters(url))
    try:
        ligacao.channel().exchange_declare(envelope.EXCHANGE, "topic", durable=True)
    finally:
        ligacao.close()


class ProxyTCP:
    """Proxy entre o relay e o broker; `fechar` simula o broker parado, `abrir` o regresso."""

    def __init__(self, destino):
        self.destino = destino
        self.porta = None
        self._servidor = None
        self._ligacoes = []
        self._trinco = threading.Lock()

    @classmethod
    def para(cls, url):
        partes = urlsplit(url)
        return cls((partes.hostname, partes.port or 5672))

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


def url_pelo_proxy(url, porta):
    """O URL do broker com o anfitrião e a porta do proxy (as credenciais ficam)."""
    partes = urlsplit(url)
    credenciais = partes.netloc.rsplit("@", 1)[0]
    return urlunsplit(partes._replace(netloc=f"{credenciais}@127.0.0.1:{porta}"))


def outbox(url_base):
    """As linhas do outbox, por ordem."""
    with psycopg.connect(url_base, row_factory=dict_row) as ligacao:
        return ligacao.execute(
            "SELECT evento_id, conteudo, publicado_em FROM outbox ORDER BY criado_em, evento_id"
        ).fetchall()


def por_publicar(url_base):
    return [linha for linha in outbox(url_base) if linha["publicado_em"] is None]


def relay_de_teste(url_base, url, **opcoes):
    """Um relay sobre o outbox da base, sem a parte ao acaso da espera (1, 2, 4… s)."""
    return Relay(OutboxPostgres(url_base), PublicadorRabbit(url), aleatorio=lambda: 0.0, **opcoes)


def esperar_falha(instancia):
    """Espera, até LIMITE_S, que o relay na thread registe pelo menos uma falha."""
    limite = time.monotonic() + LIMITE_S
    while instancia.falhas == 0 and time.monotonic() < limite:
        time.sleep(0.05)
    assert instancia.falhas >= 1, f"o relay não falhou em {LIMITE_S} s"


class PublicadorLento(PublicadorRabbit):
    """Abranda cada publicação, para as duas instâncias estarem a meio de lotes ao mesmo tempo."""

    def __init__(self, url):
        super().__init__(url)
        self.publicadas = 0

    def publicar(self, linha):
        time.sleep(0.01)
        super().publicar(linha)
        self.publicadas += 1
