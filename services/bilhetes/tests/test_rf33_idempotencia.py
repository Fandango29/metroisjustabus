"""RF-33, RNF-03: a mesma chave do validador nunca cria uma segunda validação (em memória).

A chave vem no cabeçalho Idempotency-Key e é única por validador (o sub do token). As recusadas
não se registam, por isso a chave de uma recusada fica livre. Na base real, com pedidos em
paralelo, ver tests/integracao/test_integracao_rf33_concorrencia.py.
"""

import threading
from datetime import timedelta

import pytest

from app import dados, repositorio
from tests.apoio_validacao import comprar, corpo, pedido_lido, validar
from tests.conftest import SUB_VALIDADOR

LIMITE_S = 15


@pytest.fixture(autouse=True)
def sem_base_de_dados(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)


def _eventos_validado():
    return [linha for linha in dados.OUTBOX if linha["tipo"] == "BilheteValidado"]


def test_rf33_mesmo_pedido_com_a_mesma_chave_devolve_a_mesma_validacao(validador, relogio):
    bilhete = comprar("DEZ_VIAGENS")
    pedido = corpo(bilhete["codigo"], relogio.agora)
    primeira = validar(validador, pedido)
    relogio.agora += timedelta(minutes=30)  # o validador repete mais tarde (sem rede)
    repetidas = [validar(validador, pedido) for _ in range(3)]
    assert primeira.status_code == 201
    assert [r.status_code for r in repetidas] == [200, 200, 200]
    assert {r.json()["validacao_id"] for r in repetidas} == {primeira.json()["validacao_id"]}
    assert all(r.json()["revalidacao"] is False for r in repetidas)
    assert len(dados.VALIDACOES) == 1
    assert len(_eventos_validado()) == 1
    assert next(b for b in dados.BILHETES if b["id"] == bilhete["id"])["viagens_restantes"] == 9


@pytest.mark.parametrize(
    "mudanca",
    [
        {"paragem_id": "P02"},
        {"linha_id": "L2"},
        {"viagem_id": "L1-U-0800"},
        {"data_servico": "2026-11-30"},
        {"instante": "2026-12-01T09:00:01Z"},
    ],
)
def test_rf33_mesma_chave_noutro_pedido_da_409_sem_escrever(validador, relogio, mudanca):
    bilhete = comprar("DEZ_VIAGENS")
    assert validar(validador, corpo(bilhete["codigo"], relogio.agora)).status_code == 201
    resposta = validar(validador, {**corpo(bilhete["codigo"], relogio.agora), **mudanca})
    assert resposta.status_code == 409
    assert "chave de idempotência" in resposta.json()["detail"]
    assert len(dados.VALIDACOES) == 1
    assert len(_eventos_validado()) == 1


def test_rf33_mesmo_instante_noutro_fuso_e_o_mesmo_pedido(validador, relogio):
    bilhete = comprar("DEZ_VIAGENS")
    assert validar(validador, corpo(bilhete["codigo"], relogio.agora)).status_code == 201
    mesmo = corpo(bilhete["codigo"], relogio.agora, instante="2026-12-01T10:00:00+01:00")
    assert validar(validador, mesmo).status_code == 200


def test_rf33_mesma_chave_noutro_bilhete_da_409(validador, relogio):
    um = comprar("DEZ_VIAGENS", chave="c1")
    outro = comprar("DEZ_VIAGENS", chave="c2")
    assert validar(validador, corpo(um["codigo"], relogio.agora)).status_code == 201
    assert validar(validador, corpo(outro["codigo"], relogio.agora)).status_code == 409
    assert validar(validador, corpo("nao-existe", relogio.agora)).status_code == 409
    assert next(b for b in dados.BILHETES if b["id"] == outro["id"])["viagens_restantes"] == 10


def test_rf33_validadores_diferentes_com_a_mesma_chave_nao_colidem(validador, emissor, relogio):
    outro = emissor.cabecalhos(papeis=("validador",), sub="outro-validador", azp="validador")
    bilhete = comprar("DEZ_VIAGENS")
    assert validar(validador, corpo(bilhete["codigo"], relogio.agora)).status_code == 201
    noutra_viagem = corpo(bilhete["codigo"], relogio.agora, viagem_id="L1-U-0800")
    assert validar(outro, noutra_viagem).status_code == 201
    assert sorted(v["validador_id"] for v in dados.VALIDACOES) == sorted(
        [SUB_VALIDADOR, "outro-validador"]
    )


def test_rf33_recusada_nao_regista_e_a_chave_fica_livre(validador, relogio):
    assert validar(validador, corpo("nao-existe", relogio.agora)).json()["motivo"] == "inexistente"
    assert dados.VALIDACOES == []
    bilhete = comprar("SIMPLES")
    # A mesma chave, agora num pedido válido: volta a decidir, e regista
    resposta = validar(validador, corpo(bilhete["codigo"], relogio.agora))
    assert resposta.status_code == 201
    assert len(dados.VALIDACOES) == 1


def test_rf33_repetir_uma_recusada_volta_a_decidir(validador, relogio):
    bilhete = comprar("SIMPLES")
    antes = corpo(bilhete["codigo"], relogio.agora - timedelta(minutes=1))
    for _ in range(2):
        resposta = validar(validador, antes)
        assert resposta.status_code == 200
        assert resposta.json()["motivo"] == "antes_da_compra"
    assert dados.VALIDACOES == []


def test_a03_revalidacao_com_a_mesma_chave_repetida_nao_regista(validador, relogio):
    bilhete = comprar("SIMPLES")
    primeira = validar(validador, corpo(bilhete["codigo"], relogio.agora), chave="k1")
    assert primeira.status_code == 201
    for _ in range(2):
        resposta = validar(validador, corpo(bilhete["codigo"], relogio.agora), chave="k2")
        assert (resposta.status_code, resposta.json()["revalidacao"]) == (200, True)
    assert len(dados.VALIDACOES) == 1
    assert len(_eventos_validado()) == 1


def test_rnf03_pedidos_iguais_em_paralelo_criam_uma_validacao(relogio):
    bilhete = comprar("DEZ_VIAGENS")
    pedido = pedido_lido(bilhete["codigo"], relogio.agora)
    fios_n = 8
    barreira = threading.Barrier(fios_n, timeout=LIMITE_S)
    resultados = [None] * fios_n

    def correr(indice):
        try:
            barreira.wait()
            resultados[indice] = repositorio.validar_bilhete(SUB_VALIDADOR, "chave", pedido)
        except Exception as erro:  # o teste decide
            resultados[indice] = erro

    fios = [threading.Thread(target=correr, args=(i,), daemon=True) for i in range(fios_n)]
    for fio in fios:
        fio.start()
    for fio in fios:
        fio.join(LIMITE_S)
    assert not any(fio.is_alive() for fio in fios)
    assert all(isinstance(r, repositorio.ResultadoValidacao) for r in resultados), resultados
    assert sorted(r.nova for r in resultados) == [False] * (fios_n - 1) + [True]
    assert len({r.validacao["id"] for r in resultados}) == 1
    assert len(dados.VALIDACOES) == 1
