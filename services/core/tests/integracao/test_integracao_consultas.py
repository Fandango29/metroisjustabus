"""Consultas públicas da rede no PostgreSQL (RF-01 a RF-06, A-07, A-15, A-17).

Com os dados de exemplo, a base e a memória têm de dar o mesmo resultado. Os dados
acrescentados em SQL cobrem os ramos que os dados de exemplo não exercitam.
"""

from datetime import date, datetime

import pytest
from fastapi.testclient import TestClient

from app import repositorio
from app.main import app
from app.repositorio import FUSO

cliente = TestClient(app)

QUARTA = date(2026, 12, 2)
QUINTA = date(2026, 12, 3)
SABADO = date(2026, 12, 5)
DOMINGO = date(2026, 12, 6)
FERIADO = date(2026, 12, 1)  # terça-feira no calendário de exceções (A-07)


def _viagem(base, viagem_id, linha_id, tipo_dia_id, horas, ativa=True):
    """Acrescenta uma viagem com as horas [(ordem, minutos)] pela ordem da linha."""
    base.sql(
        "INSERT INTO viagens (id, linha_id, tipo_dia_id, partida_min, ativa)"
        " VALUES (%s, %s, %s, %s, %s)",
        (viagem_id, linha_id, tipo_dia_id, horas[0][1], ativa),
    )
    for ordem, minutos in horas:
        base.sql(
            "INSERT INTO viagem_horas (viagem_id, linha_id, ordem, minutos)"
            " VALUES (%s, %s, %s, %s)",
            (viagem_id, linha_id, ordem, minutos),
        )


def _linha(base, linha_id, paragens, ativa=True):
    base.sql(
        "INSERT INTO linhas (id, nome, ativa) VALUES (%s, %s, %s)",
        (linha_id, f"Linha {linha_id}", ativa),
    )
    for ordem, paragem_id in enumerate(paragens, start=1):
        base.sql(
            "INSERT INTO linha_paragens (linha_id, paragem_id, ordem) VALUES (%s, %s, %s)",
            (linha_id, paragem_id, ordem),
        )


# ---- Dados de exemplo: a base e a memória dão o mesmo resultado ----


def test_rf01_linhas_iguais_nos_dois_modos(dois_modos):
    memoria, base = dois_modos(repositorio.obter_linhas)
    assert base == memoria == [
        {"id": "L1", "nome": "Estação Central - Hospital"},
        {"id": "L2", "nome": "Universidade - Praia"},
    ]


@pytest.mark.parametrize("linha_id", ["L1", "L2", "L9"])
def test_rf02_paragens_da_linha_iguais_nos_dois_modos(dois_modos, linha_id):
    memoria, base = dois_modos(repositorio.obter_paragens, linha_id)
    assert base == memoria


def test_rf02_paragens_pela_ordem_do_percurso(base):
    paragens = repositorio.obter_paragens("L2")
    assert [(p["id"], p["ordem"]) for p in paragens] == [("P04", 1), ("P02", 2), ("P05", 3)]


@pytest.mark.parametrize("paragem_id", ["P01", "P02", "P05", "P99"])
def test_rf03_paragem_igual_nos_dois_modos(dois_modos, paragem_id):
    memoria, base = dois_modos(repositorio.obter_paragem, paragem_id)
    assert base == memoria


def test_rf03_paragem_servida_por_duas_linhas(base):
    assert repositorio.obter_paragem("P02") == {
        "id": "P02",
        "nome": "Praça da República",
        "linhas": [
            {"id": "L1", "nome": "Estação Central - Hospital"},
            {"id": "L2", "nome": "Universidade - Praia"},
        ],
    }


@pytest.mark.parametrize("linha_id", ["L1", "L2"])
@pytest.mark.parametrize("data", [QUARTA, SABADO, DOMINGO, FERIADO])
def test_rf04_horario_igual_nos_dois_modos(dois_modos, linha_id, data):
    memoria, base = dois_modos(repositorio.obter_horario, linha_id, data)
    assert base == memoria
    assert base["viagens"]


def test_rf04_horario_do_feriado_usa_o_tipo_do_calendario(base):
    horario = repositorio.obter_horario("L1", FERIADO)
    assert horario["tipo_dia"] == {"id": "domingo_feriado", "nome": "Domingo ou feriado"}
    assert [v["id"] for v in horario["viagens"]] == ["L1-D-1000"]


def test_a17_horario_com_viagem_depois_da_meia_noite_no_fim(base):
    viagens = repositorio.obter_horario("L1", QUARTA)["viagens"]
    assert [v["id"] for v in viagens] == ["L1-U-0700", "L1-U-1230", "L1-U-2430"]
    assert viagens[-1]["partida"] == "24:30"
    assert viagens[-1]["passagens"][-1]["hora_prevista"] == "24:55"


