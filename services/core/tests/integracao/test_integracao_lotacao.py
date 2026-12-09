"""RF-40 a RF-42 e RF-44: a lotação com o PostgreSQL e o RabbitMQ reais (#93).

Como o test_integracao_rabbitmq.py: precisa de TESTES_DATABASE_URL (senão são saltados) e de
TESTES_RABBITMQ_URL (com a base mas sem o broker, os testes do consumo falham). A fila do
consumidor (core.lotacao) é declarada e esvaziada pelo teste antes de publicar, e apagada no fim;
o broker de testes é descartável e só tem estes testes a usá-la.
"""

import json
import threading
import time
import uuid
from datetime import UTC, date, datetime

import pika
import psycopg
import pytest

from app import dados, envelope, lotacao, repositorio
from tests.integracao import apoio_rabbitmq as apoio

VIAGEM = "L1-U-0700"
DIA = date(2099, 1, 7)
DIA_TEXTO = DIA.isoformat()


def _evento(viagem_id=VIAGEM, data_servico=DIA_TEXTO):
    return envelope.novo(
        "bilhetes",
        "BilheteValidado",
        datetime(2099, 1, 7, 7, 5, tzinfo=UTC),
        {
            "validacao_id": str(uuid.uuid4()),
            "tipo_bilhete_id": "SIMPLES",
            "linha_id": "L1",
            "viagem_id": viagem_id,
            "data_servico": data_servico,
            "paragem_id": "P1",
            "validado_em": "2099-01-07T07:05:00Z",
        },
    )


class Broker:
    """Declara a fila do consumidor, publica na exchange e vê o que lá ficou."""

    def __init__(self, url):
        self.ligacao = pika.BlockingConnection(pika.URLParameters(url))
        self.canal = self.ligacao.channel()
        # Com confirmações, o basic_publish só devolve depois de o broker encaminhar a mensagem:
        # as contagens de `mensagens()` logo a seguir já a incluem (ou, sem fila ligada, não).
        self.canal.confirm_delivery()
        self.canal.exchange_declare(envelope.EXCHANGE, "topic", durable=True)
        # Os mesmos argumentos do consumidor: se forem diferentes, o broker recusa
        self.canal.queue_declare(lotacao.FILA, durable=True)
        self.canal.queue_bind(lotacao.FILA, envelope.EXCHANGE, lotacao.ROUTING_KEY)
        self.canal.queue_purge(lotacao.FILA)

    def publicar(self, corpo, chave=lotacao.ROUTING_KEY):
        if not isinstance(corpo, bytes):
            corpo = json.dumps(corpo).encode()
        self.canal.basic_publish(
            envelope.EXCHANGE,
            chave,
            corpo,
            pika.BasicProperties(delivery_mode=2, content_type="application/json"),
        )

    def mensagens(self):
        return self.canal.queue_declare(lotacao.FILA, passive=True).method.message_count

    def fechar(self):
        try:
            self.canal.queue_delete(lotacao.FILA)
        finally:
            self.ligacao.close()


@pytest.fixture
def broker():
    broker = Broker(apoio.url_broker())
    yield broker
    broker.fechar()


@pytest.fixture
def consumidor(base, broker):
    """Um consumidor real sobre o PostgreSQL de testes; pára no fim do teste."""
    instancia = lotacao.Consumidor(apoio.url_broker(), aleatorio=lambda: 0.0)
    yield instancia
    instancia.parar()


def _esperar(condicao, descricao):
    limite = time.monotonic() + apoio.LIMITE_S
    while not condicao() and time.monotonic() < limite:
        time.sleep(0.05)
    assert condicao(), f"passados {apoio.LIMITE_S} s: {descricao}"


def _ocupacao(base, viagem=VIAGEM, dia=DIA):
    linhas = base.sql(
        "SELECT ocupacao FROM ocupacao_viagens WHERE viagem_id = %s AND data_servico = %s",
        (viagem, dia),
    )
    return linhas[0][0] if linhas else 0


def _processados(base):
    return base.valor("SELECT count(*) FROM eventos_processados")


# ---- RF-41: o consumo com o RabbitMQ real ----


