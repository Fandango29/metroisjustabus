"""RF-35: o staff consulta a atividade de validação (GET /validacoes), em memória.

Filtros por bilhete, linha, viagem e período, com paginação. Os mesmos filtros em SQL estão em
tests/integracao/test_integracao_rf35.py.
"""

from datetime import timedelta

import pytest

from app import validacao
from tests.apoio_validacao import cliente, comprar, corpo, validar
from tests.conftest import SUB_PASSAGEIRO, SUB_VALIDADOR

CAMPOS_ITEM = {
    "validacao_id",
    "bilhete_id",
    "tipo_bilhete_id",
    "linha_id",
    "viagem_id",
    "data_servico",
    "paragem_id",
    "validado_em",
}


@pytest.fixture(autouse=True)
def sem_base_de_dados(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)


@pytest.fixture
def atividade(validador, relogio):
    """Dois bilhetes de 10 viagens e 4 validações: (bilhete, linha, viagem, minutos depois das
    09:00). Devolve os bilhetes."""
    um = comprar("DEZ_VIAGENS", chave="c1")
    outro = comprar("DEZ_VIAGENS", chave="c2")
    relogio.agora += timedelta(hours=2)
    inicio = relogio.agora - timedelta(hours=2)
    casos = [
        (um, "L1", "L1-U-0700", 10),
        (outro, "L1", "L1-U-0700", 20),
        (um, "L2", "L2-U-0800", 60),
        (outro, "L2", "L2-U-0900", 90),
    ]
    for numero, (bilhete, linha, viagem, minutos) in enumerate(casos):
        pedido = corpo(
            bilhete["codigo"],
            inicio + timedelta(minutes=minutos),
            linha_id=linha,
            viagem_id=viagem,
        )
        assert validar(validador, pedido, chave=f"k{numero}").status_code == 201
    return um, outro


def _consultar(cabecalhos, **filtros):
    return cliente.get("/validacoes", params=filtros, headers=cabecalhos)


def _chaves(resposta):
    """(linha, viagem, hora) de cada validação devolvida, pela ordem da resposta."""
    validacoes = resposta.json()["validacoes"]
    return [(v["linha_id"], v["viagem_id"], v["validado_em"][11:16]) for v in validacoes]


def test_rf35_sem_filtros_da_todas_da_mais_recente_para_a_mais_antiga(staff, atividade):
    resposta = _consultar(staff)
    assert resposta.status_code == 200
    assert _chaves(resposta) == [
        ("L2", "L2-U-0900", "10:30"),
        ("L2", "L2-U-0800", "10:00"),
        ("L1", "L1-U-0700", "09:20"),
        ("L1", "L1-U-0700", "09:10"),
    ]
    assert resposta.json()["tem_seguinte"] is False
    assert (resposta.json()["pagina"], resposta.json()["limite"]) == (1, 50)
    for item in resposta.json()["validacoes"]:
        assert set(item) == CAMPOS_ITEM


def test_rf35_item_tem_os_campos_do_evento_e_o_bilhete_id(staff, atividade):
    um, _ = atividade
    item = _consultar(staff, bilhete_id=um["id"], linha_id="L1").json()["validacoes"][0]
    assert item["bilhete_id"] == um["id"]
    assert item["tipo_bilhete_id"] == "DEZ_VIAGENS"
    assert item["data_servico"] == "2026-12-01"
    assert item["paragem_id"] == "P01"
    assert item["validado_em"] == "2026-12-01T09:10:00+00:00"


def test_rf35_filtro_por_bilhete(staff, atividade):
    um, outro = atividade
    do_um = _consultar(staff, bilhete_id=um["id"]).json()["validacoes"]
    assert {v["bilhete_id"] for v in do_um} == {um["id"]}
    assert len(do_um) == 2
    assert len(_consultar(staff, bilhete_id=outro["id"]).json()["validacoes"]) == 2


def test_rf35_filtro_por_linha_e_por_viagem(staff, atividade):
    assert len(_consultar(staff, linha_id="L1").json()["validacoes"]) == 2
    assert _chaves(_consultar(staff, viagem_id="L2-U-0800")) == [("L2", "L2-U-0800", "10:00")]
    assert _consultar(staff, linha_id="L9").json()["validacoes"] == []


