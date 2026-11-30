"""RF-22, RNF-04 contra um PostgreSQL real: o BilheteEmitido no outbox, na transação da compra.

Cada teste começa com o esquema recriado pelos scripts de deploy/dev/init-db-bilhetes (o
04-outbox.sql cria a tabela). Os testes de concorrência têm tempo máximo (LIMITE_S) no
Barrier e nos join: falham, nunca ficam pendurados. A publicação no RabbitMQ está em
test_integracao_rabbitmq.py.
"""

import os
import threading
import uuid

import pytest
from fastapi.testclient import TestClient

from app import dados, pagamento, repositorio
from app.main import app
from app.pagamento import PagamentoRecusado
from app.repositorio import ChaveReutilizada
from tests.conftest import SUB_PASSAGEIRO
from tests.integracao.base_testes import LIMITE_S, Base

cliente = TestClient(app)

CHAVE = "chave-integracao-outbox-01"


def _comprar(tipo_id="SIMPLES", chave=CHAVE, falha=False):
    return repositorio.comprar_bilhete(SUB_PASSAGEIRO, chave, tipo_id, falha)


def _outbox(base):
    return base.sql("SELECT evento_id, tipo, conteudo, publicado_em FROM outbox ORDER BY criado_em")


def test_rf22_compra_escreve_uma_linha_no_outbox(base, relogio):
    bilhete, criado = _comprar("DEZ_VIAGENS")
    assert criado is True
    [(evento_id, tipo, conteudo, publicado_em)] = _outbox(base)
    assert tipo == "BilheteEmitido"
    assert publicado_em is None
    assert str(evento_id) == conteudo["id_evento"]
    assert uuid.UUID(conteudo["id_evento"]).version == 4
    assert conteudo["tipo"] == "BilheteEmitido"
    assert conteudo["versao"] == 1
    assert conteudo["origem"] == "bilhetes"
    assert conteudo["ocorrido_em"] == "2026-12-01T09:00:00Z"
    assert uuid.UUID(conteudo["correlation_id"])  # fora de um pedido: um novo
    assert conteudo["dados"] == {
        "bilhete_id": bilhete["id"],
        "tipo_bilhete_id": "DEZ_VIAGENS",
        "preco_pago_centimos": 1200,
    }


def test_rf22_correlation_id_do_pedido_na_linha_do_outbox(base, passageiro):
    resposta = cliente.post(
        "/bilhetes",
        json={"tipo_id": "SIMPLES"},
        headers={**passageiro, "Idempotency-Key": CHAVE, "X-Correlation-ID": "compra-na-base"},
    )
    assert resposta.status_code == 201, resposta.text
    [(_, _, conteudo, _)] = _outbox(base)
    assert conteudo["correlation_id"] == "compra-na-base"


def test_rf22_mesmo_evento_em_memoria_e_na_base(dois_modos, relogio):
    """O tipo e os dados do evento são os mesmos nos dois modos (o id e o correlation_id não)."""

    def comprar_e_ler_o_evento():
        _comprar("MENSAL")
        url = os.getenv("DATABASE_URL")
        if url:
            [(tipo, conteudo)] = Base(url).sql("SELECT tipo, conteudo FROM outbox")
        else:
            [linha] = dados.OUTBOX
            tipo, conteudo = linha["tipo"], linha["conteudo"]
        return tipo, conteudo["ocorrido_em"], conteudo["dados"]

    em_memoria, na_base = dois_modos(comprar_e_ler_o_evento)
    assert em_memoria == na_base
    assert em_memoria[0] == "BilheteEmitido"


def test_rf23_repeticao_e_chave_reutilizada_nao_escrevem(base):
    _comprar()
    _, criado = _comprar()
    assert criado is False
    with pytest.raises(ChaveReutilizada):
        _comprar("DIARIO")
    assert len(_outbox(base)) == 1


def test_a10_pagamento_recusado_nao_escreve_no_outbox(base, monkeypatch):
    monkeypatch.setenv(pagamento.VARIAVEL_FALHA, "1")
    with pytest.raises(PagamentoRecusado):
        _comprar(falha=True)
    assert _outbox(base) == []
    assert base.valor("SELECT count(*) FROM bilhetes") == 0


def test_rf22_rollback_tira_o_bilhete_e_a_linha_do_outbox(base, monkeypatch):
    """O evento é escrito e a transação falha a seguir: não fica nem o bilhete nem a linha."""
    original = repositorio._depois_de_emitir

    def escrever_e_falhar(ligacao, bilhete):
        original(ligacao, bilhete)
        raise RuntimeError("falha depois de escrever o evento")

    monkeypatch.setattr(repositorio, "_depois_de_emitir", escrever_e_falhar)
    with pytest.raises(RuntimeError):
        _comprar()
    assert _outbox(base) == []
    assert base.valor("SELECT count(*) FROM bilhetes") == 0


def test_rnf03_compras_iguais_em_paralelo_um_bilhete_e_um_evento(base):
    fios_n = 8
    barreira = threading.Barrier(fios_n, timeout=LIMITE_S)
    resultados = [None] * fios_n

    def correr(indice):
        try:
            barreira.wait()
            resultados[indice] = _comprar()
        except Exception as erro:  # o teste decide (inclui BrokenBarrierError)
            resultados[indice] = erro

    fios = [threading.Thread(target=correr, args=(i,), daemon=True) for i in range(fios_n)]
    for fio in fios:
        fio.start()
    for fio in fios:
        fio.join(LIMITE_S)
    if any(fio.is_alive() for fio in fios):
        pytest.fail(f"Uma compra não terminou em {LIMITE_S} s", pytrace=False)
    assert all(isinstance(r, tuple) for r in resultados), resultados
    [(_, _, conteudo, _)] = _outbox(base)
    assert conteudo["dados"]["bilhete_id"] == resultados[0][0]["id"]