def test_rf04_linha_inexistente_da_none_nos_dois_modos(dois_modos):
    assert dois_modos(repositorio.obter_horario, "L9", QUARTA) == (None, None)


@pytest.mark.parametrize(
    ("viagem_id", "data"),
    [
        ("L1-U-0700", QUARTA),  # atrasada pela perturbação 1
        ("L2-U-1300", QUARTA),  # cancelada pela perturbação 2
        ("L2-U-0730", QUARTA),  # desviada pela perturbação 3: P02 não servida
        ("L1-U-2430", QUARTA),  # depois da meia-noite (A-17)
        ("L1-S-0900", SABADO),
        ("L2-D-1100", FERIADO),
        ("L9-U-0000", QUARTA),  # não existe
    ],
)
def test_rf06_viagem_igual_nos_dois_modos(dois_modos, viagem_id, data):
    memoria, base = dois_modos(repositorio.obter_viagem, viagem_id, data)
    assert base == memoria


def test_rf06_viagem_com_perturbacoes_de_exemplo(base):
    atrasada = repositorio.obter_viagem("L1-U-0700", QUARTA)
    assert (atrasada["estado"], atrasada["atraso_minutos"]) == ("atrasada", 10)
    assert repositorio.obter_viagem("L2-U-1300", QUARTA)["estado"] == "cancelada"
    desviada = repositorio.obter_viagem("L2-U-0730", QUARTA)
    assert desviada["estado"] == "desviada"
    assert [p.get("servida", True) for p in desviada["passagens"]] == [True, False, True]


@pytest.mark.parametrize(
    ("viagem_id", "data"), [("L1-U-0700", SABADO), ("L1-S-0900", QUARTA), ("L1-U-0700", FERIADO)]
)
def test_a07_viagem_fora_do_seu_tipo_de_dia_nos_dois_modos(dois_modos, viagem_id, data):
    erros = []

    def consultar():
        with pytest.raises(repositorio.ViagemNaoCircula) as erro:
            repositorio.obter_viagem(viagem_id, data)
        erros.append(erro.value.tipo_dia)

    dois_modos(consultar)
    assert erros[0] == erros[1]


@pytest.mark.parametrize(
    ("paragem_id", "instante"),
    [
        ("P02", datetime(2026, 12, 2, 6, 0, tzinfo=FUSO)),
        ("P02", datetime(2026, 12, 2, 12, 0, tzinfo=FUSO)),
        ("P03", datetime(2026, 12, 3, 0, 0, tzinfo=FUSO)),  # 24:55 de quarta (A-17)
        ("P05", datetime(2026, 12, 5, 9, 0, tzinfo=FUSO)),
        ("P01", datetime(2026, 12, 1, 0, 0, tzinfo=FUSO)),  # feriado (A-07)
    ],
)
def test_rf05_proximas_passagens_iguais_nos_dois_modos(dois_modos, paragem_id, instante):
    memoria, base = dois_modos(repositorio.obter_proximas_passagens, paragem_id, instante, 20)
    assert base == memoria
    assert base


def test_a17_proximas_passagens_trazem_a_viagem_do_dia_de_servico_anterior(base):
    passagens = repositorio.obter_proximas_passagens(
        "P03", datetime(2026, 12, 3, 0, 0, tzinfo=FUSO), 1
    )
    assert passagens == [
        {
            "viagem_id": "L1-U-2430",
            "linha_id": "L1",
            "hora_prevista": "2026-12-03T00:55:00+00:00",
            "data_servico": "2026-12-02",
            "estado": "prevista",
        }
    ]


def test_rf05_proximas_passagens_respeitam_o_limite(base):
    instante = datetime(2026, 12, 2, 0, 0, tzinfo=FUSO)
    assert len(repositorio.obter_proximas_passagens("P02", instante, 2)) == 2


def test_rf05_paragem_inexistente_da_none_nos_dois_modos(dois_modos):
    instante = datetime(2026, 12, 2, 6, 0, tzinfo=FUSO)
    assert dois_modos(repositorio.obter_proximas_passagens, "P99", instante, 5) == (None, None)


@pytest.mark.parametrize(
    "caminho",
    [
        "/linhas",
        "/linhas/L2/paragens",
        "/paragens/P02",
        "/linhas/L1/horario?data=2026-12-02",
        "/viagens/L2-U-0730?data=2026-12-02",
        "/viagens/L1-U-0700?data=2026-12-05",
        "/paragens/P02/proximas-passagens?a_partir_de=2026-12-02T06:00&limite=20",
        "/paragens/P99",
    ],
)
def test_rf01_rf06_api_responde_igual_nos_dois_modos(dois_modos, caminho):
    def pedir():
        resposta = cliente.get(caminho)
        return resposta.status_code, resposta.json()

    memoria, base = dois_modos(pedir)
    assert base == memoria


