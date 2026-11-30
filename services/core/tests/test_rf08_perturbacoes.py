"""RF-08: horários e viagens refletem as perturbações ativas (A-08, A-09, A-17).

Cada teste define as suas perturbações em dados.PERTURBACOES; as datas são as de test_core.py.
"""

import logging
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app import dados, repositorio
from app.main import app

cliente = TestClient(app)

QUARTA = "2026-12-02"
SEXTA = "2026-12-04"
SABADO = "2026-12-05"
LISBOA = ZoneInfo("Europe/Lisbon")
# Partida planeada da L1-U-1230 na quarta 2/12 (inverno: Lisboa = UTC)
PARTIDA = datetime(2026, 12, 2, 12, 30, tzinfo=LISBOA)
UM_MINUTO = timedelta(minutes=1)
PARAGENS_L1 = ["P01", "P02", "P03"]


def _utc(*campos):
    return datetime(*campos, tzinfo=UTC)


def _perturbacao(tipo="atraso", ambito="viagem", elemento_id="L1-U-1230", **campos):
    """Perturbação com os campos de dados.PERTURBACOES; ativa desde 1/11, sem fim."""
    return {
        "id": 99,
        "tipo": tipo,
        "ambito": ambito,
        "elemento_id": None if ambito == "periodo" else elemento_id,
        "descricao": "Perturbação de teste",
        "inicio": datetime(2026, 11, 1, tzinfo=LISBOA),
        "fim_previsto": None,
        "encerrada_em": None,
        "atraso_min": 10 if tipo == "atraso" else None,
        "paragens_nao_servidas": ["P02"] if tipo == "desvio" else [],
        **campos,
    }


def _efeito(*perturbacoes, viagem_id="L1-U-1230", linha_id="L1", paragens=PARAGENS_L1):
    return repositorio._efeito(list(perturbacoes), viagem_id, linha_id, paragens, PARTIDA)


# Regra única (_efeito): tipos


def test_rf08_sem_perturbacoes_estado_normal():
    assert _efeito() == ("normal", 0, set())


def test_rf08_atraso_da_estado_atrasada_com_minutos():
    assert _efeito(_perturbacao("atraso", atraso_min=15)) == ("atrasada", 15, set())


def test_rf08_cancelamento_da_estado_cancelada():
    assert _efeito(_perturbacao("cancelamento")) == ("cancelada", 0, set())


def test_rf08_desvio_da_estado_desviada_com_paragens_nao_servidas():
    assert _efeito(_perturbacao("desvio", paragens_nao_servidas=["P02", "P03"])) == (
        "desviada",
        0,
        {"P02", "P03"},
    )


def test_rf08_tipo_outro_nao_muda_o_estado():
    assert _efeito(_perturbacao("outro")) == ("normal", 0, set())


# Âmbito


@pytest.mark.parametrize(
    ("ambito", "elemento_id", "afeta"),
    [
        ("viagem", "L1-U-1230", True),
        ("viagem", "L1-U-0700", False),
        ("linha", "L1", True),
        ("linha", "L2", False),
        ("paragem", "P03", True),  # do percurso da L1
        ("paragem", "P05", False),  # só da L2
        ("periodo", None, True),
    ],
)
def test_rf08_ambito_viagem_linha_paragem_e_periodo(ambito, elemento_id, afeta):
    estado, _, _ = _efeito(_perturbacao("cancelamento", ambito, elemento_id))
    assert estado == ("cancelada" if afeta else "normal")


# Vigência na partida planeada


def test_rf08_inicio_igual_a_partida_conta():
    assert _efeito(_perturbacao(inicio=PARTIDA))[0] == "atrasada"


def test_rf08_inicio_um_minuto_depois_da_partida_ainda_nao_conta():
    # Planeada para depois: ainda não conta
    assert _efeito(_perturbacao(inicio=PARTIDA + UM_MINUTO))[0] == "normal"


def test_rf08_fim_previsto_igual_a_partida_ja_nao_conta():
    assert _efeito(_perturbacao(fim_previsto=PARTIDA))[0] == "normal"


def test_rf08_fim_previsto_um_minuto_depois_da_partida_conta():
    assert _efeito(_perturbacao(fim_previsto=PARTIDA + UM_MINUTO))[0] == "atrasada"