def test_rf35_filtro_por_periodo_com_fim_exclusivo(staff, atividade):
    resposta = _consultar(staff, desde="2026-12-01T09:20:00Z", ate="2026-12-01T10:30:00Z")
    assert [v[2] for v in _chaves(resposta)] == ["10:00", "09:20"]
    # O mesmo período noutro fuso
    resposta = _consultar(
        staff, desde="2026-12-01T10:20:00+01:00", ate="2026-12-01T11:30:00+01:00"
    )
    assert [v[2] for v in _chaves(resposta)] == ["10:00", "09:20"]


def test_rf35_filtros_juntos(staff, atividade):
    um, _ = atividade
    resposta = _consultar(staff, bilhete_id=um["id"], linha_id="L2", desde="2026-12-01T09:30:00Z")
    assert _chaves(resposta) == [("L2", "L2-U-0800", "10:00")]


def test_rf35_paginacao(staff, atividade):
    primeira = _consultar(staff, limite=3).json()
    segunda = _consultar(staff, limite=3, pagina=2).json()
    terceira = _consultar(staff, limite=3, pagina=3).json()
    assert (len(primeira["validacoes"]), primeira["tem_seguinte"]) == (3, True)
    assert (len(segunda["validacoes"]), segunda["tem_seguinte"]) == (1, False)
    assert (terceira["validacoes"], terceira["tem_seguinte"]) == ([], False)
    exatas = _consultar(staff, limite=4).json()
    assert (len(exatas["validacoes"]), exatas["tem_seguinte"]) == (4, False)
    ids = [v["validacao_id"] for v in primeira["validacoes"] + segunda["validacoes"]]
    assert len(set(ids)) == 4


def test_rf35_sem_validacoes_da_lista_vazia(staff):
    assert _consultar(staff).json() == {
        "validacoes": [],
        "pagina": 1,
        "limite": 50,
        "tem_seguinte": False,
    }


def test_rf35_nunca_mostra_codigo_passageiro_nem_validador(staff, atividade):
    texto = _consultar(staff).text
    for bilhete in atividade:
        assert bilhete["codigo"] not in texto
    for proibido in (SUB_PASSAGEIRO, SUB_VALIDADOR, "codigo", "passageiro", "validador_id"):
        assert proibido not in texto


@pytest.mark.parametrize(
    "filtros",
    [
        {"bilhete_id": "abc"},
        {"bilhete_id": "0"},
        {"bilhete_id": str(2**31)},
        {"linha_id": "L" * 11},
        {"viagem_id": "a b"},
        {"desde": "2026-11-15"},
        {"ate": "2026-12-01T09:00:00"},
        {"desde": "2026-12-01T10:00:00Z", "ate": "2026-12-01T10:00:00Z"},
        {"desde": "2026-12-01T10:00:00Z", "ate": "2026-12-01T09:00:00Z"},
        {"limite": "0"},
        {"limite": "101"},
        {"limite": "-1"},
        {"pagina": "0"},
        {"pagina": str(validacao.MAX_PAGINA + 1)},
        {"pagina": "1.5"},
        {"linha": "L1"},
        {"codigo": "x"},
    ],
)
def test_rf35_filtros_invalidos_ou_desconhecidos_dao_422(staff, filtros):
    resposta = _consultar(staff, **filtros)
    assert resposta.status_code == 422
    for valor in filtros.values():
        if len(valor) > 3:
            assert valor not in resposta.text


def test_rf35_filtro_repetido_da_422(staff):
    resposta = cliente.get("/validacoes?linha_id=L1&linha_id=L2", headers=staff)
    assert resposta.status_code == 422


# RNF-09


def test_rnf09_atividade_sem_token_da_401(jwks):
    assert cliente.get("/validacoes").status_code == 401


def test_rnf09_atividade_so_para_o_staff(passageiro, validador, emissor):
    assert _consultar(passageiro).status_code == 403
    assert _consultar(validador).status_code == 403
    # Um token do validador com o papel staff também não serve (só o validador conta)
    com_staff = emissor.cabecalhos(papeis=("validador", "staff"), azp="validador")
    assert _consultar(com_staff).status_code == 403
