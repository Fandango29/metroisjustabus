"""Perturbações no PostgreSQL: efeito nas consultas (RF-08) e consulta pública (RF-12).

As perturbações acrescentadas em SQL são copiadas para a memória (_espelhar), para comparar
os dois modos com as mesmas perturbações: a regra de vigência em SQL (_SQL_TERMINA_DEPOIS) tem
de dar o mesmo que a de Python (_termina_depois).
"""

from datetime import UTC, date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app import dados, main, perturbacoes, repositorio
from app.repositorio import FUSO

cliente = TestClient(main.app)

QUARTA = date(2026, 12, 2)
VIAGENS_DE_QUARTA = [
    "L1-U-0700",
    "L1-U-1230",
    "L1-U-2430",
    "L2-U-0730",
    "L2-U-1300",
    "L2-U-1830",
]
INICIO_DE_QUARTA = datetime(2026, 12, 2, 0, 0, tzinfo=FUSO)


def _utc(*partes):
    return datetime(*partes, tzinfo=UTC)


def _inserir(
    base,
    tipo,
    ambito,
    elemento_id,
    inicio,
    fim_previsto=None,
    encerrada_em=None,
    atraso_min=None,
    paragens=(),
):
    perturbacao_id = base.valor(
        """
        INSERT INTO perturbacoes
            (tipo, ambito, elemento_id, descricao, inicio, fim_previsto, encerrada_em, atraso_min)
        VALUES (%s, %s, %s, 'Perturbação de teste', %s, %s, %s, %s)
        RETURNING id
        """,
        (tipo, ambito, elemento_id, inicio, fim_previsto, encerrada_em, atraso_min),
    )
    for paragem_id in paragens:
        base.sql(
            "INSERT INTO perturbacao_paragens_nao_servidas (perturbacao_id, paragem_id)"
            " VALUES (%s, %s)",
            (perturbacao_id, paragem_id),
        )
    return perturbacao_id


_COLUNAS = (
    "id",
    "tipo",
    "ambito",
    "elemento_id",
    "descricao",
    "inicio",
    "fim_previsto",
    "encerrada_em",
    "atraso_min",
    "criada_em",
    "alterada_em",
)


def _espelhar(base, monkeypatch):
    """Põe em dados.PERTURBACOES as perturbações que estão na base."""
    registos = base.sql(
        "SELECT "
        + ", ".join(f"p.{coluna}" for coluna in _COLUNAS)
        + """,
               COALESCE(array_agg(n.paragem_id ORDER BY n.paragem_id)
                        FILTER (WHERE n.paragem_id IS NOT NULL), '{}')
        FROM perturbacoes p
        LEFT JOIN perturbacao_paragens_nao_servidas n ON n.perturbacao_id = p.id
        GROUP BY p.id
        ORDER BY p.id
        """
    )
    monkeypatch.setattr(
        dados,
        "PERTURBACOES",
        [
            {**dict(zip(_COLUNAS, registo[:-1], strict=True)), "paragens_nao_servidas": registo[-1]}
            for registo in registos
        ],
    )


def _nova(tipo, ambito, elemento_id, inicio, fim_previsto=None, atraso_min=None, paragens=()):
    return {
        "tipo": tipo,
        "ambito": ambito,
        "elemento_id": elemento_id,
        "descricao": "Perturbação de teste",
        "inicio": inicio,
        "fim_previsto": fim_previsto,
        "atraso_min": atraso_min,
        "paragens_nao_servidas": list(paragens),
    }


def _sem_datas_de_registo(perturbacao):
    return {
        campo: valor
        for campo, valor in perturbacoes.representacao(perturbacao).items()
        if campo not in ("criada_em", "alterada_em")
    }


# ---- RF-08: efeito no horário, na viagem e nas próximas passagens ----