def test_rf41_consome_o_bilhete_validado_e_aumenta_a_ocupacao(base, broker, consumidor):
    for _ in range(3):
        broker.publicar(_evento())
    broker.publicar(_evento(data_servico="2099-01-08"))
    consumidor.iniciar()
    _esperar(lambda: _ocupacao(base) == 3, "a ocupação do dia 7 devia ser 3")
    _esperar(lambda: _ocupacao(base, dia=date(2099, 1, 8)) == 1, "a do dia 8 devia ser 1")
    _esperar(lambda: broker.mensagens() == 0, "a fila devia ficar vazia (tudo confirmado)")
    assert _processados(base) == 4


def test_rf41_fila_duravel_ligada_so_a_routing_key_do_bilhete_validado(base, broker):
    broker.publicar(_evento(), chave="bilhetes.bilhete.emitido")  # não é para esta fila
    assert broker.mensagens() == 0
    broker.publicar(_evento())
    # a contagem do broker pode atrasar-se um instante: espera (com limite) e confirma o valor exato
    _esperar(lambda: broker.mensagens() >= 1, "a mensagem devia chegar à fila")
    assert broker.mensagens() == 1
    # declarar outra vez com durable=True: o broker recusa se a fila não for durável
    broker.canal.queue_declare(lotacao.FILA, durable=True)


def test_rf41_mensagem_malformada_e_de_outra_versao_sao_confirmadas_sem_contar(
    base, broker, consumidor
):
    broker.publicar(b"nao e json")
    broker.publicar({**_evento(), "versao": 2})
    broker.publicar({**_evento(), "dados": {"viagem_id": "x y", "data_servico": "2099-01-07"}})
    broker.publicar(_evento())  # depois delas, a boa continua a contar
    consumidor.iniciar()
    _esperar(lambda: _ocupacao(base) == 1, "o evento bom devia contar")
    _esperar(lambda: broker.mensagens() == 0, "as más também se confirmam (sem ciclo)")
    assert _processados(base) == 1


def test_rf41_viagem_desconhecida_e_ignorada_mas_o_evento_fica_processado(
    base, broker, consumidor
):
    broker.publicar(_evento(viagem_id="NAO-EXISTE"))
    consumidor.iniciar()
    _esperar(lambda: broker.mensagens() == 0 and _processados(base) == 1, "devia ser tratado")
    assert base.valor("SELECT count(*) FROM ocupacao_viagens") == 0


def test_rf41_com_a_base_em_baixo_a_mensagem_nao_e_confirmada_e_volta_a_ser_contada(
    base, broker, consumidor, monkeypatch
):
    original = repositorio.contar_validacao
    avariada = threading.Event()
    avariada.set()

    def contar(*args):
        if avariada.is_set():
            raise psycopg.OperationalError("base de dados em baixo (simulada)")
        return original(*args)

    monkeypatch.setattr(repositorio, "contar_validacao", contar)
    broker.publicar(_evento())
    consumidor.iniciar()
    _esperar(lambda: consumidor.falhas >= 1, "o consumidor devia registar a falha")
    assert _ocupacao(base) == 0  # nada confirmado, nada contado
    avariada.clear()
    _esperar(lambda: _ocupacao(base) == 1, "a mensagem devia ser entregue de novo e contar")
    _esperar(lambda: broker.mensagens() == 0, "agora sim, confirmada")
    assert _processados(base) == 1


# ---- RF-44: eventos repetidos ----


def test_rf44_o_mesmo_evento_entregue_duas_vezes_conta_uma_so(base, broker, consumidor):
    evento = _evento()
    broker.publicar(evento)
    broker.publicar(evento)  # a entrega pelo menos uma vez pode repeti-lo
    broker.publicar(_evento())
    consumidor.iniciar()
    _esperar(lambda: _ocupacao(base) == 2, "dois eventos diferentes: ocupação 2")
    _esperar(lambda: broker.mensagens() == 0, "a repetição também é confirmada")
    assert _ocupacao(base) == 2
    assert _processados(base) == 2


def test_rf44_pedidos_ao_mesmo_tempo_com_o_mesmo_id_evento_contam_uma_vez(base):
    evento = _evento()
    resultados = []

    def contar():
        resultados.append(repositorio.contar_validacao(evento["id_evento"], VIAGEM, DIA))

    fios = [threading.Thread(target=contar) for _ in range(8)]
    for fio in fios:
        fio.start()
    for fio in fios:
        fio.join(apoio.LIMITE_S)
    assert sorted(resultados) == [repositorio.CONTADA] + [repositorio.REPETIDA] * 7
    assert _ocupacao(base) == 1


