"""Dados de demonstração da rede (#153, deploy/dev/init-db/06-dados-demo.sql).

A base comum não tem o script 06 (é comparada com app/dados.py): cada teste aplica-o por cima
dos dados de exemplo, como o migrar.sh faz em dev e em produção.
"""

from datetime import date, datetime

import psycopg

from app import repositorio
from app.repositorio import FUSO
from tests.integracao.base_testes import correr_script, script_demo

QUARTA = date(2026, 12, 2)
SABADO = date(2026, 12, 5)
DOMINGO = date(2026, 12, 6)
FERIADO = date(2026, 12, 1)  # terça-feira no calendário de exceções (A-07)

SEQUENCIAS = {
    "L3": ["P01", "P21", "P22", "P02", "P23", "P24", "P25", "P26"],
    "L4": ["P04", "P27", "P28", "P02", "P29", "P30", "P31", "P32", "P33"],
    "L5": ["P03", "P34", "P35", "P36", "P37", "P38", "P05"],
    "L6": ["P01", "P39", "P40", "P41", "P28", "P42", "P43", "P44", "P45", "P46"],
}
PARTIDAS = [f"{h:02d}:00" for h in range(6, 24)]
TABELAS = ("linhas", "paragens", "linha_paragens", "viagens", "viagem_horas")


def _aplicar_demo(base):
    with psycopg.connect(base.url, autocommit=True) as ligacao:
        correr_script(ligacao, script_demo())


def _contagens(base):
    return {tabela: base.valor(f"SELECT count(*) FROM {tabela}") for tabela in TABELAS}


def _exemplo(base):
    """Tudo o que é da L1, da L2 e das paragens P01 a P05, com todas as colunas."""
    consultas = {
        "linhas": "SELECT * FROM linhas WHERE id IN ('L1', 'L2') ORDER BY id",
        "paragens": "SELECT * FROM paragens WHERE id <= 'P05' ORDER BY id",
        "linha_paragens": "SELECT * FROM linha_paragens WHERE linha_id IN ('L1', 'L2')"
        " ORDER BY linha_id, ordem",
        "viagens": "SELECT * FROM viagens WHERE linha_id IN ('L1', 'L2') ORDER BY id",
        "viagem_horas": "SELECT * FROM viagem_horas WHERE linha_id IN ('L1', 'L2')"
        " ORDER BY viagem_id, ordem",
    }
    return {nome: base.sql(sql) for nome, sql in consultas.items()}


def test_rf01_demo_acrescenta_l3_a_l6_sem_alterar_l1_l2(base):
    antes = _exemplo(base)
    _aplicar_demo(base)
    assert _exemplo(base) == antes
    assert [li["id"] for li in repositorio.obter_linhas()] == ["L1", "L2", "L3", "L4", "L5", "L6"]
    assert _contagens(base) == {
        "linhas": 6,
        "paragens": 31,
        "linha_paragens": 6 + sum(len(s) for s in SEQUENCIAS.values()),
        "viagens": 12 + 4 * 3 * 18,
        "viagem_horas": 36 + 3 * 18 * sum(len(s) for s in SEQUENCIAS.values()),
    }


def test_rnf18_demo_volta_a_correr_sem_duplicar(base):
    _aplicar_demo(base)
    antes = _contagens(base), _exemplo(base)
    _aplicar_demo(base)
    assert (_contagens(base), _exemplo(base)) == antes


def test_rf02_demo_sequencias_com_6_a_10_paragens(base):
    _aplicar_demo(base)
    for linha_id, sequencia in SEQUENCIAS.items():
        paragens = repositorio.obter_paragens(linha_id)
        assert [(p["id"], p["ordem"]) for p in paragens] == [
            (paragem_id, ordem) for ordem, paragem_id in enumerate(sequencia, start=1)
        ]
        assert 6 <= len(paragens) <= 10


def test_rf03_demo_correspondencias_nas_paragens_partilhadas(base):
    _aplicar_demo(base)
    linhas = {
        paragem_id: [li["id"] for li in repositorio.obter_paragem(paragem_id)["linhas"]]
        for paragem_id in ("P01", "P02", "P03", "P04", "P05", "P28")
    }
    assert linhas == {
        "P01": ["L1", "L3", "L6"],
        "P02": ["L1", "L2", "L3", "L4"],
        "P03": ["L1", "L5"],
        "P04": ["L2", "L4"],
        "P05": ["L2", "L5"],
        "P28": ["L4", "L6"],
    }


def test_rf04_demo_horario_de_hora_a_hora_em_todos_os_tipos_de_dia(base):
    _aplicar_demo(base)
    letras = {QUARTA: "U", SABADO: "S", DOMINGO: "D", FERIADO: "D"}
    for linha_id, sequencia in SEQUENCIAS.items():
        for data, letra in letras.items():
            viagens = repositorio.obter_horario(linha_id, data)["viagens"]
            assert [v["partida"] for v in viagens] == PARTIDAS
            assert [v["id"] for v in viagens] == [
                f"{linha_id}-{letra}-{p.replace(':', '')}" for p in PARTIDAS
            ]
            for viagem in viagens:
                passagens = viagem["passagens"]
                assert [p["paragem_id"] for p in passagens] == sequencia
                horas = [p["hora_prevista"] for p in passagens]
                assert horas[0] == viagem["partida"]
                assert horas == sorted(horas) and len(set(horas)) == len(horas)
                assert horas[-1] < "24:00"


def test_rf05_rf06_demo_consultas_de_passagens_e_viagem(base):
    _aplicar_demo(base)
    passagens = repositorio.obter_proximas_passagens(
        "P28", datetime(2026, 12, 2, 9, 0, tzinfo=FUSO), 4
    )
    assert {p["linha_id"] for p in passagens} == {"L4", "L6"}
    viagem = repositorio.obter_viagem("L6-U-0900", QUARTA)
    assert viagem["estado"] == "normal"
    assert [p["paragem_id"] for p in viagem["passagens"]] == SEQUENCIAS["L6"]


def test_rf16_demo_nao_mexe_numa_linha_existente_com_o_mesmo_id(base):
    base.sql("INSERT INTO linhas (id, nome) VALUES ('L3', 'Circular do staff')")
    base.sql(
        "INSERT INTO linha_paragens (linha_id, paragem_id, ordem)"
        " VALUES ('L3', 'P03', 1), ('L3', 'P05', 2)"
    )
    _aplicar_demo(base)
    assert base.sql("SELECT nome FROM linhas WHERE id = 'L3'") == [("Circular do staff",)]
    assert [p["id"] for p in repositorio.obter_paragens("L3")] == ["P03", "P05"]
    assert base.valor("SELECT count(*) FROM viagens WHERE linha_id = 'L3'") == 0
    for linha_id in ("L4", "L5", "L6"):
        assert base.valor("SELECT count(*) FROM viagens WHERE linha_id = %s", (linha_id,)) == 54