CENARIOS_RF08 = {
    # O atraso da linha (15) é maior que o da viagem (10): fica o maior
    "atraso_da_linha": (
        _nova("atraso", "linha", "L1", _utc(2026, 11, 1), atraso_min=15),
        {"L1-U-0700": ("atrasada", 15), "L1-U-1230": ("atrasada", 15), "L2-U-1830": ("normal", 0)},
    ),
    # O desvio da paragem afeta as duas linhas; o cancelamento tem prioridade
    "desvio_da_paragem": (
        _nova("desvio", "paragem", "P02", _utc(2026, 11, 1), paragens=["P02"]),
        {"L1-U-1230": ("desviada", 0), "L2-U-1830": ("desviada", 0), "L2-U-1300": ("cancelada", 0)},
    ),
    # Cancelamento da rede inteira só entre as 10:00 e as 14:00 de quarta
    "cancelamento_num_periodo": (
        _nova("cancelamento", "periodo", None, _utc(2026, 12, 2, 10), _utc(2026, 12, 2, 14)),
        {"L1-U-1230": ("cancelada", 0), "L1-U-0700": ("atrasada", 10), "L2-U-1830": ("normal", 0)},
    ),
    # O fim previsto igual à partida (00:30 de quinta, A-17) já não conta
    "fim_igual_a_partida": (
        _nova(
            "atraso", "viagem", "L1-U-2430", _utc(2026, 12, 2), _utc(2026, 12, 3, 0, 30), 5
        ),
        {"L1-U-2430": ("normal", 0)},
    ),
    "fim_um_minuto_depois_da_partida": (
        _nova(
            "atraso", "viagem", "L1-U-2430", _utc(2026, 12, 2), _utc(2026, 12, 3, 0, 31), 5
        ),
        {"L1-U-2430": ("atrasada", 5)},
    ),
}


@pytest.mark.parametrize("cenario", list(CENARIOS_RF08))
def test_rf08_perturbacao_registada_tem_o_mesmo_efeito_nos_dois_modos(dois_modos, cenario):
    nova, esperado = CENARIOS_RF08[cenario]
    em_memoria, na_base = dois_modos(repositorio.registar_perturbacao, nova)
    assert _sem_datas_de_registo(na_base) == _sem_datas_de_registo(em_memoria)

    for linha_id in ("L1", "L2"):
        memoria, base = dois_modos(repositorio.obter_horario, linha_id, QUARTA)
        assert base == memoria
    for paragem_id in ("P01", "P02", "P03", "P05"):
        memoria, base = dois_modos(
            repositorio.obter_proximas_passagens, paragem_id, INICIO_DE_QUARTA, 20
        )
        assert base == memoria
    for viagem_id in VIAGENS_DE_QUARTA:
        memoria, base = dois_modos(repositorio.obter_viagem, viagem_id, QUARTA)
        assert base == memoria
    for viagem_id, (estado, atraso) in esperado.items():
        viagem = repositorio.obter_viagem(viagem_id, QUARTA)
        assert (viagem["estado"], viagem.get("atraso_minutos", 0)) == (estado, atraso), viagem_id


def test_rf08_desvio_marca_a_paragem_nao_servida_nas_proximas_passagens(base):
    _inserir(base, "desvio", "linha", "L1", _utc(2026, 11, 1), paragens=["P02"])
    passagens = repositorio.obter_proximas_passagens("P02", INICIO_DE_QUARTA, 20)
    da_l1 = [p for p in passagens if p["linha_id"] == "L1"]
    assert da_l1
    assert all(p["estado"] == "desviada" and p["servida"] is False for p in da_l1)


# Instante da partida da L1-U-1230 de quarta (12:30 em Lisboa = 12:30 UTC no inverno)
PARTIDA = datetime(2026, 12, 2, 12, 30, tzinfo=FUSO)
MINUTO = timedelta(minutes=1)
HORA = timedelta(hours=1)
ANTES = PARTIDA - HORA

