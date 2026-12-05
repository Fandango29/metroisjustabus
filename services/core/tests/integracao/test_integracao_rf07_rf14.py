"""RF-07 (pesquisa por nome) e RF-14 (histórico de perturbações) no PostgreSQL.

A pesquisa usa translate/lower/LIKE na base e str.translate em memória: os dois modos têm de
dar o mesmo. O histórico é o complemento do RF-12 com a regra de vigência em SQL.
"""

from datetime import timedelta

import pytest

from app import dados, repositorio
from tests.integracao.test_integracao_perturbacoes import _espelhar, _inserir, _utc

AGORA = _utc(2026, 12, 2, 12, 0)


def _acrescentar_paragem(base, paragem_id, nome, ativa=True):
    """A mesma paragem na base e na memória (a memória é uma cópia por teste)."""
    base.sql(
        "INSERT INTO paragens (id, nome, ativa) VALUES (%s, %s, %s)", (paragem_id, nome, ativa)
    )
    dados.PARAGENS.append({"id": paragem_id, "nome": nome, "ativa": ativa})


@pytest.mark.parametrize(
    "q", [None, "hospital", "ESTACAO", "praça", "ç", "%", "_", "\\", "nada disto"]
)
def test_rf07_pesquisa_de_linhas_igual_nos_dois_modos(dois_modos, q):
    memoria, base = dois_modos(repositorio.obter_linhas, q)
    assert memoria == base


@pytest.mark.parametrize(
    "q", [None, "ÁGUEDA", "agueda", "são", "100%", "a_b", "\\x", "inativa", "zzz"]
)
def test_rf07_pesquisa_de_paragens_igual_nos_dois_modos(base, dois_modos, q):
    _acrescentar_paragem(base, "P90", "Águeda São João")
    _acrescentar_paragem(base, "P91", "Ponto 100% a_b \\x")
    _acrescentar_paragem(base, "P92", "Paragem inativa", ativa=False)
    memoria, na_base = dois_modos(repositorio.obter_paragens_publicas, q)
    assert memoria == na_base


def test_rf07_na_base_ignora_acentos_maiusculas_e_curingas(base):
    _acrescentar_paragem(base, "P90", "ÁGUEDA São João")
    _acrescentar_paragem(base, "P91", "Ponto 100% a_b")
    assert [p["id"] for p in repositorio.obter_paragens_publicas("agueda sao")] == ["P90"]
    assert [p["id"] for p in repositorio.obter_paragens_publicas("100%")] == ["P91"]
    assert repositorio.obter_paragens_publicas("0_a") == []


def _perturbacoes_passadas(base):
    """Encerradas, terminadas pelo fim previsto, uma ativa e uma planeada, em L1 e L2."""
    um_dia = timedelta(days=1)
    _inserir(base, "outro", "linha", "L1", AGORA - 9 * um_dia, encerrada_em=AGORA - um_dia)
    _inserir(base, "outro", "linha", "L2", AGORA - 9 * um_dia, encerrada_em=AGORA - 2 * um_dia)
    _inserir(base, "outro", "paragem", "P03", AGORA - 9 * um_dia, fim_previsto=AGORA)
    _inserir(base, "outro", "periodo", None, AGORA - 9 * um_dia, fim_previsto=AGORA - um_dia)
    _inserir(base, "outro", "linha", "L1", AGORA - um_dia)  # ativa
    _inserir(base, "outro", "linha", "L1", AGORA + um_dia)  # planeada
    _inserir(
        base,
        "outro",
        "viagem",
        "L1-U-0700",
        AGORA - 9 * um_dia,
        fim_previsto=AGORA + um_dia,
        encerrada_em=AGORA - 3 * um_dia,
    )


@pytest.mark.parametrize("linha", [None, "L1", "L2", "L99"])
@pytest.mark.parametrize(("limite", "pagina"), [(50, 1), (2, 1), (2, 2), (2, 3)])
def test_rf14_historico_igual_nos_dois_modos(base, dois_modos, monkeypatch, linha, limite, pagina):
    _perturbacoes_passadas(base)
    _espelhar(base, monkeypatch)
    (memoria, seguinte_m), (na_base, seguinte_b) = dois_modos(
        repositorio.listar_historico_perturbacoes, AGORA, linha, limite, pagina
    )
    assert [p["id"] for p in memoria] == [p["id"] for p in na_base]
    assert seguinte_m == seguinte_b


def test_rf14_historico_na_base_so_passadas_pela_ordem(base):
    existentes = {linha[0] for linha in base.sql("SELECT id FROM perturbacoes")}
    _perturbacoes_passadas(base)
    lidas, tem_seguinte = repositorio.listar_historico_perturbacoes(AGORA, None, 50, 1)
    novas = [p for p in lidas if p["id"] not in existentes]
    # Fins efetivos: AGORA (P03), -1 dia (L1 e periodo, o maior ID primeiro), -2, -3
    assert [(p["ambito"], p["elemento_id"]) for p in novas] == [
        ("paragem", "P03"),
        ("periodo", None),
        ("linha", "L1"),
        ("linha", "L2"),
        ("viagem", "L1-U-0700"),
    ]
    assert tem_seguinte is False
