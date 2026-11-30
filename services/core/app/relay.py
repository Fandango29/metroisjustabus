"""Relay do outbox: publica no RabbitMQ os eventos escritos no outbox (RNF-04, RNF-01).

Cópia igual no Core (RF-13) e no Bilhetes (RF-22), verificada pelo scripts/verificar-copias.sh:
quem a alterar altera as duas. O que é de cada serviço vem de app/eventos.py (ROUTING_KEYS) e
de app/dados.py (OUTBOX, sem base de dados); o envelope e a exchange, de app/envelope.py.

Corre numa thread de fundo do próprio serviço (arranca no lifespan do main.py). Em cada passo:

1. abre uma transação e reserva até LIMITE_LOTE linhas por publicar, por ordem, com
   FOR UPDATE SKIP LOCKED: duas instâncias do serviço (blue-green) nunca pegam na mesma linha;
2. publica cada uma na exchange metro.eventos com publisher confirms: o basic_publish só
   volta depois do ack do broker (e lança NackError se o broker recusar);
3. marca como publicadas só as confirmadas e faz commit.

Se o broker (ou a base) falhar, as linhas não confirmadas ficam no outbox e o relay tenta de
novo com uma espera crescente (1, 2, 4… até 60 s). Entrega pelo menos uma vez: se o commit
falhar depois do ack, a linha volta a sair, e os consumidores são idempotentes pelo
id_evento. O relay não declara filas: cada consumidor declara a sua (docs/convencao-eventos.md).

Os logs nunca levam o RABBITMQ_URL nem o texto dos erros (podem trazer o anfitrião ou a
password): só a classe do erro.
"""

import json
import logging
import os
import random
import threading
from contextlib import contextmanager
from datetime import UTC, datetime

import pika
import psycopg
from psycopg.rows import dict_row

from app import dados, envelope, eventos

logger = logging.getLogger(__name__)
# O pika regista os parâmetros e os erros de ligação: fica calado (os avisos são os do relay)
logging.getLogger("pika").setLevel(logging.CRITICAL)

LIMITE_LOTE = 100
INTERVALO_S = 1.0  # espera quando não há nada para publicar
ESPERA_INICIAL_S = 1.0
ESPERA_MAXIMA_S = 60.0
TEMPO_PARAR_S = 5.0

_SQL_RESERVAR = (
    "SELECT evento_id, tipo, conteudo FROM outbox WHERE publicado_em IS NULL"
    " ORDER BY criado_em, evento_id LIMIT %s FOR UPDATE SKIP LOCKED"
)
_SQL_MARCAR = "UPDATE outbox SET publicado_em = now() WHERE evento_id = ANY(%s)"


class Lote:
    """Linhas reservadas numa transação; `marcar` corre na mesma transação."""

    def __init__(self, linhas, marcar):
        self.linhas = linhas
        self.marcar = marcar


class OutboxPostgres:
    """O outbox na base do serviço."""

    def __init__(self, url: str):
        self._url = url

    @contextmanager
    def reservar(self, limite: int):
        with psycopg.connect(self._url, row_factory=dict_row) as ligacao, ligacao.transaction():
            linhas = ligacao.execute(_SQL_RESERVAR, (limite,)).fetchall()
            yield Lote(linhas, lambda ids: ligacao.execute(_SQL_MARCAR, (list(ids),)))


class OutboxMemoria:
    """O outbox em dados.OUTBOX (sem DATABASE_URL), com a mesma interface."""

    def __init__(self):
        self._trinco = threading.Lock()

    @contextmanager
    def reservar(self, limite: int):
        with self._trinco:
            linhas = [linha for linha in dados.OUTBOX if linha["publicado_em"] is None][:limite]

            def marcar(ids):
                agora = datetime.now(UTC)
                for linha in linhas:
                    if linha["evento_id"] in ids:
                        linha["publicado_em"] = agora

            yield Lote(linhas, marcar)


class PublicadorRabbit:
    """Publica na exchange metro.eventos com publisher confirms (uma ligação por thread)."""

    def __init__(self, url: str):
        self._url = url
        self._ligacao = None
        self._canal = None

    @property
    def ligado(self) -> bool:
        return self._ligacao is not None and self._ligacao.is_open

    def ligar(self) -> None:
        parametros = pika.URLParameters(self._url)
        parametros.connection_attempts = 1
        parametros.socket_timeout = 5
        parametros.blocked_connection_timeout = 30
        self._ligacao = pika.BlockingConnection(parametros)
        canal = self._ligacao.channel()
        canal.confirm_delivery()
        # Idempotente: com os mesmos argumentos, declarar uma exchange que já existe não muda nada
        canal.exchange_declare(envelope.EXCHANGE, "topic", durable=True)
        self._canal = canal

    def publicar(self, linha) -> None:
        """Publica a linha; só volta depois do ack do broker (NackError se recusar)."""
        conteudo = linha["conteudo"]
        propriedades = pika.BasicProperties(
            delivery_mode=pika.DeliveryMode.Persistent,
            content_type="application/json",
            message_id=str(linha["evento_id"]),
            correlation_id=conteudo["correlation_id"],
            type=conteudo["tipo"],
        )
        corpo = json.dumps(conteudo, ensure_ascii=False).encode("utf-8")
        # Sem mandatory: sem fila ligada, o broker confirma e descarta (a fila é do consumidor)
        self._canal.basic_publish(
            envelope.EXCHANGE, eventos.ROUTING_KEYS[linha["tipo"]], corpo, propriedades
        )

    def esperar(self, segundos: float) -> None:
        """Espera com a ligação a processar os heartbeats."""
        self._ligacao.process_data_events(time_limit=segundos)

    def fechar(self) -> None:
        ligacao, self._ligacao, self._canal = self._ligacao, None, None
        if ligacao is not None and ligacao.is_open:
            try:
                ligacao.close()
            except Exception:  # a ligação já está perdida; fica por fechar
                pass