# (campos, entra?) para _ler_perturbacoes(PARTIDA, PARTIDA): início <= partida < fim efetivo
JANELA = {
    "inicio_antes_sem_fim": ({"inicio": ANTES}, True),
    "inicio_igual_a_partida": ({"inicio": PARTIDA}, True),
    "inicio_depois_da_partida": ({"inicio": PARTIDA + MINUTO}, False),
    "fim_previsto_igual_a_partida": ({"inicio": ANTES, "fim_previsto": PARTIDA}, False),
    "fim_previsto_depois": ({"inicio": ANTES, "fim_previsto": PARTIDA + MINUTO}, True),
    # LEAST ignora o NULL do fim previsto: conta o encerramento
    "encerrada_antes_sem_fim": ({"inicio": ANTES, "encerrada_em": PARTIDA - MINUTO}, False),
    "encerrada_depois_sem_fim": ({"inicio": ANTES, "encerrada_em": PARTIDA + HORA}, True),
    # O fim efetivo é o menor dos dois
    "fim_antes_encerrada_depois": (
        {"inicio": ANTES, "fim_previsto": PARTIDA - MINUTO, "encerrada_em": PARTIDA + HORA},
        False,
    ),
    "encerrada_antes_fim_depois": (
        {"inicio": ANTES, "fim_previsto": PARTIDA + HORA, "encerrada_em": PARTIDA - MINUTO},
        False,
    ),
}


@pytest.mark.parametrize("caso", list(JANELA))
def test_rf08_vigencia_em_sql_igual_a_de_python(base, memoria, monkeypatch, caso):
    campos, entra = JANELA[caso]
    nova = _inserir(base, "atraso", "linha", "L1", atraso_min=5, **campos)
    outro = _inserir(base, "outro", "linha", "L1", PARTIDA - HORA)  # nunca muda o estado
    _espelhar(base, monkeypatch)

    na_base = {p["id"] for p in repositorio._ler_perturbacoes(PARTIDA, PARTIDA)}
    monkeypatch.delenv("DATABASE_URL")
    em_memoria = {p["id"] for p in repositorio._ler_perturbacoes(PARTIDA, PARTIDA)}

    assert na_base == em_memoria
    assert (nova in na_base) is entra
    assert outro not in na_base
    assert {1, 2, 3} <= na_base  # as de exemplo, ativas e sem fim


def test_rf08_janela_do_horario_le_perturbacoes_ate_ao_fim_do_dia_de_servico(base):
    # Atraso que começa às 00:00 de quinta: só a viagem das 24:30 de quarta o apanha (A-17)
    _inserir(base, "atraso", "viagem", "L1-U-2430", _utc(2026, 12, 3), atraso_min=7)
    viagens = {v["id"]: v for v in repositorio.obter_horario("L1", QUARTA)["viagens"]}
    assert viagens["L1-U-2430"]["estado"] == "atrasada"
    assert viagens["L1-U-2430"]["atraso_minutos"] == 7


# ---- RF-12: consulta pública ----

AGORA = datetime(2026, 12, 2, 12, 0, tzinfo=FUSO)


@pytest.fixture
def publicas(base, memoria, monkeypatch):
    """As 5 de exemplo e mais 8, espelhadas na memória. Devolve os IDs pelo nome."""
    ids = {
        "linha_L1": _inserir(base, "atraso", "linha", "L1", _utc(2026, 11, 25), atraso_min=5),
        "paragem_P05": _inserir(base, "outro", "paragem", "P05", _utc(2026, 11, 25)),
        "planeada_L2_U_1830": _inserir(
            base, "cancelamento", "viagem", "L2-U-1830", _utc(2026, 12, 10)
        ),
        "terminada": _inserir(
            base, "outro", "periodo", None, _utc(2026, 11, 1), _utc(2026, 11, 15)
        ),
        "encerrada_no_futuro": _inserir(
            base,
            "atraso",
            "viagem",
            "L1-U-1230",
            _utc(2026, 11, 25),
            encerrada_em=_utc(2026, 12, 20),
            atraso_min=3,
        ),
        "desvio_L2": _inserir(base, "desvio", "linha", "L2", _utc(2026, 12, 1), paragens=["P02"]),
        "periodo_comeca_agora": _inserir(base, "outro", "periodo", None, AGORA),
        "periodo_acaba_agora": _inserir(
            base, "outro", "periodo", None, _utc(2026, 12, 1), AGORA
        ),
    }
    _espelhar(base, monkeypatch)
    return ids


