"""RF-22, RF-23: compra no repositório, em memória (sem DATABASE_URL).

O ramo PostgreSQL (ON CONFLICT, FOR SHARE, savepoint do código) é testado contra uma base real
em tests/integracao/test_integracao_rf22.py.
"""

import threading
from datetime import timedelta

import pytest

from app import bilhetes, dados, repositorio
from app.pagamento import PagamentoRecusado
from app.repositorio import (
    ChaveReutilizada,
    CodigoIndisponivel,
    TipoInativo,
    TipoNaoEncontrado,
)

LIMITE_S = 15


@pytest.fixture(autouse=True)
def sem_base_de_dados(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)


@pytest.fixture
def emissoes(monkeypatch):
    """Espião do ponto do outbox: a lista dos bilhetes com que foi chamado."""
    chamadas = []
    original = repositorio._depois_de_emitir

    def espiao(ligacao, bilhete):
        chamadas.append(dict(bilhete))
        original(ligacao, bilhete)

    monkeypatch.setattr(repositorio, "_depois_de_emitir", espiao)
    return chamadas


def _comprar(tipo_id="SIMPLES", chave="chave-1", passageiro_id="passageiro-a", falha=False):
    return repositorio.comprar_bilhete(passageiro_id, chave, tipo_id, falha)


def test_rf22_compra_cria_o_bilhete_com_os_dados_do_tipo(emissoes):
    bilhete, criado = _comprar("DEZ_VIAGENS")
    assert criado is True
    assert bilhete["tipo_id"] == "DEZ_VIAGENS"
    assert bilhete["passageiro_id"] == "passageiro-a"
    assert bilhete["estado"] == "emitido"
    assert bilhete["viagens_restantes"] == 10
    assert bilhete["preco_pago_centimos"] == 1200
    assert bilhete["chave_idempotencia"] == "chave-1"
    assert dados.BILHETES == [bilhete]
    assert emissoes == [bilhete]


def test_rf22_passe_tem_viagens_ilimitadas():
    bilhete, _ = _comprar("MENSAL")
    assert bilhete["viagens_restantes"] is None


def test_rf23_mesma_chave_mesmo_tipo_devolve_o_mesmo_bilhete_sem_emitir(emissoes):
    primeiro, _ = _comprar()
    segundo, criado = _comprar()
    assert criado is False
    assert segundo == primeiro
    assert len(dados.BILHETES) == 1
    assert len(emissoes) == 1


def test_rf23_mesma_chave_outro_tipo_e_recusada(emissoes):
    _comprar("SIMPLES")
    with pytest.raises(ChaveReutilizada):
        _comprar("DIARIO")
    assert len(dados.BILHETES) == 1
    assert len(emissoes) == 1


def test_rf23_passageiros_diferentes_nao_colidem():
    a, _ = _comprar(passageiro_id="passageiro-a")
    b, criado = _comprar(passageiro_id="passageiro-b")
    assert criado is True
    assert a["id"] != b["id"]
    assert a["codigo"] != b["codigo"]


@pytest.mark.parametrize(
    ("tipo_id", "erro"), [("NAO_EXISTE", TipoNaoEncontrado), ("ANTIGO", TipoInativo)]
)
def test_rf22_tipo_inexistente_ou_inativo_nao_cria(monkeypatch, emissoes, tipo_id, erro):
    antigo = {**dados.TIPOS_BILHETE[0], "id": "ANTIGO", "ativo": False}
    monkeypatch.setattr(dados, "TIPOS_BILHETE", [*dados.TIPOS_BILHETE, antigo])
    with pytest.raises(erro):
        _comprar(tipo_id)
    assert dados.BILHETES == []
    assert emissoes == []


def test_a10_pagamento_recusado_nao_cria_e_a_chave_fica_livre(emissoes):
    with pytest.raises(PagamentoRecusado):
        _comprar(falha=True)
    assert dados.BILHETES == []
    assert emissoes == []
    _, criado = _comprar()
    assert criado is True
    assert len(emissoes) == 1