def test_rf08_encerrada_antes_da_partida_nao_conta():
    encerrada = _perturbacao(encerrada_em=PARTIDA - UM_MINUTO)
    assert _efeito(encerrada)[0] == "normal"


def test_rf08_encerrada_depois_da_partida_conta_para_essa_viagem():
    # A viagem partiu antes do encerramento: a consulta dessa data mostra o efeito
    assert _efeito(_perturbacao(encerrada_em=PARTIDA + UM_MINUTO))[0] == "atrasada"


def test_rf08_encerramento_antes_do_fim_previsto_termina_a_vigencia():
    perturbacao = _perturbacao(
        fim_previsto=PARTIDA + timedelta(hours=2), encerrada_em=PARTIDA - UM_MINUTO
    )
    assert _efeito(perturbacao)[0] == "normal"


def test_rf08_vigencia_compara_instantes_de_fusos_diferentes():
    # 12:30 em Lisboa (inverno, UTC) é o mesmo instante que 13:30 em Madrid (UTC+1)
    madrid = ZoneInfo("Europe/Madrid")
    assert _efeito(_perturbacao(inicio=datetime(2026, 12, 2, 13, 30, tzinfo=madrid)))[0] == (
        "atrasada"
    )
    assert _efeito(_perturbacao(fim_previsto=datetime(2026, 12, 2, 13, 30, tzinfo=madrid)))[0] == (
        "normal"
    )


# Várias perturbações na mesma viagem


def test_rf08_cancelamento_tem_prioridade_sobre_desvio_e_atraso():
    estado, _, _ = _efeito(
        _perturbacao("atraso"), _perturbacao("desvio"), _perturbacao("cancelamento")
    )
    assert estado == "cancelada"


def test_rf08_desvio_tem_prioridade_sobre_atraso_e_os_efeitos_combinam():
    assert _efeito(_perturbacao("atraso", atraso_min=5), _perturbacao("desvio")) == (
        "desviada",
        5,
        {"P02"},
    )


def test_rf08_varios_atrasos_conta_o_maior():
    assert _efeito(
        _perturbacao("atraso", atraso_min=10), _perturbacao("atraso", "linha", "L1", atraso_min=5)
    ) == ("atrasada", 10, set())


def test_rf08_varios_desvios_juntam_as_paragens_nao_servidas():
    assert _efeito(
        _perturbacao("desvio", paragens_nao_servidas=["P02"]),
        _perturbacao("desvio", "periodo", paragens_nao_servidas=["P03"]),
    ) == ("desviada", 0, {"P02", "P03"})


def test_rf08_so_contam_as_perturbacoes_em_vigor_entre_varias():
    encerrada = _perturbacao("cancelamento", encerrada_em=PARTIDA - UM_MINUTO)
    planeada = _perturbacao("desvio", inicio=PARTIDA + UM_MINUTO)
    assert _efeito(encerrada, planeada, _perturbacao("atraso")) == ("atrasada", 10, set())


def test_rf08_aplicar_efeito_soma_o_atraso_e_marca_nao_servidas():
    passagens = [{"paragem_id": p, "minutos": m} for p, m in [("P01", 750), ("P02", 760)]]
    assert repositorio._aplicar_efeito(passagens, 10, {"P02"}) == [
        {"paragem_id": "P01", "minutos": 760},
        {"paragem_id": "P02", "minutos": 770, "servida": False},
    ]


# Leitura das perturbações (uma vez por pedido)


def test_rf08_leitura_em_memoria_deixa_de_fora_outro_e_fora_da_janela(monkeypatch):
    perturbacoes = [
        _perturbacao("atraso", id=1),
        _perturbacao("outro", id=2),
        _perturbacao("cancelamento", id=3, inicio=PARTIDA + timedelta(days=1)),
        _perturbacao("desvio", id=4, fim_previsto=PARTIDA - timedelta(days=1)),
        _perturbacao("desvio", id=5, encerrada_em=PARTIDA - timedelta(days=1)),
    ]
    monkeypatch.setattr(dados, "PERTURBACOES", perturbacoes)
    lidas = repositorio._ler_perturbacoes(PARTIDA, PARTIDA + timedelta(hours=1))
    assert [p["id"] for p in lidas] == [1]


