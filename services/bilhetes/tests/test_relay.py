"""RNF-04, RNF-01: relay do outbox, sem broker real.

Cópia igual no Core e no Bilhetes, como o app/relay.py que testa (scripts/verificar-copias.sh):
o tipo do evento e a routing key vêm do app/eventos.py de cada serviço, e cada serviço testa o
seu ROUTING_KEYS à parte (test_rf13_outbox.py no Core, test_rf22_bilhete_emitido.py no
Bilhetes).

O outbox é o de memória (OutboxMemoria sobre dados.OUTBOX) e o broker é um publicador falso,
exceto no teste dos logs, que usa o PublicadorRabbit contra uma porta fechada. O relay contra
o PostgreSQL e o RabbitMQ reais está em tests/integracao/test_integracao_rabbitmq.py.
"""

import io
import json
import logging
import time

import pika
import pytest
from fastapi.testclient import TestClient
from pika.exceptions import AMQPConnectionError, NackError

from app import dados, eventos, relay
from app.main import app
from app.observabilidade import FormatadorJSON
from app.relay import OutboxMemoria, PublicadorRabbit, Relay, publicar_lote

# O primeiro tipo de evento do serviço (PerturbacaoAlterada no Core, BilheteEmitido no Bilhetes)
TIPO = next(iter(eventos.ROUTING_KEYS))


def _linha(numero):
    evento_id = f"00000000-0000-4000-8000-{numero:012d}"
    return {
        "evento_id": evento_id,
        "tipo": TIPO,
        "conteudo": {
            "id_evento": evento_id,
            "tipo": TIPO,
            "versao": 1,
            "ocorrido_em": "2026-12-02T08:00:00Z",
            "origem": eventos.ORIGEM,
            "correlation_id": f"pedido-{numero}",
            "dados": {"numero": numero},
        },
        "publicado_em": None,
    }


def _por_publicar():
    return [linha["evento_id"] for linha in dados.OUTBOX if linha["publicado_em"] is None]


class PublicadorFalso:
    """Broker falso: `em_baixo` faz o ligar falhar; `recusar` dá NackError nesses IDs.

    Em cada publicação confirma que a linha ainda não estava marcada (o relay só marca depois
    do ack).
    """

    def __init__(self):
        self.ligado = False
        self.em_baixo = False
        self.recusar = set()
        self.publicadas = []
        self.ligacoes = 0

    def ligar(self):
        if self.em_baixo:
            raise AMQPConnectionError("broker em baixo")
        self.ligado = True
        self.ligacoes += 1

    def publicar(self, linha):
        assert linha["publicado_em"] is None, "marcada antes da confirmação"
        if self.em_baixo:
            self.ligado = False
            raise AMQPConnectionError("ligação perdida")
        if linha["evento_id"] in self.recusar:
            raise NackError([])
        self.publicadas.append(linha["evento_id"])

    def esperar(self, segundos):
        time.sleep(min(segundos, 0.01))

    def fechar(self):
        self.ligado = False


@pytest.fixture
def publicador():
    return PublicadorFalso()


@pytest.fixture
def relay_memoria(publicador):
    return Relay(OutboxMemoria(), publicador, aleatorio=lambda: 0.0)


def test_rnf04_relay_publica_e_marca_depois_da_confirmacao(relay_memoria, publicador):
    dados.OUTBOX.extend(_linha(n) for n in range(3))
    assert relay_memoria.passo() == relay.INTERVALO_S
    assert publicador.publicadas == [_linha(n)["evento_id"] for n in range(3)]
    assert _por_publicar() == []
    # Já publicadas: um passo seguinte não as volta a enviar
    relay_memoria.passo()
    assert len(publicador.publicadas) == 3


def test_rnf04_relay_publica_por_ordem_e_em_lotes(publicador):
    dados.OUTBOX.extend(_linha(n) for n in range(5))
    relay_lotes = Relay(OutboxMemoria(), publicador, limite=2)
    assert relay_lotes.passo() == 0.0  # lote cheio: segue logo
    assert _por_publicar() == [_linha(n)["evento_id"] for n in range(2, 5)]
    relay_lotes.passo()
    assert relay_lotes.passo() == relay.INTERVALO_S
    assert publicador.publicadas == [_linha(n)["evento_id"] for n in range(5)]