def test_rf23_repeticao_depois_de_desativar_devolve_o_bilhete():
    primeiro, _ = _comprar("SIMPLES")
    repositorio.desativar_tipo_bilhete("SIMPLES")
    assert _comprar("SIMPLES") == (primeiro, False)
    with pytest.raises(TipoInativo):
        _comprar("SIMPLES", chave="chave-2")


def test_rf22_preco_pago_fica_congelado():
    primeiro, _ = _comprar("SIMPLES")
    repositorio.alterar_tipo_bilhete("SIMPLES", {"preco_centimos": 200})
    repetido, _ = _comprar("SIMPLES")
    novo, _ = _comprar("SIMPLES", chave="chave-2")
    assert primeiro["preco_pago_centimos"] == 150
    assert repetido["preco_pago_centimos"] == 150
    assert novo["preco_pago_centimos"] == 200


def test_rf22_bilhete_devolvido_nao_e_o_guardado():
    bilhete, _ = _comprar()
    bilhete["estado"] = "alterado-fora"
    assert dados.BILHETES[0]["estado"] == "emitido"


def test_rf22_ponto_do_outbox_a_falhar_nao_deixa_bilhete(monkeypatch):
    def falha(_ligacao, _bilhete):
        raise RuntimeError("outbox em baixo")

    monkeypatch.setattr(repositorio, "_depois_de_emitir", falha)
    with pytest.raises(RuntimeError):
        _comprar()
    assert dados.BILHETES == []


def test_rf26_codigo_repetido_gera_outro(monkeypatch):
    codigos = iter(["repetido", "repetido", "novo"])
    monkeypatch.setattr(bilhetes, "gerar_codigo", lambda: next(codigos))
    _comprar(chave="chave-1")
    bilhete, criado = _comprar(chave="chave-2")
    assert criado is True
    assert bilhete["codigo"] == "novo"


def test_rf26_sem_codigo_livre_nao_cria(monkeypatch):
    monkeypatch.setattr(bilhetes, "gerar_codigo", lambda: "sempre-o-mesmo")
    _comprar(chave="chave-1")
    with pytest.raises(CodigoIndisponivel):
        _comprar(chave="chave-2")
    assert len(dados.BILHETES) == 1


def test_rnf03_pedidos_iguais_em_paralelo_criam_um_bilhete_em_memoria(emissoes):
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
    assert {r[0]["id"] for r in resultados} == {1}
    assert sorted(r[1] for r in resultados) == [False] * (fios_n - 1) + [True]
    assert len(dados.BILHETES) == 1
    assert len(emissoes) == 1


# RF-25, A-01: validade escrita na compra (#27)


@pytest.mark.parametrize(
    ("tipo_id", "duracao"),
    [("SIMPLES", timedelta(minutes=60)), ("DEZ_VIAGENS", timedelta(days=30))],
)
def test_rf25_bilhete_com_viagens_comeca_a_validade_na_compra(relogio, emissoes, tipo_id, duracao):
    bilhete, _ = _comprar(tipo_id)
    assert bilhete["comprado_em"] == relogio.agora
    assert bilhete["inicio_validade"] == relogio.agora
    assert bilhete["fim_validade"] == relogio.agora + duracao
    assert bilhete["primeira_validacao_em"] is None
    assert emissoes == [bilhete]


@pytest.mark.parametrize("tipo_id", ["DIARIO", "MENSAL"])
def test_rf25_passe_fica_sem_validade_ate_a_primeira_validacao(relogio, tipo_id):
    bilhete, _ = _comprar(tipo_id)
    assert bilhete["comprado_em"] == relogio.agora
    assert bilhete["inicio_validade"] is None
    assert bilhete["fim_validade"] is None
    assert bilhete["primeira_validacao_em"] is None


def test_rf25_validade_fica_congelada_quando_o_tipo_muda(relogio):
    bilhete, _ = _comprar("SIMPLES")
    repositorio.alterar_tipo_bilhete("SIMPLES", {"validade_minutos": 90})
    repetido, criado = _comprar("SIMPLES")
    assert criado is False
    assert repetido["fim_validade"] == bilhete["fim_validade"] == relogio.agora + timedelta(
        minutes=60
    )