def test_rf41_validacoes_diferentes_ao_mesmo_tempo_somam_todas(base):
    def contar():
        repositorio.contar_validacao(str(uuid.uuid4()), VIAGEM, DIA)

    fios = [threading.Thread(target=contar) for _ in range(10)]
    for fio in fios:
        fio.start()
    for fio in fios:
        fio.join(apoio.LIMITE_S)
    assert _ocupacao(base) == 10


def test_rf44_viagem_desconhecida_no_repositorio_regista_o_evento_sem_ocupacao(base):
    id_evento = str(uuid.uuid4())
    resultado = repositorio.contar_validacao(id_evento, "NAO-EXISTE", DIA)
    assert resultado == repositorio.VIAGEM_DESCONHECIDA
    assert repositorio.contar_validacao(id_evento, "NAO-EXISTE", DIA) == repositorio.REPETIDA
    assert _processados(base) == 1


# ---- RF-40 e RF-42 na base ----


def test_rf40_capacidade_da_viagem_na_base_por_omissao_criacao_e_alteracao(base):
    assert base.valor("SELECT capacidade FROM viagens WHERE id = %s", (VIAGEM,)) == 80
    nova = {
        "id": "V9",
        "linha_id": "L1",
        "tipo_dia_id": "util",
        "horas": [425, 435, 450],
        "capacidade": 55,
    }
    assert repositorio.criar_viagem(nova)["capacidade"] == 55
    assert base.valor("SELECT capacidade FROM viagens WHERE id = 'V9'") == 55
    viagem, mudou = repositorio.alterar_viagem(VIAGEM, {"capacidade": 120})
    assert (viagem["capacidade"], mudou) == (120, True)
    assert base.valor("SELECT capacidade FROM viagens WHERE id = %s", (VIAGEM,)) == 120
    [evento] = base.sql(
        "SELECT conteudo->'dados' FROM outbox WHERE conteudo->'dados'->>'acao' = 'viagem_alterada'"
    )
    assert evento[0]["campos"] == ["capacidade"]
    _, mudou = repositorio.alterar_viagem(VIAGEM, {"capacidade": 120})
    assert mudou is False


def test_rf40_a_base_recusa_capacidade_zero(base):
    with pytest.raises(psycopg.errors.CheckViolation):
        base.sql("UPDATE viagens SET capacidade = 0 WHERE id = %s", (VIAGEM,))


def test_rf42_consulta_da_ocupacao_na_base_e_em_memoria_da_o_mesmo(dois_modos, base):
    for _ in range(3):
        repositorio.contar_validacao(str(uuid.uuid4()), VIAGEM, DIA)
    # em memória conta-se à parte, com os mesmos eventos
    dados.OCUPACAO = {(VIAGEM, DIA): 3}
    dois_modos(repositorio.alterar_viagem, VIAGEM, {"capacidade": 2})
    memoria, bd = dois_modos(repositorio.obter_ocupacao, VIAGEM, DIA)
    assert memoria == bd
    assert bd["ocupacao"] == 3 and bd["disponivel"] == 0 and bd["capacidade"] == 2
    memoria, bd = dois_modos(repositorio.obter_ocupacao, VIAGEM, date(2099, 1, 9))
    assert memoria == bd and bd["ocupacao"] == 0


def test_rf42_viagem_inexistente_na_base_da_recurso_nao_encontrado(base):
    with pytest.raises(repositorio.RecursoNaoEncontrado):
        repositorio.obter_ocupacao("NAO-EXISTE", DIA)


def test_rf43_o_nivel_na_base_e_em_memoria_e_o_mesmo(dois_modos, base):
    from app import lotacao

    for _ in range(3):
        repositorio.contar_validacao(str(uuid.uuid4()), VIAGEM, DIA)
    dados.OCUPACAO = {(VIAGEM, DIA): 3}
    # capacidade 4: 75 % (media); capacidade 3: 100 % (alta); capacidade 10: 30 % (baixa)
    for capacidade, nivel in [(4, "media"), (3, "alta"), (10, "baixa")]:
        dois_modos(repositorio.alterar_viagem, VIAGEM, {"capacidade": capacidade})
        memoria, bd = dois_modos(repositorio.obter_ocupacao, VIAGEM, DIA)
        assert memoria == bd
        assert lotacao.nivel_de_lotacao(bd["ocupacao"], bd["capacidade"]) == nivel