# ---- Dados acrescentados em SQL ----


def test_a15_linha_inativa_nao_serve_a_paragem_nem_tem_horario(base):
    _linha(base, "L3", ["P01", "P03"], ativa=False)
    _viagem(base, "L3-U-0800", "L3", "util", [(1, 480), (2, 500)])
    assert [li["id"] for li in repositorio.obter_paragem("P01")["linhas"]] == ["L1"]
    assert repositorio.obter_horario("L3", QUARTA) is None
    assert repositorio.obter_viagem("L3-U-0800", QUARTA) is None
    instante = datetime(2026, 12, 2, 7, 30, tzinfo=FUSO)
    passagens = repositorio.obter_proximas_passagens("P01", instante, 20)
    assert "L3-U-0800" not in [p["viagem_id"] for p in passagens]


def test_a15_linha_reativada_volta_a_aparecer(base):
    _linha(base, "L3", ["P01", "P03"], ativa=False)
    _viagem(base, "L3-U-0800", "L3", "util", [(1, 480), (2, 500)])
    base.sql("UPDATE linhas SET ativa = TRUE WHERE id = 'L3'")
    assert [li["id"] for li in repositorio.obter_paragem("P01")["linhas"]] == ["L1", "L3"]
    assert [v["id"] for v in repositorio.obter_horario("L3", QUARTA)["viagens"]] == ["L3-U-0800"]
    assert repositorio.obter_viagem("L3-U-0800", QUARTA)["estado"] == "normal"
    instante = datetime(2026, 12, 2, 7, 30, tzinfo=FUSO)
    passagens = repositorio.obter_proximas_passagens("P01", instante, 20)
    assert "L3-U-0800" in [p["viagem_id"] for p in passagens]


def test_rf03_linha_que_passa_duas_vezes_na_paragem_aparece_uma_vez(base):
    _linha(base, "L4", ["P01", "P02", "P01"])
    assert [li["id"] for li in repositorio.obter_paragem("P01")["linhas"]] == ["L1", "L4"]
    assert [p["id"] for p in repositorio.obter_paragens("L4")] == ["P01", "P02", "P01"]


def test_a15_viagem_inativa_nao_aparece(base):
    base.sql("UPDATE viagens SET ativa = FALSE WHERE id = 'L1-U-1230'")
    viagens = repositorio.obter_horario("L1", QUARTA)["viagens"]
    assert [v["id"] for v in viagens] == ["L1-U-0700", "L1-U-2430"]
    assert repositorio.obter_viagem("L1-U-1230", QUARTA) is None
    instante = datetime(2026, 12, 2, 12, 0, tzinfo=FUSO)
    passagens = repositorio.obter_proximas_passagens("P01", instante, 20)
    assert "L1-U-1230" not in [p["viagem_id"] for p in passagens]


def test_a07_nova_excecao_no_calendario_muda_o_tipo_de_dia(base):
    base.sql(
        "INSERT INTO calendario_excecoes (data, tipo_dia_id, descricao)"
        " VALUES (%s, 'sabado', 'Ponte de teste')",
        (QUINTA,),
    )
    horario = repositorio.obter_horario("L1", QUINTA)
    assert horario["tipo_dia"] == {"id": "sabado", "nome": "Sábado"}
    assert [v["id"] for v in horario["viagens"]] == ["L1-S-0900", "L1-S-1800"]
    assert repositorio.obter_viagem("L1-S-0900", QUINTA)["estado"] == "normal"
    passagens = repositorio.obter_proximas_passagens(
        "P01", datetime(2026, 12, 3, 8, 0, tzinfo=FUSO), 20
    )
    assert [p["viagem_id"] for p in passagens] == ["L1-S-0900", "L1-S-1800"]


def test_a07_viagem_nao_circula_traz_o_tipo_de_dia_lido_da_base(base):
    base.sql("UPDATE tipos_dia SET nome = 'Dia útil (base)' WHERE id = 'util'")
    with pytest.raises(repositorio.ViagemNaoCircula) as erro:
        repositorio.obter_viagem("L1-U-0700", SABADO)
    assert erro.value.tipo_dia == {"id": "util", "nome": "Dia útil (base)"}


def test_a17_viagem_acrescentada_depois_da_meia_noite_passa_para_o_dia_seguinte(base):
    _viagem(base, "L2-U-2500", "L2", "util", [(1, 1500), (2, 1512), (3, 1520)])
    passagens = repositorio.obter_proximas_passagens(
        "P05", datetime(2026, 12, 3, 0, 0, tzinfo=FUSO), 5
    )
    assert passagens[0]["viagem_id"] == "L2-U-2500"
    assert passagens[0]["hora_prevista"] == "2026-12-03T01:20:00+00:00"