def publicar_lote(outbox, publicador, limite: int = LIMITE_LOTE) -> int:
    """Publica um lote e marca só as linhas confirmadas; devolve quantas foram publicadas.

    Se o broker falhar a meio, as já confirmadas são marcadas (commit) e o erro é relançado
    depois do commit; as restantes ficam por publicar.
    """
    erro = None
    with outbox.reservar(limite) as lote:
        confirmadas = []
        try:
            for linha in lote.linhas:
                publicador.publicar(linha)
                confirmadas.append(linha["evento_id"])
        except Exception as falha:  # relançado depois do commit
            erro = falha
        if confirmadas:
            lote.marcar(confirmadas)
    if erro is not None:
        raise erro
    return len(confirmadas)


class Relay:
    """Ciclo do relay. `passo` faz uma iteração e devolve quanto tempo esperar a seguir."""

    def __init__(self, outbox, publicador, limite: int = LIMITE_LOTE, aleatorio=random.random):
        self.outbox = outbox
        self.publicador = publicador
        self.limite = limite
        self._aleatorio = aleatorio
        self._parar = threading.Event()
        self._thread = None
        self.falhas = 0

    def _espera_depois_de_falhar(self) -> float:
        base = min(ESPERA_MAXIMA_S, ESPERA_INICIAL_S * 2 ** (self.falhas - 1))
        # Até +20% ao acaso: várias instâncias não tentam todas no mesmo instante
        return min(ESPERA_MAXIMA_S, base * (1 + 0.2 * self._aleatorio()))

    def passo(self) -> float:
        try:
            if not self.publicador.ligado:
                self.publicador.ligar()
            publicadas = publicar_lote(self.outbox, self.publicador, self.limite)
        except Exception as erro:  # a thread do relay nunca pode morrer
            self.publicador.fechar()
            self.falhas += 1
            espera = self._espera_depois_de_falhar()
            componente = "base_de_dados" if isinstance(erro, psycopg.Error) else "broker"
            logger.warning(
                "relay do outbox sem conseguir publicar: broker ou base em baixo",
                extra={
                    "dados": {
                        "componente": componente,
                        "erro": type(erro).__name__,
                        "tentativa": self.falhas,
                        "espera_s": round(espera, 1),
                    }
                },
            )
            return espera
        if self.falhas:
            logger.info(
                "relay do outbox retomado", extra={"dados": {"tentativas": self.falhas}}
            )
            self.falhas = 0
        if publicadas:
            logger.info("eventos publicados", extra={"dados": {"quantos": publicadas}})
        # Lote cheio: pode haver mais à espera, segue logo
        return 0.0 if publicadas == self.limite else INTERVALO_S

    def _dormir(self, segundos: float) -> None:
        if self.falhas == 0 and self.publicador.ligado:
            try:
                self.publicador.esperar(segundos)
                return
            except Exception:  # ligação perdida: o próximo passo volta a ligar
                self.publicador.fechar()
        self._parar.wait(segundos)

    def correr(self) -> None:
        while not self._parar.is_set():
            espera = self.passo()
            if espera and not self._parar.is_set():
                self._dormir(espera)
        self.publicador.fechar()

    def iniciar(self) -> None:
        self._thread = threading.Thread(target=self.correr, name="relay-outbox", daemon=True)
        self._thread.start()

    def parar(self, tempo: float = TEMPO_PARAR_S) -> None:
        self._parar.set()
        if self._thread is not None:
            self._thread.join(tempo)


def arrancar() -> Relay | None:
    """Arranca o relay se houver base e broker configurados (chamado no lifespan).

    Sem DATABASE_URL (memória) não há outbox para publicar. Sem RABBITMQ_URL o serviço funciona
    na mesma (RNF-01): os eventos ficam no outbox até uma instância com o broker os publicar.
    """
    url_base = os.getenv("DATABASE_URL")
    if not url_base:
        return None
    url_broker = os.getenv("RABBITMQ_URL")
    if not url_broker:
        logger.warning("sem RABBITMQ_URL: o relay não arranca e os eventos ficam no outbox")
        return None
    relay = Relay(OutboxPostgres(url_base), PublicadorRabbit(url_broker))
    relay.iniciar()
    logger.info("relay do outbox arrancado")
    return relay
