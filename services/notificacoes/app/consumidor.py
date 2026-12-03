"""Consumidor dos eventos do Core: as notificações (RF-60 a RF-62; #96).

Uma thread do próprio serviço (arranca no lifespan do main.py, como a lotação do Core), com a
fila durável `notificacoes.eventos` ligada a `core.perturbacao.alterada`,
`core.horario.alterado` e `core.rede.alterada` da exchange `metro.eventos`
(docs/convencao-eventos.md). Para cada mensagem:

1. lê e valida o evento; malformado, de outro tipo ou de uma versão que não conhece: aviso (só o
   motivo e o correlation_id, nunca o corpo) e ack, para não ficar em ciclo;
2. determina os alvos das subscrições (RF-60), com o Core para as indiretas;
3. notifica com repositorio.notificar, numa só transação (RF-61, RF-62);
4. só DEPOIS do commit confirma a mensagem (ack manual). Se a base ou o Core falharem, a
   mensagem não é confirmada: a ligação fecha-se, o broker devolve-a e, passada a espera, é
   entregue outra vez (pelo menos uma vez; a idempotência é o UNIQUE do passo 3).

Ligação perdida: espera crescente 1, 2, 4… até 60 s (com até +20% ao acaso). Com o broker em
baixo as Notificações respondem na mesma (RNF-01). Os logs nunca levam o RABBITMQ_URL, o texto
dos erros nem IDs de passageiros: só a classe do erro e contagens.
"""

import logging
import os
import random
import threading

import pika

from app import clientecore, eventos, repositorio

logger = logging.getLogger(__name__)
logging.getLogger("pika").setLevel(logging.CRITICAL)

EXCHANGE = "metro.eventos"
FILA = "notificacoes.eventos"
PREFETCH = 10
ESPERA_INICIAL_S = 1.0
ESPERA_MAXIMA_S = 60.0
INATIVIDADE_S = 1.0  # de quanto em quanto tempo o ciclo vê se tem de parar
TEMPO_PARAR_S = 5.0


def resolver_alvos(evento: eventos.Evento, core=clientecore) -> list[tuple[str, str]]:
    """RF-60: os pares (tipo, alvo_id) cujas subscrições ativas o evento afeta.

    Os diretos vêm no evento. Os indirectos pedem-se ao Core (CoreIndisponivel sobe, sem ack):
    uma perturbação numa paragem afeta quem subscreve uma linha que passa nela; numa linha,
    quem subscreve uma viagem dessa linha (as de hoje).
    """
    alvos = list(evento.alvos)
    if evento.paragem_com_linhas:
        for linha in core.linhas_da_paragem(evento.paragem_com_linhas, evento.correlation_id):
            alvos.append(("linha", linha))
    if evento.linha_com_viagens:
        for viagem in core.viagens_da_linha(evento.linha_com_viagens, evento.correlation_id):
            alvos.append(("viagem", viagem))
    return list(dict.fromkeys(alvos))


class Consumidor:
    """O ciclo do consumidor. `tratar` processa uma mensagem; `correr` é a thread."""

    def __init__(self, url: str, notificar=None, core=None, aleatorio=random.random):
        self._url = url
        # Procurados só quando são precisos, para os testes poderem trocar o repositório e o Core
        self._notificar = notificar
        self._core = core
        self._aleatorio = aleatorio
        self._parar = threading.Event()
        self._thread = None
        self.falhas = 0

    def tratar(self, canal, entrega_tag, corpo: bytes) -> None:
        """Notifica e só depois confirma; um erro (base ou Core) sobe sem confirmar."""
        try:
            evento = eventos.ler_evento(corpo)
        except eventos.EventoInvalido as erro:
            logger.warning(
                "evento das notificações ignorado",
                extra={
                    "dados": {
                        "motivo": str(erro),
                        "evento_correlation_id": eventos.correlation_id_de(corpo),
                    }
                },
            )
            canal.basic_ack(entrega_tag)
            return
        alvos = resolver_alvos(evento, self._core or clientecore)
        novas = (self._notificar or repositorio.notificar)(evento, alvos)  # o commit é aqui
        logger.info(
            "evento tratado pelas notificações",
            extra={
                "dados": {
                    "id_evento": evento.id_evento,
                    "tipo_evento": evento.tipo_evento,
                    "novas": novas,
                    "evento_correlation_id": evento.correlation_id,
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
            canal.exchange_declare(EXCHANGE, "topic", durable=True)
            canal.queue_declare(FILA, durable=True)
            for chave in eventos.ROUTING_KEYS:
                canal.queue_bind(FILA, EXCHANGE, chave)
            canal.basic_qos(prefetch_count=PREFETCH)
            if self.falhas:
                logger.info(
                    "consumidor das notificações retomado",
                    extra={"dados": {"tentativas": self.falhas}},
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
                    "consumidor das notificações sem conseguir consumir: broker, base ou Core "
                    "em baixo",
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
        self._thread = threading.Thread(
            target=self.correr, name="consumidor-notificacoes", daemon=True
        )
        self._thread.start()

    def parar(self, tempo: float = TEMPO_PARAR_S) -> None:
        self._parar.set()
        if self._thread is not None:
            self._thread.join(tempo)


def arrancar() -> Consumidor | None:
    """Arranca o consumidor se houver base e broker configurados (chamado no lifespan).

    Sem DATABASE_URL (memória) ou sem RABBITMQ_URL o serviço funciona na mesma (RNF-01): só
    não envia notificações.
    """
    if not os.getenv("DATABASE_URL"):
        return None
    url_broker = os.getenv("RABBITMQ_URL")
    if not url_broker:
        logger.warning("sem RABBITMQ_URL: o consumidor das notificações não arranca")
        return None
    consumidor = Consumidor(url_broker)
    consumidor.iniciar()
    logger.info("consumidor das notificações arrancado")
    return consumidor