def test_rf08_leitura_regista_log_so_com_os_ids(monkeypatch, caplog):
    monkeypatch.setattr(dados, "PERTURBACOES", [_perturbacao(id=7)])
    with caplog.at_level(logging.INFO, logger="app.repositorio"):
        repositorio._ler_perturbacoes(PARTIDA, PARTIDA)
    registos = [r for r in caplog.records if r.getMessage() == "perturbações lidas"]
    assert len(registos) == 1
    assert registos[0].dados == {"perturbacoes": [7]}


class _LigacaoFalsa:
    """Ligação que regista as consultas e devolve as linhas dadas."""

    def __init__(self, linhas):
        self.linhas = linhas
        self.consultas = []

    def execute(self, sql, parametros):
        self.consultas.append((sql, parametros))
        return self

    def fetchall(self):
        return self.linhas

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


def test_rf08_leitura_na_base_de_dados_usa_parametros(monkeypatch):
    monkeypatch.setattr(repositorio, "_url_base_dados", lambda: "postgresql://falso")
    ligacao = _LigacaoFalsa([_perturbacao(id=1)])
    desde, ate = PARTIDA, PARTIDA + timedelta(hours=1)
    lidas = repositorio._ler_perturbacoes(desde, ate, ligacao)
    assert [p["id"] for p in lidas] == [1]
    [(sql, parametros)] = ligacao.consultas
    assert parametros == (["cancelamento", "desvio", "atraso"], ate, desde)
    assert sql.count("%s") == 3
    assert "outro" not in sql and "2026" not in sql


def test_rf08_leitura_na_base_de_dados_sem_ligacao_abre_uma(monkeypatch):
    ligacao = _LigacaoFalsa([])
    ligacoes = []

    def ligar(url, **_):
        ligacoes.append(url)
        return ligacao

    monkeypatch.setattr(repositorio, "_url_base_dados", lambda: "postgresql://falso")
    monkeypatch.setattr(repositorio.psycopg, "connect", ligar)
    assert repositorio._ler_perturbacoes(PARTIDA, PARTIDA) == []
    assert ligacoes == ["postgresql://falso"]
    assert len(ligacao.consultas) == 1


# Endpoints


@pytest.fixture
def perturbacoes(monkeypatch):
    """Põe as perturbações dadas em dados.PERTURBACOES (por omissão nenhuma)."""

    def definir(*lista):
        monkeypatch.setattr(dados, "PERTURBACOES", list(lista))

    definir()
    return definir


@pytest.fixture
def leituras(monkeypatch):
    """Conta as leituras de perturbações feitas por pedido."""
    chamadas = []
    original = repositorio._ler_perturbacoes

    def contar(*args, **kwargs):
        chamadas.append(args)
        return original(*args, **kwargs)

    monkeypatch.setattr(repositorio, "_ler_perturbacoes", contar)
    return chamadas


# RF-06: detalhe de uma viagem


def _viagem(viagem_id="L1-U-1230", data=QUARTA):
    resposta = cliente.get(f"/viagens/{viagem_id}", params={"data": data})
    assert resposta.status_code == 200
    return resposta.json()


def _horas(passagens):
    return [p["hora_prevista"] for p in passagens]


def test_rf08_rf06_atraso_soma_as_horas_e_mantem_a_partida(perturbacoes):
    perturbacoes(_perturbacao("atraso", atraso_min=10))
    viagem = _viagem()
    assert viagem["estado"] == "atrasada"
    assert viagem["atraso_minutos"] == 10
    assert viagem["partida"] == "12:30"
    assert _horas(viagem["passagens"]) == ["12:40", "12:50", "13:05"]
    assert all("servida" not in p for p in viagem["passagens"])


def test_rf08_rf06_cancelamento_mantem_a_viagem_marcada_como_cancelada(perturbacoes):
    perturbacoes(_perturbacao("cancelamento"))
    viagem = _viagem()
    assert viagem["estado"] == "cancelada"
    assert "atraso_minutos" not in viagem
    assert _horas(viagem["passagens"]) == ["12:30", "12:40", "12:55"]


def test_rf08_rf06_desvio_marca_as_paragens_nao_servidas(perturbacoes):
    perturbacoes(_perturbacao("desvio", paragens_nao_servidas=["P02"]))
    viagem = _viagem()
    assert viagem["estado"] == "desviada"
    assert viagem["passagens"] == [
        {"paragem_id": "P01", "nome": "Estação Central", "hora_prevista": "12:30"},
        {
            "paragem_id": "P02",
            "nome": "Praça da República",
            "hora_prevista": "12:40",
            "servida": False,
        },
        {"paragem_id": "P03", "nome": "Hospital", "hora_prevista": "12:55"},
    ]


