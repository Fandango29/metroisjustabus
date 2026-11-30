"""RF-24: leitura dos bilhetes do passageiro no repositório, em memória (sem DATABASE_URL).

O ramo PostgreSQL (uma consulta com JOIN, sem escrita) é testado contra uma base real em
tests/integracao/test_integracao_rf24.py, que compara também os dois modos.
"""

import copy
from datetime import timedelta

import pytest

from app import dados, repositorio
from app.repositorio import BilheteNaoEncontrado

A = "sub-passageiro-a"
B = "sub-passageiro-b"
CAMPOS = {
    "id",
    "codigo",
    "tipo_id",
    "tipo_nome",
    "viagens_restantes",
    "preco_pago_centimos",
    "comprado_em",
    "inicio_validade",
    "fim_validade",
    "primeira_validacao_em",
}


@pytest.fixture(autouse=True)
def sem_base_de_dados(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)


def _comprar(passageiro_id, tipo_id="SIMPLES", chave=None):
    chave = chave or f"chave-{len(dados.BILHETES)}"
    bilhete, _ = repositorio.comprar_bilhete(passageiro_id, chave, tipo_id)
    return bilhete


def test_rf24_passageiro_sem_bilhetes_tem_lista_vazia(relogio):
    _comprar(A)
    assert repositorio.listar_bilhetes_do_passageiro(B) == []


def test_rf24_lista_so_os_bilhetes_do_passageiro(relogio):
    meus = [_comprar(A)["id"], _comprar(A, "MENSAL")["id"]]
    _comprar(B)
    lidos = repositorio.listar_bilhetes_do_passageiro(A)
    assert sorted(b["id"] for b in lidos) == sorted(meus)


def test_rf24_lista_do_mais_recente_para_o_mais_antigo(relogio):
    primeiro = _comprar(A)
    relogio.agora += timedelta(hours=1)
    segundo = _comprar(A, "DIARIO")
    relogio.agora -= timedelta(days=1)  # comprado antes dos outros dois, inserido depois
    mais_antigo = _comprar(A, "MENSAL")
    ids = [b["id"] for b in repositorio.listar_bilhetes_do_passageiro(A)]
    assert ids == [segundo["id"], primeiro["id"], mais_antigo["id"]]


def test_rf24_compras_no_mesmo_instante_desempatam_pelo_id(relogio):
    ids = [_comprar(A)["id"] for _ in range(3)]
    lidos = [b["id"] for b in repositorio.listar_bilhetes_do_passageiro(A)]
    assert lidos == sorted(ids, reverse=True)


def test_rf24_ordem_compara_instantes_reais_na_hora_repetida(relogio):
    """25-10-2026: a 01:30 repete-se em Lisboa; a segunda (fold=1) é uma hora depois."""
    relogio.agora = relogio.agora.replace(year=2026, month=10, day=25, hour=1, minute=30, fold=1)
    depois = _comprar(A)
    relogio.agora = relogio.agora.replace(minute=45, fold=0)
    antes = _comprar(A)
    ids = [b["id"] for b in repositorio.listar_bilhetes_do_passageiro(A)]
    assert ids == [depois["id"], antes["id"]]


def test_rf24_campos_lidos_sem_passageiro_id_nem_chave(relogio):
    _comprar(A, "DEZ_VIAGENS")
    (bilhete,) = repositorio.listar_bilhetes_do_passageiro(A)
    assert set(bilhete) == CAMPOS
    assert bilhete["tipo_nome"] == "Cartão de 10 viagens"


def test_rf24_tipo_nome_e_o_atual_do_tipo(relogio):
    _comprar(A)
    repositorio.alterar_tipo_bilhete("SIMPLES", {"nome": "Bilhete de bordo"})
    assert repositorio.listar_bilhetes_do_passageiro(A)[0]["tipo_nome"] == "Bilhete de bordo"


def test_rf24_obter_bilhete_do_proprio_passageiro(relogio):
    comprado = _comprar(A, "MENSAL")
    bilhete = repositorio.obter_bilhete_do_passageiro(A, comprado["id"])
    assert set(bilhete) == CAMPOS
    assert (bilhete["id"], bilhete["codigo"]) == (comprado["id"], comprado["codigo"])


def test_rf24_bilhete_de_outro_passageiro_nao_e_encontrado(relogio):
    do_a = _comprar(A)
    with pytest.raises(BilheteNaoEncontrado):
        repositorio.obter_bilhete_do_passageiro(B, do_a["id"])


def test_rf24_bilhete_inexistente_nao_e_encontrado(relogio):
    with pytest.raises(BilheteNaoEncontrado):
        repositorio.obter_bilhete_do_passageiro(A, 999)


def test_rf24_leitura_nao_altera_os_bilhetes_guardados(relogio):
    _comprar(A)
    antes = copy.deepcopy(dados.BILHETES)
    relogio.agora += timedelta(days=2)
    lido = repositorio.listar_bilhetes_do_passageiro(A)[0]
    lido["viagens_restantes"] = 0  # mexer na cópia devolvida não chega aos dados
    repositorio.obter_bilhete_do_passageiro(A, lido["id"])
    assert dados.BILHETES == antes
