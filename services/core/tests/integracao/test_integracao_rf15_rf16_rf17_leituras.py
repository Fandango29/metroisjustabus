"""RF-15, RF-16, RF-17: as leituras do staff dão o mesmo em memória e no PostgreSQL."""

import pytest

from app import repositorio
from app.repositorio import Conflito, DadosInvalidos  # noqa: F401


def test_rf15_paragens_da_gestao_iguais_nos_dois_modos(dois_modos, base):
    base.sql("UPDATE paragens SET ativa = FALSE WHERE id = 'P05'")
    # Só a base tem a paragem inativa: compara-se o resto e confirma-se a inativa
    memoria, na_base = dois_modos(repositorio.listar_paragens_gestao)
    assert [p["id"] for p in memoria] == [p["id"] for p in na_base]
    assert {"id": "P05", "nome": "Praia", "ativa": False} in na_base


def test_rf17_tipos_de_dia_e_excecoes_iguais_nos_dois_modos(dois_modos):
    memoria, na_base = dois_modos(repositorio.listar_tipos_dia_gestao)
    assert memoria == na_base
    assert na_base["excecoes"]


def test_rf17_viagens_da_gestao_iguais_nos_dois_modos_e_com_as_inativas(dois_modos, base):
    base.sql(
        "UPDATE viagens SET ativa = FALSE"
        " WHERE id = (SELECT min(id) FROM viagens WHERE linha_id = 'L1')"
    )
    memoria, na_base = dois_modos(repositorio.listar_viagens_gestao, "L1")
    assert [v["id"] for v in memoria] == [v["id"] for v in na_base]
    assert [v["horas"] for v in memoria] == [v["horas"] for v in na_base]
    assert any(not v["ativa"] for v in na_base)


def test_rf17_viagens_de_uma_linha_inexistente_dao_nao_encontrado(dois_modos):
    with pytest.raises(repositorio.RecursoNaoEncontrado):
        dois_modos(repositorio.listar_viagens_gestao, "NAOEXISTE")