def test_rf08_rf06_outro_mantem_estado_normal(perturbacoes):
    perturbacoes(_perturbacao("outro"), _perturbacao("outro", "paragem", "P03"))
    viagem = _viagem()
    assert viagem["estado"] == "normal"
    assert "atraso_minutos" not in viagem


def test_rf08_rf06_varias_perturbacoes_desviada_com_atraso(perturbacoes):
    perturbacoes(
        _perturbacao("atraso", "linha", "L1", atraso_min=5),
        _perturbacao("desvio", "paragem", "P01", paragens_nao_servidas=["P03"]),
    )
    viagem = _viagem()
    assert viagem["estado"] == "desviada"
    assert viagem["atraso_minutos"] == 5
    assert _horas(viagem["passagens"]) == ["12:35", "12:45", "13:00"]
    assert [p.get("servida", True) for p in viagem["passagens"]] == [True, True, False]


def test_rf08_rf06_limites_do_periodo_na_partida(perturbacoes):
    perturbacoes(_perturbacao("cancelamento", inicio=PARTIDA))
    assert _viagem()["estado"] == "cancelada"
    perturbacoes(_perturbacao("cancelamento", fim_previsto=PARTIDA))
    assert _viagem()["estado"] == "normal"


def test_rf08_rf06_planeada_e_encerrada_nao_contam(perturbacoes):
    perturbacoes(
        _perturbacao("cancelamento", inicio=PARTIDA + UM_MINUTO),
        _perturbacao("desvio", encerrada_em=PARTIDA - UM_MINUTO),
    )
    assert _viagem()["estado"] == "normal"


def test_rf08_rf06_depois_da_meia_noite_usa_o_dia_civil_seguinte(perturbacoes):
    # A L1-U-2430 de sexta 4/12 parte no sábado 5/12 às 00:30 de Lisboa (A-17)
    sabado_0030 = datetime(2026, 12, 5, 0, 30, tzinfo=LISBOA)
    perturbacoes(_perturbacao("atraso", elemento_id="L1-U-2430", inicio=sabado_0030))
    viagem = _viagem("L1-U-2430", SEXTA)
    assert viagem["estado"] == "atrasada"
    assert viagem["partida"] == "24:30"
    assert _horas(viagem["passagens"]) == ["24:40", "24:50", "25:05"]
    perturbacoes(_perturbacao("atraso", elemento_id="L1-U-2430", inicio=sabado_0030 + UM_MINUTO))
    assert _viagem("L1-U-2430", SEXTA)["estado"] == "normal"


def test_rf08_rf06_hora_de_verao_compara_no_fuso_de_lisboa(perturbacoes):
    # 1/7/2027 (quinta): a partida das 07:00 de Lisboa são 06:00 UTC
    perturbacoes(_perturbacao("cancelamento", elemento_id="L1-U-0700", inicio=_utc(2027, 7, 1, 6)))
    assert _viagem("L1-U-0700", "2027-07-01")["estado"] == "cancelada"
    perturbacoes(
        _perturbacao("cancelamento", elemento_id="L1-U-0700", inicio=_utc(2027, 7, 1, 6, 1))
    )
    assert _viagem("L1-U-0700", "2027-07-01")["estado"] == "normal"


def test_rf08_rf06_le_as_perturbacoes_uma_vez(perturbacoes, leituras):
    _viagem()
    assert len(leituras) == 1


def test_rf08_rf06_regista_o_estado_no_log_sem_dados_da_perturbacao(perturbacoes, caplog):
    perturbacoes(_perturbacao("cancelamento"))
    with caplog.at_level(logging.INFO, logger="app"):
        _viagem()
    [registo] = [r for r in caplog.records if r.getMessage() == "viagem consultada"]
    assert registo.dados["estado"] == "cancelada"
    # Só IDs e estados: a descrição (texto livre do staff) não vai para os logs
    assert caplog.records
    assert all("Perturbação de teste" not in str(vars(r)) for r in caplog.records)


# RF-05: próximas passagens (P02: L1 passa 10 min depois da partida, L2 12 min)