def test_rnf04_relay_com_nack_a_meio_marca_so_as_confirmadas(relay_memoria, publicador):
    dados.OUTBOX.extend(_linha(n) for n in range(3))
    publicador.recusar = {_linha(1)["evento_id"]}
    assert relay_memoria.passo() == relay.ESPERA_INICIAL_S
    assert _por_publicar() == [_linha(1)["evento_id"], _linha(2)["evento_id"]]
    publicador.recusar = set()
    relay_memoria.passo()
    assert _por_publicar() == []
    assert publicador.publicadas == [_linha(n)["evento_id"] for n in range(3)]


def test_rnf04_publicar_lote_relanca_o_erro_depois_de_marcar(publicador):
    dados.OUTBOX.extend(_linha(n) for n in range(2))
    publicador.ligado = True
    publicador.recusar = {_linha(1)["evento_id"]}
    with pytest.raises(NackError):
        publicar_lote(OutboxMemoria(), publicador)
    assert _por_publicar() == [_linha(1)["evento_id"]]


def test_rnf01_broker_em_baixo_nada_se_perde_e_a_espera_cresce(relay_memoria, publicador):
    dados.OUTBOX.extend(_linha(n) for n in range(2))
    publicador.em_baixo = True
    esperas = [relay_memoria.passo() for _ in range(9)]
    assert esperas == [1.0, 2.0, 4.0, 8.0, 16.0, 32.0, 60.0, 60.0, 60.0]
    assert len(_por_publicar()) == 2
    assert publicador.publicadas == []
    # O broker volta: sai tudo e a espera volta ao início
    publicador.em_baixo = False
    assert relay_memoria.passo() == relay.INTERVALO_S
    assert _por_publicar() == []
    assert relay_memoria.falhas == 0
    publicador.em_baixo = True
    assert relay_memoria.passo() == relay.ESPERA_INICIAL_S


def test_rnf01_broker_cai_a_meio_do_lote(relay_memoria, publicador):
    dados.OUTBOX.extend(_linha(n) for n in range(2))
    relay_memoria.passo()
    dados.OUTBOX.append(_linha(2))
    publicador.em_baixo = True
    relay_memoria.passo()
    assert _por_publicar() == [_linha(2)["evento_id"]]
    assert publicador.ligado is False
    publicador.em_baixo = False
    relay_memoria.passo()
    assert _por_publicar() == []
    assert publicador.ligacoes == 2


def test_rnf01_a_espera_tem_uma_parte_ao_acaso_limitada(publicador):
    publicador.em_baixo = True
    relay_acaso = Relay(OutboxMemoria(), publicador, aleatorio=lambda: 1.0)
    esperas = [relay_acaso.passo() for _ in range(8)]
    assert esperas[0] == pytest.approx(1.2)
    assert esperas[1] == pytest.approx(2.4)
    assert max(esperas) == relay.ESPERA_MAXIMA_S


def test_rnf01_erro_da_base_tambem_espera_e_nao_mata_o_relay(publicador):
    class OutboxEmBaixo:
        def reservar(self, _limite):
            raise relay.psycopg.OperationalError("base em baixo")

    relay_sem_base = Relay(OutboxEmBaixo(), publicador, aleatorio=lambda: 0.0)
    assert relay_sem_base.passo() == relay.ESPERA_INICIAL_S
    assert relay_sem_base.passo() == 2.0


def _capturar_logs():
    fluxo = io.StringIO()
    tratador = logging.StreamHandler(fluxo)
    tratador.setFormatter(FormatadorJSON("relay-testes"))
    raiz = logging.getLogger()
    raiz.addHandler(tratador)
    nivel = raiz.level
    raiz.setLevel(logging.DEBUG)
    return fluxo, lambda: (raiz.removeHandler(tratador), raiz.setLevel(nivel))


