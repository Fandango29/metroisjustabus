"""RF-17, RF-18: o evento HorarioAlterado e o seu construtor (lista fixa de dados)."""

from datetime import UTC, date, datetime

import pytest

from app import eventos

INSTANTE = datetime(2026, 12, 3, 9, 30, tzinfo=UTC)


def test_rf18_evento_de_viagem_segue_a_convencao():
    evento = eventos.horario_alterado(
        "viagem_alterada",
        INSTANTE,
        viagem_id="V1",
        linha_id="L1",
        tipo_dia_id="util",
        campos=("horas", "tipo_dia_id"),
    )
    assert evento["tipo"] == "HorarioAlterado"
    assert evento["origem"] == "core"
    assert evento["ocorrido_em"] == "2026-12-03T09:30:00Z"
    assert evento["dados"] == {
        "acao": "viagem_alterada",
        "viagem_id": "V1",
        "linha_id": "L1",
        "tipo_dia_id": "util",
        "data": None,
        "campos": ["horas", "tipo_dia_id"],
    }


def test_rf18_evento_da_excecao_leva_a_data_e_o_tipo_de_dia():
    evento = eventos.horario_alterado(
        "excecao_definida",
        INSTANTE,
        tipo_dia_id="sabado",
        data=date(2027, 1, 6),
        campos=["tipo_dia_id"],
    )
    assert evento["dados"]["data"] == "2027-01-06"
    assert evento["dados"]["viagem_id"] is None


@pytest.mark.parametrize(
    "acao, ids",
    [
        ("viagem_criada", {"viagem_id": "V1"}),
        ("tipo_dia_criado", {}),
        ("tipo_dia_alterado", {"tipo_dia_id": "x", "linha_id": "L1"}),
        ("excecao_definida", {"tipo_dia_id": "x"}),
        ("desconhecida", {"tipo_dia_id": "x"}),
    ],
)
def test_rf18_ids_errados_para_a_acao_dao_erro(acao, ids):
    with pytest.raises(ValueError):
        eventos.horario_alterado(acao, INSTANTE, **ids)