def _proximas(paragem_id="P02", **params):
    resposta = cliente.get(f"/paragens/{paragem_id}/proximas-passagens", params=params)
    assert resposta.status_code == 200
    return resposta.json()


def _resumo(passagens):
    return [(p["viagem_id"], p["hora_prevista"][11:16], p["estado"]) for p in passagens]


def test_rf08_rf05_atraso_muda_a_hora_e_o_estado(perturbacoes):
    perturbacoes(_perturbacao("atraso", elemento_id="L1-U-0700", atraso_min=10))
    passagens = _proximas(a_partir_de=f"{QUARTA}T07:00", limite="2")
    assert passagens[0] == {
        "viagem_id": "L1-U-0700",
        "linha_id": "L1",
        "hora_prevista": "2026-12-02T07:20:00+00:00",
        "estado": "atrasada",
        "atraso_minutos": 10,
    }
    assert passagens[1] == {
        "viagem_id": "L2-U-0730",
        "linha_id": "L2",
        "hora_prevista": "2026-12-02T07:42:00+00:00",
        "estado": "prevista",
    }


def test_rf08_rf05_passagem_atrasada_volta_a_entrar_nas_proximas(perturbacoes):
    # Planeada às 07:10: a partir das 07:15 já não apareceria
    assert _proximas(a_partir_de=f"{QUARTA}T07:15")[0]["viagem_id"] == "L2-U-0730"
    perturbacoes(_perturbacao("atraso", elemento_id="L1-U-0700", atraso_min=10))
    assert _resumo(_proximas(a_partir_de=f"{QUARTA}T07:15", limite="2")) == [
        ("L1-U-0700", "07:20", "atrasada"),
        ("L2-U-0730", "07:42", "prevista"),
    ]


def test_rf08_rf05_atraso_reordena_pela_hora_ajustada(perturbacoes):
    perturbacoes(_perturbacao("atraso", elemento_id="L1-U-0700", atraso_min=40))
    assert _resumo(_proximas(a_partir_de=f"{QUARTA}T07:00", limite="2")) == [
        ("L2-U-0730", "07:42", "prevista"),
        ("L1-U-0700", "07:50", "atrasada"),
    ]


def test_rf08_rf05_cancelada_continua_a_aparecer(perturbacoes):
    perturbacoes(_perturbacao("cancelamento", elemento_id="L1-U-0700"))
    assert _resumo(_proximas(a_partir_de=f"{QUARTA}T07:00", limite="2")) == [
        ("L1-U-0700", "07:10", "cancelada"),
        ("L2-U-0730", "07:42", "prevista"),
    ]


def test_rf08_rf05_desvio_marca_a_paragem_nao_servida(perturbacoes):
    perturbacoes(_perturbacao("desvio", elemento_id="L2-U-0730", paragens_nao_servidas=["P02"]))
    na_p02 = _proximas(a_partir_de=f"{QUARTA}T07:30", limite="1")[0]
    assert na_p02 == {
        "viagem_id": "L2-U-0730",
        "linha_id": "L2",
        "hora_prevista": "2026-12-02T07:42:00+00:00",
        "estado": "desviada",
        "servida": False,
    }
    # Na P04 a mesma viagem está desviada, mas passa
    na_p04 = _proximas("P04", a_partir_de=f"{QUARTA}T07:00", limite="1")[0]
    assert na_p04["estado"] == "desviada"
    assert "servida" not in na_p04


def test_rf08_rf05_outro_fica_prevista(perturbacoes):
    perturbacoes(_perturbacao("outro", "paragem", "P02"))
    passagens = _proximas(a_partir_de=f"{QUARTA}T00:00", limite="20")
    assert {p["estado"] for p in passagens} == {"prevista"}


def test_rf08_rf05_ambito_linha_so_afeta_essa_linha(perturbacoes):
    perturbacoes(_perturbacao("atraso", "linha", "L2", atraso_min=5))
    passagens = _proximas(a_partir_de=f"{QUARTA}T00:00", limite="20")
    assert {(p["linha_id"], p["estado"]) for p in passagens} == {
        ("L1", "prevista"),
        ("L2", "atrasada"),
    }


