"""RF-17, RF-18: escrita dos horários pelo staff no PostgreSQL (A-15, A-17, RNF-03).

Cada escrita numa transação, com o HorarioAlterado no outbox; o mesmo resultado em memória e na
base (fixture dois_modos); os trincos entre uma viagem e a sequência das paragens da linha; e
nada escrito quando algo falha antes do commit.
"""

from datetime import date

import pytest

from app import dados, repositorio
from tests.integracao.test_integracao_rf15_rf16 import (
    L9,
    _contra_outra_transacao,
    _resultado,
)

HORAS = [7 * 60 + 5, 7 * 60 + 15, 7 * 60 + 30]
VIAGEM = {"id": "V9", "linha_id": "L1", "tipo_dia_id": "util", "horas": HORAS}


def _outbox(base):
    """Os dados de cada HorarioAlterado do outbox, pela ordem da escrita."""
    return [
        registo[0]
        for registo in base.sql(
            "SELECT conteudo->'dados' FROM outbox WHERE tipo = 'HorarioAlterado'"
            " ORDER BY criado_em, evento_id"
        )
    ]


def _outbox_em_memoria():
    return [
        linha["conteudo"]["dados"] for linha in dados.OUTBOX if linha["tipo"] == "HorarioAlterado"
    ]


def _evento(acao, *campos, viagem_id=None, linha_id=None, tipo_dia_id=None, data=None):
    return {
        "acao": acao,
        "viagem_id": viagem_id,
        "linha_id": linha_id,
        "tipo_dia_id": tipo_dia_id,
        "data": data,
        "campos": list(campos),
    }


def _viagem_na_base(base, viagem_id):
    return base.sql(
        "SELECT v.linha_id, v.tipo_dia_id, v.partida_min, v.ativa, vh.ordem, vh.minutos"
        " FROM viagens v LEFT JOIN viagem_horas vh ON vh.viagem_id = v.id"
        " WHERE v.id = %s ORDER BY vh.ordem",
        (viagem_id,),
    )


@pytest.fixture
def falha_antes_do_commit(monkeypatch):
    """O evento é escrito no outbox e a seguir a escrita falha, ainda dentro da transação."""
    original = repositorio._depois_de_alterar_horario

    def escrever_e_falhar(*args, **kwargs):
        original(*args, **kwargs)
        raise RuntimeError("falha simulada antes do commit")

    monkeypatch.setattr(repositorio, "_depois_de_alterar_horario", escrever_e_falhar)


# ---- Tipos de dia e exceções ----


def test_rf17_tipos_de_dia_iguais_nos_dois_modos(dois_modos, base):
    memoria, bd = dois_modos(repositorio.criar_tipo_dia, {"id": "verao", "nome": "Verão"})
    assert memoria == bd == {"id": "verao", "nome": "Verão"}
    memoria, bd = dois_modos(_resultado, repositorio.criar_tipo_dia, {"id": "verao", "nome": "X"})
    assert memoria == bd == "Conflito"
    memoria, bd = dois_modos(repositorio.alterar_tipo_dia, "verao", {"nome": "Verão novo"})
    assert memoria == bd == ({"id": "verao", "nome": "Verão novo"}, True)
    memoria, bd = dois_modos(repositorio.alterar_tipo_dia, "verao", {"nome": "Verão novo"})
    assert (memoria[1], bd[1]) == (False, False)
    memoria, bd = dois_modos(_resultado, repositorio.alterar_tipo_dia, "nao_existe", {"nome": "X"})
    assert memoria == bd == "RecursoNaoEncontrado"
    esperado = [
        _evento("tipo_dia_criado", "nome", tipo_dia_id="verao"),
        _evento("tipo_dia_alterado", "nome", tipo_dia_id="verao"),
    ]
    assert _outbox(base) == _outbox_em_memoria() == esperado


def test_rf17_excecoes_iguais_nos_dois_modos(dois_modos, base):
    data = date(2099, 7, 15)
    nova = {"tipo_dia_id": "sabado", "descricao": "Festa"}
    memoria, bd = dois_modos(repositorio.definir_excecao, data, nova)
    assert memoria == bd == (nova, True)
    memoria, bd = dois_modos(repositorio.definir_excecao, data, nova)
    assert (memoria[1], bd[1]) == (False, False)
    # Substituir só a descrição; e uma exceção já existente nos dados iniciais
    memoria, bd = dois_modos(
        repositorio.definir_excecao, data, {"tipo_dia_id": "sabado", "descricao": "Festa maior"}
    )
    assert (memoria[1], bd[1]) == (True, True)
    memoria, bd = dois_modos(
        repositorio.definir_excecao,
        date(2026, 12, 25),
        {"tipo_dia_id": "domingo_feriado", "descricao": "Natal"},
    )
    assert (memoria[1], bd[1]) == (False, False)
    invalida = {"tipo_dia_id": "nao_existe", "descricao": "d"}
    memoria, bd = dois_modos(_resultado, repositorio.definir_excecao, data, invalida)
    assert memoria == bd == "DadosInvalidos"
    esperado = [
        _evento(
            "excecao_definida", "descricao", "tipo_dia_id", tipo_dia_id="sabado", data="2099-07-15"
        ),
        _evento("excecao_definida", "descricao", tipo_dia_id="sabado", data="2099-07-15"),
    ]
    assert _outbox(base) == _outbox_em_memoria() == esperado
    assert base.sql("SELECT tipo_dia_id FROM calendario_excecoes WHERE data = '2099-07-15'") == [
        ("sabado",)
    ]