FILTROS_RF12 = {
    "sem_filtro": (None, None, {1, 2, 3, 4, 5, 6, 7, 8, 11, 12}),
    "linha_L1": ("L1", None, {1, 4, 5, 6, 12}),
    "linha_L2": ("L2", None, {2, 3, 5, 7, 8, 11, 12}),
    "paragem_P02": (None, "P02", {1, 2, 3, 5, 6, 8, 11, 12}),
    "paragem_P05": (None, "P05", {2, 3, 5, 7, 8, 11, 12}),
    "paragem_P01": (None, "P01", {1, 5, 6, 12}),
    "linha_L1_e_paragem_P05": ("L1", "P05", {5, 12}),
    "linha_L2_e_paragem_P02": ("L2", "P02", {2, 3, 5, 8, 11, 12}),
    "linha_inexistente": ("L9", None, set()),
    "paragem_inexistente": (None, "P99", set()),
    "linha_existente_e_paragem_inexistente": ("L1", "P99", set()),
}


@pytest.mark.parametrize("filtro", list(FILTROS_RF12))
def test_rf12_filtros_iguais_nos_dois_modos(publicas, monkeypatch, filtro):
    linha, paragem, esperados = FILTROS_RF12[filtro]
    # IDs dados pela sequência: confirma que a fixture os criou pela ordem esperada (6 a 13)
    assert sorted(publicas.values()) == list(range(6, 14))

    na_base = repositorio.obter_perturbacoes_publicas(AGORA, linha, paragem)
    monkeypatch.delenv("DATABASE_URL")
    em_memoria = repositorio.obter_perturbacoes_publicas(AGORA, linha, paragem)

    def publicas_(resultado):
        return [perturbacoes.representacao_publica(p, estado) for p, estado in resultado]

    assert publicas_(na_base) == publicas_(em_memoria)
    assert {p["id"] for p, _ in na_base} == esperados


def test_rf12_estados_e_ordem_por_inicio_e_id(publicas):
    resultado = repositorio.obter_perturbacoes_publicas(AGORA)
    estados = {p["id"]: estado for p, estado in resultado}
    assert estados[publicas["planeada_L2_U_1830"]] == "planeada"
    assert estados[5] == "planeada"
    assert estados[publicas["periodo_comeca_agora"]] == "ativa"
    assert estados[1] == "ativa"
    chaves = [(p["inicio"], p["id"]) for p, _ in resultado]
    assert chaves == sorted(chaves)


def test_rf12_paragens_nao_servidas_vem_agregadas(publicas):
    resultado = dict(
        (p["id"], p["paragens_nao_servidas"])
        for p, _ in repositorio.obter_perturbacoes_publicas(AGORA)
    )
    assert resultado[3] == ["P02"]
    assert resultado[publicas["desvio_L2"]] == ["P02"]
    assert resultado[1] == []


@pytest.mark.parametrize(
    "caminho", ["/perturbacoes", "/perturbacoes?linha=L1", "/perturbacoes?linha=L2&paragem=P02"]
)
def test_rf12_api_responde_igual_nos_dois_modos(publicas, dois_modos, monkeypatch, caminho):
    monkeypatch.setattr(main, "_agora", lambda: AGORA)

    def pedir():
        resposta = cliente.get(caminho)
        return resposta.status_code, resposta.json()

    memoria, base = dois_modos(pedir)
    assert base == memoria
    assert base[0] == 200 and base[1]
