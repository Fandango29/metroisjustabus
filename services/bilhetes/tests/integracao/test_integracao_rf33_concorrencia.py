"""RF-33, RNF-03 contra um PostgreSQL real: validações do mesmo bilhete ao mesmo tempo.

O bilhete é lido com FOR UPDATE: dois pedidos sobre o mesmo bilhete ficam em série. A mesma chave
noutro bilhete é travada pelo UNIQUE (validador_id, chave_idempotencia) com ON CONFLICT. Os
tempos máximos (LIMITE_S, 15 s) estão no Barrier e nos join: os testes falham, nunca ficam
pendurados.
"""

import threading

import psycopg
import pytest

from app import repositorio
from tests.apoio_validacao import comprar, pedido_lido
from tests.conftest import SUB_VALIDADOR
from tests.integracao.base_testes import LIMITE_S


def _em_paralelo(*tarefas):
    """Corre as tarefas ao mesmo tempo (Barrier); devolve o resultado ou a exceção de cada."""
    barreira = threading.Barrier(len(tarefas), timeout=LIMITE_S)
    resultados = [None] * len(tarefas)

    def correr(indice, tarefa):
        try:
            barreira.wait()
            resultados[indice] = tarefa()
        except Exception as erro:  # o teste decide (inclui BrokenBarrierError)
            resultados[indice] = erro

    fios = [
        threading.Thread(target=correr, args=(i, tarefa), daemon=True)
        for i, tarefa in enumerate(tarefas)
    ]
    for fio in fios:
        fio.start()
    for fio in fios:
        fio.join(LIMITE_S)
    if any(fio.is_alive() for fio in fios):
        pytest.fail(f"Uma validação não terminou em {LIMITE_S} s", pytrace=False)
    return resultados


def _validar(chave, pedido):
    return lambda: repositorio.validar_bilhete(SUB_VALIDADOR, chave, pedido)


def test_rnf03_simples_em_duas_viagens_ao_mesmo_tempo_so_uma_aceite(base, relogio):
    """Em viagens diferentes (na mesma viagem o A-03 aceitaria as duas)."""
    bilhete = comprar("SIMPLES")
    resultados = _em_paralelo(
        _validar("k1", pedido_lido(bilhete["codigo"], relogio.agora, viagem_id="V1")),
        _validar("k2", pedido_lido(bilhete["codigo"], relogio.agora, viagem_id="V2")),
    )
    assert all(isinstance(r, repositorio.ResultadoValidacao) for r in resultados), resultados
    decisoes = sorted((r.decisao.resultado, r.decisao.motivo) for r in resultados)
    assert decisoes == [("aceite", None), ("recusada", "esgotado")]
    assert base.valor(
        "SELECT viagens_restantes FROM bilhetes WHERE id = %s", (bilhete["id"],)
    ) == 0
    assert base.valor("SELECT count(*) FROM validacoes") == 1
    assert base.valor("SELECT count(*) FROM outbox WHERE tipo = 'BilheteValidado'") == 1


def test_rnf03_mesma_chave_em_paralelo_uma_validacao(base, relogio):
    bilhete = comprar("DEZ_VIAGENS")
    pedido = pedido_lido(bilhete["codigo"], relogio.agora)
    resultados = _em_paralelo(*[_validar("mesma", pedido) for _ in range(6)])
    assert all(isinstance(r, repositorio.ResultadoValidacao) for r in resultados), resultados
    assert sorted(r.nova for r in resultados) == [False] * 5 + [True]
    assert len({r.validacao["id"] for r in resultados}) == 1
    assert base.valor("SELECT count(*) FROM validacoes") == 1
    assert base.valor(
        "SELECT viagens_restantes FROM bilhetes WHERE id = %s", (bilhete["id"],)
    ) == 9
    assert base.valor("SELECT count(*) FROM outbox WHERE tipo = 'BilheteValidado'") == 1


def test_rf33_mesma_chave_em_bilhetes_diferentes_em_paralelo_uma_e_409(base, relogio):
    """Bilhetes diferentes não se bloqueiam: quem trava é o ON CONFLICT da chave."""
    um = comprar("DEZ_VIAGENS", chave="c1")
    outro = comprar("DEZ_VIAGENS", chave="c2")
    resultados = _em_paralelo(
        _validar("mesma", pedido_lido(um["codigo"], relogio.agora)),
        _validar("mesma", pedido_lido(outro["codigo"], relogio.agora)),
    )
    aceites = [r for r in resultados if isinstance(r, repositorio.ResultadoValidacao)]
    recusas = [r for r in resultados if isinstance(r, repositorio.ChaveValidacaoReutilizada)]
    assert (len(aceites), len(recusas)) == (1, 1), resultados
    assert base.valor("SELECT count(*) FROM validacoes") == 1
    # O bilhete do pedido recusado não perdeu nenhuma viagem
    assert sorted(r[0] for r in base.sql("SELECT viagens_restantes FROM bilhetes")) == [9, 10]


def test_rf33_validacao_espera_pelo_bloqueio_do_bilhete(base, relogio):
    """Com o bilhete bloqueado por outra transação, a validação espera (pg_stat_activity) e
    decide já com a viagem que a outra gastou."""
    bilhete = comprar("SIMPLES")
    resultado = {}

    def correr():
        try:
            resultado["valor"] = repositorio.validar_bilhete(
                SUB_VALIDADOR, "k", pedido_lido(bilhete["codigo"], relogio.agora)
            )
        except Exception as erro:  # o teste decide
            resultado["erro"] = erro

    ligacao = psycopg.connect(base.url)
    try:
        ligacao.execute("SELECT id FROM bilhetes WHERE id = %s FOR UPDATE", (bilhete["id"],))
        fio = threading.Thread(target=correr, daemon=True)
        fio.start()
        base.esperar_que_fique_bloqueada(ligacao.info.backend_pid)
        ligacao.execute(
            "UPDATE bilhetes SET viagens_restantes = 0 WHERE id = %s", (bilhete["id"],)
        )
        ligacao.commit()
        fio.join(LIMITE_S)
        if fio.is_alive():
            pytest.fail(f"A validação não terminou em {LIMITE_S} s", pytrace=False)
    finally:
        ligacao.close()
    assert "erro" not in resultado, resultado
    assert resultado["valor"].decisao.motivo == "esgotado"
    assert base.valor("SELECT count(*) FROM validacoes") == 0
