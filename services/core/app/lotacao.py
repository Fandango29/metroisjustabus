"""Consumidor do BilheteValidado: a lotação das viagens (RF-41, RF-44; #93).

Uma thread do próprio serviço (arranca no lifespan do main.py, como o relay), com uma fila
durável própria, `core.lotacao`, ligada à routing key `bilhetes.bilhete.validado` da exchange
`metro.eventos` (docs/convencao-eventos.md). Para cada mensagem:

1. lê e valida o evento; malformado, de outro tipo ou de uma versão que não conhece: regista um
   aviso (só o motivo e o correlation_id, nunca o corpo) e confirma-o (ack), para não ficar em
   ciclo;
2. conta-o com repositorio.contar_validacao, numa só transação (id_evento já tratado: nada
   muda, RF-44; viagem desconhecida: fica tratado e a ocupação não muda);
3. só DEPOIS do commit confirma a mensagem (ack manual). Se a base falhar, a mensagem não é
   confirmada: a ligação fecha-se, o broker devolve-a à fila e, passada a espera, é entregue
   outra vez (entrega pelo menos uma vez; a idempotência é a do passo 2).

A ligação perdida refaz-se com uma espera crescente (1, 2, 4… até 60 s, com até +20% ao acaso).
Com o broker em baixo o Core responde na mesma (RNF-01). Os logs nunca levam o RABBITMQ_URL nem
o texto dos erros: só a classe do erro.
"""

import json
import logging
import os
import random
import re
import threading
import uuid
from datetime import date

import pika

from app import envelope, rede, repositorio

logger = logging.getLogger(__name__)
logging.getLogger("pika").setLevel(logging.CRITICAL)

FILA = "core.lotacao"
ROUTING_KEY = "bilhetes.bilhete.validado"
TIPO_EVENTO = "BilheteValidado"
VERSAO_SUPORTADA = 1
PREFETCH = 10
ESPERA_INICIAL_S = 1.0
ESPERA_MAXIMA_S = 60.0
LIMIAR_MEDIA_PERCENTAGEM = 50  # RF-43 (A-35): a partir daqui, "media"
LIMIAR_ALTA_PERCENTAGEM = 85  # RF-43 (A-35): a partir daqui, "alta" (também acima de 100 %)
INATIVIDADE_S = 1.0  # de quanto em quanto tempo o ciclo vê se tem de parar
TEMPO_PARAR_S = 5.0

def nivel_de_lotacao(ocupacao: int, capacidade: int) -> str:
    """RF-43 (A-35): o nível que o passageiro vê, `baixa`, `media` ou `alta`.

    Contas só com inteiros, sobre a ocupação e a capacidade: a `percentagem` do RF-42 vem
    arredondada a 1 casa (84,96 % seria 85,0) e não serve para os limites.
    """
    if ocupacao * 100 >= LIMIAR_ALTA_PERCENTAGEM * capacidade:
        return "alta"
    if ocupacao * 100 >= LIMIAR_MEDIA_PERCENTAGEM * capacidade:
        return "media"
    return "baixa"


_FORMATO_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


class EventoInvalido(Exception):
    """A mensagem não é um BilheteValidado que este consumidor saiba contar."""


def ler_evento(corpo: bytes) -> tuple[str, str, date]:
    """Devolve (id_evento, viagem_id, data_servico) ou lança EventoInvalido.

    A mensagem do EventoInvalido é um motivo fixo: nunca repete o que veio no corpo.
    """
    try:
        evento = json.loads(corpo)
    except (ValueError, UnicodeDecodeError):
        raise EventoInvalido("corpo que não é JSON") from None
    if not isinstance(evento, dict):
        raise EventoInvalido("corpo que não é um objeto")
    if evento.get("tipo") != TIPO_EVENTO:
        raise EventoInvalido("tipo de evento desconhecido")
    if evento.get("versao") != VERSAO_SUPORTADA or isinstance(evento.get("versao"), bool):
        raise EventoInvalido("versão do evento desconhecida")
    id_evento = evento.get("id_evento")
    if not isinstance(id_evento, str) or _FORMATO_UUID.fullmatch(id_evento.lower()) is None:
        raise EventoInvalido("id_evento inválido")
    dados_evento = evento.get("dados")
    if not isinstance(dados_evento, dict):
        raise EventoInvalido("dados em falta")
    viagem_id = dados_evento.get("viagem_id")
    if not rede.id_horario_valido(viagem_id):
        raise EventoInvalido("viagem_id inválido")
    data_servico = rede.data_valida(dados_evento.get("data_servico"))
    if data_servico is None:
        raise EventoInvalido("data_servico inválida")
    return str(uuid.UUID(id_evento)), viagem_id, data_servico


def _correlation_id(corpo: bytes) -> str | None:
    """O correlation_id do evento, para os logs (None se não houver um com o formato certo)."""
    try:
        valor = json.loads(corpo).get("correlation_id")
    except (ValueError, UnicodeDecodeError, AttributeError):
        return None
    return valor if isinstance(valor, str) and 0 < len(valor) <= 128 else None


