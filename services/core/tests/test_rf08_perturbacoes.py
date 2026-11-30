"""RF-08: horários e viagens refletem as perturbações ativas (A-08, A-09, A-17).

Cada teste define as suas perturbações em dados.PERTURBACOES; as datas são as de test_core.py.
"""

import logging
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from app import dados, repositorio

LISBOA = ZoneInfo("Europe/Lisbon")
# Partida planeada da L1-U-1230 na quarta 2/12 (inverno: Lisboa = UTC)
PARTIDA = datetime(2026, 12, 2, 12, 30, tzinfo=LISBOA)
UM_MINUTO = timedelta(minutes=1)
PARAGENS_L1 = ["P01", "P02", "P03"]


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