def test_rnf11_logs_do_broker_em_baixo_sem_url_nem_password():
    # Porta 1 do loopback: ligação recusada logo, com o pika verdadeiro
    url = "amqp://utilizador-relay:password-que-nao-aparece@127.0.0.1:1/"
    dados.OUTBOX.append(_linha(1))
    fluxo, repor = _capturar_logs()
    try:
        relay_real = Relay(OutboxMemoria(), PublicadorRabbit(url), aleatorio=lambda: 0.0)
        assert relay_real.passo() == relay.ESPERA_INICIAL_S
    finally:
        repor()
    texto = fluxo.getvalue()
    linhas = [json.loads(linha) for linha in texto.splitlines()]
    avisos = [linha for linha in linhas if linha["logger"] == "app.relay"]
    assert [aviso["nivel"] for aviso in avisos] == ["WARNING"]
    assert avisos[0]["componente"] == "broker"
    assert avisos[0]["erro"] == "AMQPConnectionError"
    for proibido in ("password-que-nao-aparece", "utilizador-relay", "amqp://", "127.0.0.1"):
        assert proibido not in texto
    assert _por_publicar() == [_linha(1)["evento_id"]]


def test_rnf01_relay_retomado_fica_nos_logs(relay_memoria, publicador, caplog):
    publicador.em_baixo = True
    relay_memoria.passo()
    publicador.em_baixo = False
    dados.OUTBOX.append(_linha(1))
    caplog.clear()
    with caplog.at_level(logging.INFO, logger="app.relay"):
        relay_memoria.passo()
    assert [r.getMessage() for r in caplog.records] == [
        "relay do outbox retomado",
        "eventos publicados",
    ]


# PublicadorRabbit com uma ligação falsa: exchange, confirms e propriedades AMQP


class CanalFalso:
    def __init__(self):
        self.chamadas = []

    def confirm_delivery(self):
        self.chamadas.append(("confirm_delivery",))

    def exchange_declare(self, *args, **kwargs):
        self.chamadas.append(("exchange_declare", args, kwargs))

    def basic_publish(self, *args, **kwargs):
        self.chamadas.append(("basic_publish", args, kwargs))


class LigacaoFalsa:
    def __init__(self, parametros):
        self.parametros = parametros
        self.canal = CanalFalso()
        self.is_open = True
        self.esperas = []

    def channel(self):
        return self.canal

    def process_data_events(self, time_limit):
        self.esperas.append(time_limit)

    def close(self):
        self.is_open = False


@pytest.fixture
def ligacoes(monkeypatch):
    criadas = []

    def criar(parametros):
        criadas.append(LigacaoFalsa(parametros))
        return criadas[-1]

    monkeypatch.setattr(relay.pika, "BlockingConnection", criar)
    return criadas


def test_rnf04_publicador_declara_a_exchange_com_confirms_e_sem_filas(ligacoes):
    publicador = PublicadorRabbit("amqp://u:p@rabbitmq:5672/")
    assert publicador.ligado is False
    publicador.ligar()
    [ligacao] = ligacoes
    assert publicador.ligado is True
    assert ligacao.parametros.host == "rabbitmq"
    assert ligacao.parametros.connection_attempts == 1
    assert ligacao.canal.chamadas == [
        ("confirm_delivery",),
        ("exchange_declare", ("metro.eventos", "topic"), {"durable": True}),
    ]
    publicador.esperar(0.5)
    assert ligacao.esperas == [0.5]
    publicador.fechar()
    assert ligacao.is_open is False
    assert publicador.ligado is False
    publicador.fechar()  # fechar duas vezes não dá erro