class Consumidor:
    """O ciclo do consumidor. `tratar` processa uma mensagem; `correr` é a thread."""

    def __init__(self, url: str, contar=None, aleatorio=random.random):
        self._url = url
        # Procurado só quando é preciso, para os testes poderem trocar o repositório
        self._contar = contar
        self._aleatorio = aleatorio
        self._parar = threading.Event()
        self._thread = None
        self.falhas = 0

    def contar(self, *args):
        return (self._contar or repositorio.contar_validacao)(*args)

    def tratar(self, canal, entrega_tag, corpo: bytes) -> None:
        """Conta a mensagem e só depois a confirma; um erro na contagem sobe sem confirmar."""
        correlation_id = _correlation_id(corpo)
        try:
            id_evento, viagem_id, data_servico = ler_evento(corpo)
        except EventoInvalido as erro:
            logger.warning(
                "evento da lotação ignorado",
                extra={"dados": {"motivo": str(erro), "evento_correlation_id": correlation_id}},
            )
            canal.basic_ack(entrega_tag)
            return
        resultado = self.contar(id_evento, viagem_id, data_servico)  # o commit é aqui
        if resultado == repositorio.VIAGEM_DESCONHECIDA:
            logger.warning(
                "validação de uma viagem desconhecida ignorada",
                extra={"dados": {"viagem_id": viagem_id, "evento_correlation_id": correlation_id}},
            )
        else:
            logger.info(
                "validação contada na lotação"
                if resultado == repositorio.CONTADA
                else "evento repetido, a lotação não muda",
                extra={
                    "dados": {
                        "viagem_id": viagem_id,
                        "id_evento": id_evento,
                        "evento_correlation_id": correlation_id,
                    }
                },
            )
        canal.basic_ack(entrega_tag)

    def _espera_depois_de_falhar(self) -> float:
        base = min(ESPERA_MAXIMA_S, ESPERA_INICIAL_S * 2 ** (self.falhas - 1))
        return min(ESPERA_MAXIMA_S, base * (1 + 0.2 * self._aleatorio()))

    def _sessao(self) -> None:
        """Uma ligação: declara, consome até parar ou falhar. Fecha sempre a ligação."""
        parametros = pika.URLParameters(self._url)
        parametros.connection_attempts = 1
        parametros.socket_timeout = 5
        ligacao = pika.BlockingConnection(parametros)
        try:
            canal = ligacao.channel()
            canal.exchange_declare(envelope.EXCHANGE, "topic", durable=True)
            canal.queue_declare(FILA, durable=True)
            canal.queue_bind(FILA, envelope.EXCHANGE, ROUTING_KEY)
            canal.basic_qos(prefetch_count=PREFETCH)
            if self.falhas:
                logger.info(
                    "consumidor da lotação retomado", extra={"dados": {"tentativas": self.falhas}}
                )
            self.falhas = 0
            for metodo, _propriedades, corpo in canal.consume(
                FILA, inactivity_timeout=INATIVIDADE_S
            ):
                if self._parar.is_set():
                    break
                if metodo is not None:
                    self.tratar(canal, metodo.delivery_tag, corpo)
        finally:
            try:
                if ligacao.is_open:
                    ligacao.close()
            except Exception:  # a ligação já está perdida; fica por fechar
                pass

    def correr(self) -> None:
        while not self._parar.is_set():
            try:
                self._sessao()
            except Exception as erro:  # a thread nunca pode morrer
                self.falhas += 1
                espera = self._espera_depois_de_falhar()
                logger.warning(
                    "consumidor da lotação sem conseguir consumir: broker ou base em baixo",
                    extra={
                        "dados": {
                            "erro": type(erro).__name__,
                            "tentativa": self.falhas,
                            "espera_s": round(espera, 1),
                        }
                    },
                )
                self._parar.wait(espera)

    def iniciar(self) -> None:
        self._thread = threading.Thread(target=self.correr, name="consumidor-lotacao", daemon=True)
        self._thread.start()

    def parar(self, tempo: float = TEMPO_PARAR_S) -> None:
        self._parar.set()
        if self._thread is not None:
            self._thread.join(tempo)


def arrancar() -> Consumidor | None:
    """Arranca o consumidor se houver base e broker configurados (chamado no lifespan).

    Sem DATABASE_URL (memória) ou sem RABBITMQ_URL o serviço funciona na mesma (RNF-01): só
    não conta validações.
    """
    if not os.getenv("DATABASE_URL"):
        return None
    url_broker = os.getenv("RABBITMQ_URL")
    if not url_broker:
        logger.warning("sem RABBITMQ_URL: o consumidor da lotação não arranca")
        return None
    consumidor = Consumidor(url_broker)
    consumidor.iniciar()
    logger.info("consumidor da lotação arrancado")
    return consumidor