# ---- Viagens ----


def test_rf17_criar_viagem_igual_nos_dois_modos(dois_modos, base):
    memoria, bd = dois_modos(repositorio.criar_viagem, VIAGEM)
    assert memoria == bd == {**VIAGEM, "ativa": True, "capacidade": 80}
    assert _viagem_na_base(base, "V9") == [
        ("L1", "util", HORAS[0], True, ordem, minutos)
        for ordem, minutos in enumerate(HORAS, 1)
    ]
    # A viagem nova aparece no horário nos dois modos, com as horas certas
    quarta = date(2099, 1, 7)
    memoria, bd = dois_modos(repositorio.obter_horario, "L1", quarta)
    assert memoria == bd
    assert "V9" in [v["id"] for v in bd["viagens"]]
    esperado = _evento(
        "viagem_criada",
        "horas",
        "linha_id",
        "tipo_dia_id",
        viagem_id="V9",
        linha_id="L1",
        tipo_dia_id="util",
    )
    assert _outbox(base) == _outbox_em_memoria() == [esperado]


@pytest.mark.parametrize(
    "campos, erro",
    [
        ({"linha_id": "L7"}, "DadosInvalidos"),
        ({"tipo_dia_id": "nao_existe"}, "DadosInvalidos"),
        ({"horas": HORAS[:2]}, "DadosInvalidos"),
        ({"id": "L1-U-0700"}, "Conflito"),
    ],
)
def test_rf17_criar_viagem_invalida_nao_escreve_nos_dois_modos(dois_modos, base, campos, erro):
    memoria, bd = dois_modos(_resultado, repositorio.criar_viagem, {**VIAGEM, **campos})
    assert memoria == bd == erro
    assert base.valor("SELECT count(*) FROM viagens") == 12
    assert _outbox(base) == _outbox_em_memoria() == []


def test_rf17_criar_viagem_numa_linha_inativa_da_conflito_nos_dois_modos(dois_modos, base):
    base.sql("UPDATE linhas SET ativa = FALSE WHERE id = 'L2'")
    dados.LINHAS = [{**li, "ativa": li["id"] != "L2"} for li in dados.LINHAS]
    memoria, bd = dois_modos(_resultado, repositorio.criar_viagem, {**VIAGEM, "linha_id": "L2"})
    assert memoria == bd == "Conflito"
    assert _outbox(base) == _outbox_em_memoria() == []


def test_rf17_alterar_e_desativar_viagem_iguais_nos_dois_modos(dois_modos, base):
    dois_modos(repositorio.criar_viagem, VIAGEM)
    novas = [8 * 60, 8 * 60 + 10, 8 * 60 + 20]
    memoria, bd = dois_modos(
        repositorio.alterar_viagem, "V9", {"horas": novas, "tipo_dia_id": "sabado"}
    )
    alterada = {
        **VIAGEM,
        "ativa": True,
        "capacidade": 80,
        "tipo_dia_id": "sabado",
        "horas": novas,
    }
    assert memoria == bd == (alterada, True)
    assert _viagem_na_base(base, "V9")[0][:4] == ("L1", "sabado", novas[0], True)
    memoria, bd = dois_modos(repositorio.alterar_viagem, "V9", {"horas": novas})
    assert (memoria[1], bd[1]) == (False, False)
    memoria, bd = dois_modos(_resultado, repositorio.alterar_viagem, "V9", {"horas": novas[:2]})
    assert memoria == bd == "DadosInvalidos"
    memoria, bd = dois_modos(_resultado, repositorio.alterar_viagem, "nao_existe", {"horas": novas})
    assert memoria == bd == "RecursoNaoEncontrado"
    memoria, bd = dois_modos(repositorio.desativar_viagem, "V9")
    assert memoria[1] is True and bd[1] is True and bd[0]["ativa"] is False
    memoria, bd = dois_modos(repositorio.desativar_viagem, "V9")
    assert (memoria[1], bd[1]) == (False, False)
    memoria, bd = dois_modos(_resultado, repositorio.alterar_viagem, "V9", {"horas": novas})
    assert memoria == bd == "Conflito"
    # Nada se apaga: a viagem desativada e as suas horas continuam na base
    assert len(_viagem_na_base(base, "V9")) == 3
    assert [e["acao"] for e in _outbox(base)] == [
        "viagem_criada",
        "viagem_alterada",
        "viagem_desativada",
    ]
    assert _outbox(base) == _outbox_em_memoria()
    # A viagem desativada já não se consulta
    memoria, bd = dois_modos(repositorio.obter_viagem, "V9", date(2099, 1, 10))
    assert memoria is bd is None