def test_rnf04_publicador_mensagem_persistente_com_as_propriedades_da_convencao(ligacoes):
    publicador = PublicadorRabbit("amqp://u:p@rabbitmq:5672/")
    publicador.ligar()
    linha = _linha(7)
    linha["conteudo"]["dados"]["descricao"] = "Obras na Estação"
    publicador.publicar(linha)
    _, (exchange, routing_key, corpo, propriedades), _ = ligacoes[0].canal.chamadas[-1]
    assert exchange == "metro.eventos"
    # O valor literal de cada serviço é testado à parte (ver o docstring do módulo)
    assert routing_key == eventos.ROUTING_KEYS[TIPO]
    assert json.loads(corpo.decode("utf-8")) == linha["conteudo"]
    assert "Obras na Estação".encode() in corpo
    assert propriedades.delivery_mode == pika.DeliveryMode.Persistent.value
    assert propriedades.content_type == "application/json"
    assert propriedades.message_id == linha["evento_id"]
    assert propriedades.correlation_id == "pedido-7"
    assert propriedades.type == TIPO


# Arranque do relay (lifespan) e a thread


def test_rnf01_sem_rabbitmq_url_o_relay_nao_arranca_e_avisa(monkeypatch, caplog):
    monkeypatch.setenv("DATABASE_URL", "postgresql://falso")
    monkeypatch.delenv("RABBITMQ_URL", raising=False)
    with caplog.at_level(logging.WARNING, logger="app.relay"):
        assert relay.arrancar() is None
    assert "sem RABBITMQ_URL" in caplog.text


def test_rnf04_sem_base_de_dados_o_relay_nao_arranca(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("RABBITMQ_URL", "amqp://u:p@rabbitmq:5672/")
    assert relay.arrancar() is None


def test_rnf01_servico_arranca_e_responde_sem_broker(monkeypatch):
    """O lifespan corre (TestClient como context manager) e o /health não depende do broker."""
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with TestClient(app) as cliente:
        assert cliente.get("/health").json() == {"status": "ok"}


def test_rnf04_arrancar_inicia_a_thread_e_parar_termina(monkeypatch):
    criados = []

    class RelayFalso:
        def __init__(self, outbox, publicador):
            self.outbox, self.publicador = outbox, publicador
            self.iniciado = False
            criados.append(self)

        def iniciar(self):
            self.iniciado = True

    monkeypatch.setenv("DATABASE_URL", "postgresql://falso")
    monkeypatch.setenv("RABBITMQ_URL", "amqp://u:p@rabbitmq:5672/")
    monkeypatch.setattr(relay, "Relay", RelayFalso)
    instancia = relay.arrancar()
    assert instancia is criados[0]
    assert instancia.iniciado is True
    assert isinstance(instancia.outbox, relay.OutboxPostgres)
    assert isinstance(instancia.publicador, PublicadorRabbit)


def test_rnf04_thread_do_relay_publica_e_para(publicador):
    dados.OUTBOX.extend(_linha(n) for n in range(3))
    relay_thread = Relay(OutboxMemoria(), publicador)
    relay_thread.iniciar()
    try:
        limite = time.monotonic() + 15
        while _por_publicar() and time.monotonic() < limite:
            time.sleep(0.01)
        assert _por_publicar() == []
    finally:
        relay_thread.parar()
    assert not relay_thread._thread.is_alive()
    assert publicador.ligado is False


def test_rnf01_thread_com_broker_em_baixo_para_sem_esperar_o_fim_da_espera(publicador):
    publicador.em_baixo = True
    relay_thread = Relay(OutboxMemoria(), publicador, aleatorio=lambda: 0.0)
    relay_thread.iniciar()
    limite = time.monotonic() + 15
    while relay_thread.falhas == 0 and time.monotonic() < limite:
        time.sleep(0.01)
    inicio = time.monotonic()
    relay_thread.parar()
    assert not relay_thread._thread.is_alive()
    assert time.monotonic() - inicio < relay.ESPERA_INICIAL_S + 0.5


def test_rnf04_ligacao_perdida_durante_a_espera_fecha_e_volta_a_ligar(publicador):
    relay_espera = Relay(OutboxMemoria(), publicador)
    publicador.ligado = True

    def falhar(_segundos):
        raise AMQPConnectionError("perdida")

    publicador.esperar = falhar
    relay_espera._parar.set()  # não fica à espera do Event
    relay_espera._dormir(0.01)
    assert publicador.ligado is False