def test_rf08_rf05_ambito_periodo_afeta_toda_a_rede_so_no_periodo(perturbacoes):
    # Das 12:00 às 14:00 de quarta: L1-U-1230 e L2-U-1300 partem nesse período
    perturbacoes(
        _perturbacao(
            "cancelamento",
            "periodo",
            inicio=_utc(2026, 12, 2, 12),
            fim_previsto=_utc(2026, 12, 2, 14),
        )
    )
    assert _resumo(_proximas(a_partir_de=f"{QUARTA}T00:00", limite="20")) == [
        ("L1-U-0700", "07:10", "prevista"),
        ("L2-U-0730", "07:42", "prevista"),
        ("L1-U-1230", "12:40", "cancelada"),
        ("L2-U-1300", "13:12", "cancelada"),
        ("L2-U-1830", "18:42", "prevista"),
        ("L1-U-2430", "00:40", "prevista"),
    ]


def test_rf08_rf05_vigencia_conta_na_partida_e_nao_na_hora_da_paragem(perturbacoes):
    # A L1-U-0700 parte às 07:00 e passa na P02 às 07:10
    partida = datetime(2026, 12, 2, 7, 0, tzinfo=LISBOA)
    perturbacoes(_perturbacao("cancelamento", elemento_id="L1-U-0700", inicio=partida))
    assert _proximas(a_partir_de=f"{QUARTA}T07:00")[0]["estado"] == "cancelada"
    perturbacoes(_perturbacao("cancelamento", elemento_id="L1-U-0700", inicio=partida + UM_MINUTO))
    assert _proximas(a_partir_de=f"{QUARTA}T07:00")[0]["estado"] == "prevista"
    perturbacoes(_perturbacao("cancelamento", elemento_id="L1-U-0700", fim_previsto=partida))
    assert _proximas(a_partir_de=f"{QUARTA}T07:00")[0]["estado"] == "prevista"


def test_rf08_rf05_planeada_e_encerrada_nao_contam(perturbacoes):
    partida = datetime(2026, 12, 2, 7, 0, tzinfo=LISBOA)
    perturbacoes(
        _perturbacao("cancelamento", elemento_id="L1-U-0700", inicio=partida + timedelta(days=1)),
        _perturbacao("atraso", elemento_id="L1-U-0700", encerrada_em=partida - UM_MINUTO),
    )
    assert _resumo(_proximas(a_partir_de=f"{QUARTA}T07:00", limite="1")) == [
        ("L1-U-0700", "07:10", "prevista")
    ]


def test_rf08_rf05_varias_perturbacoes_na_mesma_viagem(perturbacoes):
    perturbacoes(
        _perturbacao("atraso", elemento_id="L2-U-0730", atraso_min=3),
        _perturbacao("desvio", "linha", "L2", paragens_nao_servidas=["P02"]),
    )
    passagem = _proximas(a_partir_de=f"{QUARTA}T07:30", limite="1")[0]
    assert passagem["estado"] == "desviada"
    assert passagem["atraso_minutos"] == 3
    assert passagem["hora_prevista"] == "2026-12-02T07:45:00+00:00"
    assert passagem["servida"] is False


def test_rf08_rf05_depois_da_meia_noite_com_atraso(perturbacoes):
    # L1-U-2430 de sexta: parte sábado 00:30 e passa na P02 às 00:40
    sabado_0030 = datetime(2026, 12, 5, 0, 30, tzinfo=LISBOA)
    perturbacoes(_perturbacao("atraso", elemento_id="L1-U-2430", inicio=sabado_0030, atraso_min=10))
    assert _proximas(a_partir_de=f"{SABADO}T00:10")[0] == {
        "viagem_id": "L1-U-2430",
        "linha_id": "L1",
        "hora_prevista": "2026-12-05T00:50:00+00:00",
        "estado": "atrasada",
        "atraso_minutos": 10,
    }
    # Às 00:45 a passagem planeada (00:40) já tinha passado; atrasada ainda aparece
    assert _proximas(a_partir_de=f"{SABADO}T00:45")[0]["viagem_id"] == "L1-U-2430"


def test_rf08_rf05_le_as_perturbacoes_uma_vez(perturbacoes, leituras):
    _proximas(a_partir_de=f"{QUARTA}T00:00", limite="20")
    assert len(leituras) == 1
    # Janela: do início do dia de serviço anterior ao fim do próprio dia (horas até 48:00)
    [(desde, ate)] = leituras
    assert desde == datetime(2026, 12, 1, 0, 0, tzinfo=LISBOA)
    assert ate == datetime(2026, 12, 4, 0, 0, tzinfo=LISBOA)