def test_rf17_horas_da_viagem_depois_da_meia_noite_no_dia_de_servico_anterior(dois_modos, base):
    tarde = [23 * 60 + 50, 24 * 60, 24 * 60 + 30]
    dois_modos(repositorio.criar_viagem, {**VIAGEM, "horas": tarde})
    memoria, bd = dois_modos(repositorio.obter_viagem, "V9", date(2099, 1, 7))
    assert memoria == bd
    assert [p["hora_prevista"] for p in bd["passagens"]] == ["23:50", "24:00", "24:30"]
    assert base.valor("SELECT max(minutos) FROM viagem_horas WHERE viagem_id = 'V9'") == 1470


def test_rf17_falha_antes_do_commit_nao_deixa_nada(base, falha_antes_do_commit):
    with pytest.raises(RuntimeError):
        repositorio.criar_viagem(VIAGEM)
    with pytest.raises(RuntimeError):
        repositorio.criar_tipo_dia({"id": "verao", "nome": "Verão"})
    with pytest.raises(RuntimeError):
        repositorio.alterar_viagem("L1-U-0700", {"horas": [1, 2, 3]})
    with pytest.raises(RuntimeError):
        repositorio.desativar_viagem("L1-U-0700")
    assert _viagem_na_base(base, "V9") == []
    assert base.sql("SELECT id FROM tipos_dia WHERE id = 'verao'") == []
    assert base.valor("SELECT ativa FROM viagens WHERE id = 'L1-U-0700'") is True
    assert base.sql("SELECT minutos FROM viagem_horas WHERE viagem_id = 'L1-U-0700'") == [
        (420,),
        (430,),
        (445,),
    ]
    assert _outbox(base) == []


# ---- Trincos entre as viagens e a sequência da linha ----


def test_rf17_criar_viagem_espera_pela_sequencia_e_ve_as_paragens_novas(base):
    repositorio.criar_linha(L9)  # P01, P04, P05
    resultado = _contra_outra_transacao(
        base,
        [
            # O que o substituir_sequencia faz: bloqueia a linha e troca a sequência
            ("SELECT id FROM linhas WHERE id = %s FOR UPDATE", ("L9",)),
            ("DELETE FROM linha_paragens WHERE linha_id = %s", ("L9",)),
            (
                "INSERT INTO linha_paragens (linha_id, paragem_id, ordem)"
                " VALUES (%s, %s, 1), (%s, %s, 2)",
                ("L9", "P01", "L9", "P04"),
            ),
        ],
        lambda: repositorio.criar_viagem({**VIAGEM, "linha_id": "L9"}),
    )
    # Com três horas e já só duas paragens: dá erro em vez de uma viagem incoerente
    assert resultado == "DadosInvalidos"
    assert _viagem_na_base(base, "V9") == []


def test_rf17_substituir_sequencia_espera_pela_viagem_nova_e_ve_que_ja_tem_viagens(base):
    repositorio.criar_linha(L9)
    resultado = _contra_outra_transacao(
        base,
        [
            # O que o criar_viagem faz: lê a linha com FOR SHARE e escreve a viagem e as horas
            ("SELECT id FROM linhas WHERE id = %s FOR SHARE", ("L9",)),
            (
                "INSERT INTO viagens (id, linha_id, tipo_dia_id, partida_min)"
                " VALUES ('V9', 'L9', 'util', 420)",
                (),
            ),
            (
                "INSERT INTO viagem_horas (viagem_id, linha_id, ordem, minutos)"
                " VALUES ('V9', 'L9', 1, 420), ('V9', 'L9', 2, 430), ('V9', 'L9', 3, 440)",
                (),
            ),
        ],
        lambda: repositorio.substituir_sequencia("L9", ["P01", "P05"]),
    )
    assert resultado == "Conflito"
    assert base.sql(
        "SELECT paragem_id FROM linha_paragens WHERE linha_id = 'L9' ORDER BY ordem"
    ) == [("P01",), ("P04",), ("P05",)]
