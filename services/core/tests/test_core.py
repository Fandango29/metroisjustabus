import logging
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

import psycopg
import pytest
from fastapi.testclient import TestClient

from app import dados, main, repositorio
from app.main import app

cliente = TestClient(app)


@pytest.fixture(autouse=True)
def sem_perturbacoes(monkeypatch):
    """Os testes das #9 a #12 veem a rede sem perturbações.

    As perturbações de exemplo estão ativas desde 20/11 sem fim e afetariam as datas usadas
    aqui. O efeito das perturbações (RF-08) é testado em test_rf08_perturbacoes.py.
    """
    monkeypatch.setattr(dados, "PERTURBACOES", [])


def test_rnf12_health_responde_ok():
    resposta = cliente.get("/health")
    assert resposta.status_code == 200
    assert resposta.json() == {"status": "ok"}


def test_rnf17_version_devolve_sha_do_commit(monkeypatch):
    monkeypatch.setenv("APP_COMMIT_SHA", "abc1234")
    resposta = cliente.get("/version")
    assert resposta.status_code == 200
    assert resposta.json()["commit"] == "abc1234"


def test_rnf17_version_sem_sha_devolve_desconhecido(monkeypatch):
    monkeypatch.delenv("APP_COMMIT_SHA", raising=False)
    resposta = cliente.get("/version")
    assert resposta.json()["commit"] == "desconhecido"


def test_rf01_lista_linhas():
    resposta = cliente.get("/linhas")
    assert resposta.status_code == 200
    linhas = resposta.json()
    assert len(linhas) > 0
    assert all("id" in linha and "nome" in linha for linha in linhas)


def test_rf01_lista_linhas_so_com_id_e_nome():
    linhas = cliente.get("/linhas").json()
    assert all(set(linha) == {"id", "nome"} for linha in linhas)


def test_rf02_lista_paragens_de_uma_linha():
    resposta = cliente.get("/linhas/L1/paragens")
    assert resposta.status_code == 200
    ordens = [paragem["ordem"] for paragem in resposta.json()]
    assert ordens == sorted(ordens)


def test_rf02_linha_inexistente_devolve_404():
    resposta = cliente.get("/linhas/NAO-EXISTE/paragens")
    assert resposta.status_code == 404


L1 = {"id": "L1", "nome": "Estação Central - Hospital"}
L2 = {"id": "L2", "nome": "Universidade - Praia"}


def test_rf03_paragem_devolve_nome_e_linhas_que_a_servem():
    resposta = cliente.get("/paragens/P02")
    assert resposta.status_code == 200
    assert resposta.json() == {"id": "P02", "nome": "Praça da República", "linhas": [L1, L2]}


def test_rf03_paragem_servida_por_uma_so_linha():
    resposta = cliente.get("/paragens/P01")
    assert resposta.status_code == 200
    assert resposta.json()["linhas"] == [L1]


def test_rf03_paragem_inexistente_devolve_404():
    resposta = cliente.get("/paragens/NAO-EXISTE")
    assert resposta.status_code == 404
    assert resposta.headers["content-type"] == "application/json"
    assert resposta.json() == {"detail": "Paragem não encontrada"}


def test_rf03_linha_inativa_nao_aparece(monkeypatch):
    monkeypatch.setattr(dados, "LINHAS", [{**L1, "ativa": True}, {**L2, "ativa": False}])
    assert cliente.get("/paragens/P02").json()["linhas"] == [L1]
    # A paragem continua a existir mesmo sem linhas ativas (A-15: desativar, nunca apagar)
    resposta = cliente.get("/paragens/P04")
    assert resposta.status_code == 200
    assert resposta.json() == {"id": "P04", "nome": "Universidade", "linhas": []}


def test_rf03_linhas_ordenadas_pelo_id_e_sem_repeticoes(monkeypatch):
    l0 = {"id": "L0", "nome": "Circular"}
    monkeypatch.setattr(dados, "LINHAS", [*dados.LINHAS, {**l0, "ativa": True}])
    monkeypatch.setitem(
        dados.PARAGENS_POR_LINHA,
        "L0",
        [
            {"id": "P02", "nome": "Praça da República", "ordem": 1},
            {"id": "P03", "nome": "Hospital", "ordem": 2},
            {"id": "P02", "nome": "Praça da República", "ordem": 3},
        ],
    )
    assert cliente.get("/paragens/P02").json()["linhas"] == [l0, L1, L2]


def test_rf03_erro_interno_nao_expoe_detalhes(monkeypatch):
    def falhar(_paragem_id):
        raise psycopg.OperationalError('relation "paragens" does not exist: SELECT id, nome')

    monkeypatch.setattr(repositorio, "obter_paragem", falhar)
    resposta = cliente.get("/paragens/P02")
    assert resposta.status_code == 500
    assert resposta.json() == {"detail": "Erro interno"}
    assert "SELECT" not in resposta.text and "paragens" not in resposta.text


# RF-04: datas dos dados de exemplo
QUARTA = "2026-12-02"
SEXTA = "2026-12-04"
SABADO = "2026-12-05"
DOMINGO = "2026-12-06"
# Feriados no calendário de exceções, ambos numa terça-feira
FERIADO_8_DEZ = "2026-12-08"  # Imaculada Conceição
FERIADO_1_DEZ = "2026-12-01"  # Restauração da Independência

UTIL = {"id": "util", "nome": "Dia útil"}
SAB = {"id": "sabado", "nome": "Sábado"}
DOM = {"id": "domingo_feriado", "nome": "Domingo ou feriado"}


def _horario(linha_id="L1", data=QUARTA):
    resposta = cliente.get(f"/linhas/{linha_id}/horario", params={"data": data})
    assert resposta.status_code == 200
    return resposta.json()


def _ids(horario):
    return [viagem["id"] for viagem in horario["viagens"]]


def test_rf04_dia_util_devolve_viagens_ordenadas_com_passagens():
    horario = _horario("L1", QUARTA)
    assert horario["linha_id"] == "L1"
    assert horario["data"] == QUARTA
    assert horario["tipo_dia"] == UTIL
    assert _ids(horario) == ["L1-U-0700", "L1-U-1230", "L1-U-2430"]
    assert horario["viagens"][0] == {
        "id": "L1-U-0700",
        "partida": "07:00",
        "estado": "normal",
        "passagens": [
            {"paragem_id": "P01", "nome": "Estação Central", "hora_prevista": "07:00"},
            {"paragem_id": "P02", "nome": "Praça da República", "hora_prevista": "07:10"},
            {"paragem_id": "P03", "nome": "Hospital", "hora_prevista": "07:25"},
        ],
    }


def test_rf04_passagens_pela_ordem_da_linha():
    horario = _horario("L2", QUARTA)
    for viagem in horario["viagens"]:
        assert [p["paragem_id"] for p in viagem["passagens"]] == ["P04", "P02", "P05"]
        assert viagem["partida"] == viagem["passagens"][0]["hora_prevista"]


def test_rf04_viagens_ordenadas_pela_partida_e_nao_pela_ordem_dos_dados(monkeypatch):
    monkeypatch.setattr(dados, "VIAGENS", list(reversed(dados.VIAGENS)))
    assert _ids(_horario("L2", QUARTA)) == ["L2-U-0730", "L2-U-1300", "L2-U-1830"]


def test_rf04_sabado_usa_horario_de_sabado():
    horario = _horario("L1", SABADO)
    assert horario["tipo_dia"] == SAB
    assert _ids(horario) == ["L1-S-0900", "L1-S-1800"]


def test_rf04_domingo_usa_horario_de_domingo_feriado():
    horario = _horario("L2", DOMINGO)
    assert horario["tipo_dia"] == DOM
    assert _ids(horario) == ["L2-D-1100"]


@pytest.mark.parametrize("feriado", [FERIADO_8_DEZ, FERIADO_1_DEZ])
def test_rf04_feriado_no_calendario_usa_horario_de_domingo(feriado):
    assert date.fromisoformat(feriado).weekday() < 5  # seria dia útil pelo dia da semana
    horario = _horario("L1", feriado)
    assert horario["tipo_dia"] == DOM
    assert _ids(horario) == ["L1-D-1000"]


def test_rf04_viagem_depois_da_meia_noite_aparece_no_dia_anterior_com_24_30():
    viagem = _horario("L1", SEXTA)["viagens"][-1]
    assert viagem["id"] == "L1-U-2430"
    assert viagem["partida"] == "24:30"
    assert [p["hora_prevista"] for p in viagem["passagens"]] == ["24:30", "24:40", "24:55"]
    # No sábado (o dia civil em que circula) não aparece: pertence ao dia de serviço de sexta
    assert "L1-U-2430" not in _ids(_horario("L1", SABADO))


def test_rf04_data_sem_viagens_devolve_lista_vazia(monkeypatch):
    sem_domingo = [v for v in dados.VIAGENS if v["tipo_dia_id"] != "domingo_feriado"]
    monkeypatch.setattr(dados, "VIAGENS", sem_domingo)
    horario = _horario("L1", DOMINGO)
    assert horario["tipo_dia"] == DOM
    assert horario["viagens"] == []


def test_rf04_so_aparecem_viagens_ativas(monkeypatch):
    viagens = [{**v, "ativa": v["id"] != "L1-U-1230"} for v in dados.VIAGENS]
    monkeypatch.setattr(dados, "VIAGENS", viagens)
    assert _ids(_horario("L1", QUARTA)) == ["L1-U-0700", "L1-U-2430"]


def test_rf04_sem_data_usa_hoje_em_lisboa(monkeypatch):
    monkeypatch.setattr(main, "_hoje", lambda: date(2026, 12, 5))
    resposta = cliente.get("/linhas/L1/horario")
    assert resposta.status_code == 200
    assert resposta.json()["data"] == SABADO
    assert resposta.json()["tipo_dia"] == SAB


def test_rf04_hoje_e_a_data_no_fuso_de_lisboa():
    antes = datetime.now(ZoneInfo("Europe/Lisbon")).date()
    hoje = main._hoje()
    depois = datetime.now(ZoneInfo("Europe/Lisbon")).date()
    assert hoje in (antes, depois)
    assert main.FUSO.key == "Europe/Lisbon"


@pytest.mark.parametrize(
    "data", ["2026-13-01", "2026-02-30", "01-12-2026", "20261201", "2026-12-1", "", "abc"]
)
def test_rf04_data_invalida_devolve_422_em_portugues(data):
    resposta = cliente.get("/linhas/L1/horario", params={"data": data})
    assert resposta.status_code == 422
    assert resposta.headers["content-type"] == "application/json"
    assert resposta.json() == {"detail": "Data inválida: usar o formato AAAA-MM-DD"}
    if data:
        assert data not in resposta.text


def test_rf04_linha_inexistente_devolve_404():
    resposta = cliente.get("/linhas/NAO-EXISTE/horario", params={"data": QUARTA})
    assert resposta.status_code == 404
    assert resposta.json() == {"detail": "Linha não encontrada"}


def test_rf04_linha_inativa_devolve_404(monkeypatch):
    monkeypatch.setattr(dados, "LINHAS", [{**L1, "ativa": True}, {**L2, "ativa": False}])
    resposta = cliente.get("/linhas/L2/horario", params={"data": QUARTA})
    assert resposta.status_code == 404
    assert resposta.json() == {"detail": "Linha não encontrada"}
    assert _horario("L1", QUARTA)["viagens"]


def test_rf04_erro_interno_nao_expoe_detalhes(monkeypatch):
    def falhar(_linha_id, _data):
        raise psycopg.OperationalError('relation "viagens" does not exist: SELECT v.id')

    monkeypatch.setattr(repositorio, "obter_horario", falhar)
    resposta = cliente.get("/linhas/L1/horario", params={"data": QUARTA})
    assert resposta.status_code == 500
    assert resposta.json() == {"detail": "Erro interno"}
    assert "SELECT" not in resposta.text and "viagens" not in resposta.text


def test_rf04_regista_log_da_consulta(caplog):
    with caplog.at_level(logging.INFO, logger="app.main"):
        _horario("L1", FERIADO_8_DEZ)
    registos = [r for r in caplog.records if r.getMessage() == "horário consultado"]
    assert len(registos) == 1
    assert registos[0].dados == {
        "linha_id": "L1",
        "data": FERIADO_8_DEZ,
        "tipo_dia": "domingo_feriado",
        "viagens": 1,
    }


@pytest.mark.parametrize(
    ("dia", "tipo"),
    [
        (date(2026, 11, 30), "util"),  # segunda
        (date(2026, 12, 1), "util"),  # terça (o calendário de exceções não conta aqui)
        (date(2026, 12, 2), "util"),
        (date(2026, 12, 3), "util"),
        (date(2026, 12, 4), "util"),  # sexta
        (date(2026, 12, 5), "sabado"),
        (date(2026, 12, 6), "domingo_feriado"),
    ],
)
def test_rf04_tipo_de_dia_pelo_dia_da_semana(dia, tipo):
    assert repositorio._tipo_dia_da_semana(dia) == tipo


# RF-05: P02 é servida pela L1 (+10 min desde a partida) e pela L2 (+12 min)
def _proximas(paragem_id="P02", **params):
    resposta = cliente.get(f"/paragens/{paragem_id}/proximas-passagens", params=params)
    assert resposta.status_code == 200
    return resposta.json()


def _resumo(passagens):
    return [(p["viagem_id"], p["hora_prevista"]) for p in passagens]


def test_rf05_proximas_passagens_de_todas_as_linhas_ordenadas_pela_hora():
    passagens = _proximas(a_partir_de=f"{QUARTA}T07:00")
    assert _resumo(passagens) == [
        ("L1-U-0700", "2026-12-02T07:10:00+00:00"),
        ("L2-U-0730", "2026-12-02T07:42:00+00:00"),
        ("L1-U-1230", "2026-12-02T12:40:00+00:00"),
        ("L2-U-1300", "2026-12-02T13:12:00+00:00"),
        ("L2-U-1830", "2026-12-02T18:42:00+00:00"),
    ]
    assert passagens[0] == {
        "viagem_id": "L1-U-0700",
        "linha_id": "L1",
        "hora_prevista": "2026-12-02T07:10:00+00:00",
        "data_servico": "2026-12-02",
        "estado": "prevista",
    }
    assert {p["linha_id"] for p in passagens} == {"L1", "L2"}


def test_rf05_ordem_pela_hora_e_nao_pela_ordem_dos_dados(monkeypatch):
    esperado = _resumo(_proximas(a_partir_de=f"{QUARTA}T07:00", limite="20"))
    monkeypatch.setattr(dados, "VIAGENS", list(reversed(dados.VIAGENS)))
    passagens = _proximas(a_partir_de=f"{QUARTA}T07:00", limite="20")
    assert _resumo(passagens) == esperado
    horas = [p["hora_prevista"] for p in passagens]
    assert horas == sorted(horas)


def test_rf05_passagem_a_hora_exata_conta_e_as_anteriores_nao():
    assert _resumo(_proximas(a_partir_de=f"{QUARTA}T07:10", limite="1")) == [
        ("L1-U-0700", "2026-12-02T07:10:00+00:00")
    ]
    assert _proximas(a_partir_de=f"{QUARTA}T07:11", limite="1")[0]["viagem_id"] == "L2-U-0730"


def test_rf05_limite_por_omissao_e_5():
    assert len(_proximas(a_partir_de=f"{QUARTA}T00:00")) == 5


def test_rf05_limite_corta_a_lista():
    assert _resumo(_proximas(a_partir_de=f"{QUARTA}T07:00", limite="2")) == [
        ("L1-U-0700", "2026-12-02T07:10:00+00:00"),
        ("L2-U-0730", "2026-12-02T07:42:00+00:00"),
    ]


def test_rf05_limite_maximo_20_devolve_todas_as_que_houver():
    # Num dia útil a P02 tem 6 passagens (3 da L1 e 3 da L2)
    assert len(_proximas(a_partir_de=f"{QUARTA}T00:00", limite="20")) == 6


def test_rf05_depois_da_meia_noite_aparece_a_viagem_das_24_40_do_dia_anterior():
    passagens = _proximas(a_partir_de=f"{SABADO}T00:10")
    assert passagens[0] == {
        "viagem_id": "L1-U-2430",
        "linha_id": "L1",
        "hora_prevista": "2026-12-05T00:40:00+00:00",
        "data_servico": "2026-12-04",
        "estado": "prevista",
    }
    # Seguem-se as de sábado
    assert [p["viagem_id"] for p in passagens[1:]] == [
        "L1-S-0900",
        "L2-S-0930",
        "L2-S-1730",
        "L1-S-1800",
    ]


def test_rf05_data_servico_e_a_do_dia_de_cada_viagem():
    # Às 00:10 de sábado: a das 24:40 é de sexta, as seguintes já são de sábado (A-17)
    passagens = _proximas(a_partir_de=f"{SABADO}T00:10", limite="3")
    assert [(p["viagem_id"], p["data_servico"]) for p in passagens] == [
        ("L1-U-2430", SEXTA),
        ("L1-S-0900", SABADO),
        ("L2-S-0930", SABADO),
    ]


def test_rf05_data_servico_consulta_a_viagem_no_rf06():
    # Com a data_servico, o detalhe da viagem existe; com a data da hora_prevista, não
    [passagem] = _proximas(a_partir_de=f"{SABADO}T00:10", limite="1")
    resposta = cliente.get(
        f"/viagens/{passagem['viagem_id']}", params={"data": passagem["data_servico"]}
    )
    assert resposta.status_code == 200
    assert resposta.json()["data"] == SEXTA
    resposta = cliente.get(
        f"/viagens/{passagem['viagem_id']}", params={"data": passagem["hora_prevista"][:10]}
    )
    assert resposta.status_code == 404


def test_rf05_viagem_do_dia_anterior_ja_passada_nao_aparece():
    passagens = _proximas(a_partir_de=f"{SABADO}T01:00")
    assert "L1-U-2430" not in [p["viagem_id"] for p in passagens]
    assert passagens[0]["viagem_id"] == "L1-S-0900"


def test_rf05_dia_anterior_usa_o_seu_tipo_de_dia():
    # A terça 1/12 é feriado: não houve a viagem das 24:30 dos dias úteis
    passagens = _proximas(a_partir_de=f"{QUARTA}T00:10")
    assert "L1-U-2430" not in [p["viagem_id"] for p in passagens]
    assert passagens[0]["viagem_id"] == "L1-U-0700"


def test_rf05_antes_da_meia_noite_inclui_a_viagem_das_24_40_do_proprio_dia():
    assert _resumo(_proximas(a_partir_de=f"{SEXTA}T23:00")) == [
        ("L1-U-2430", "2026-12-05T00:40:00+00:00")
    ]


def test_rf05_paragem_sem_mais_passagens_no_dia_devolve_lista_vazia():
    # P04 só é servida pela L2, que num dia útil sai da Universidade pela última vez às 18:30
    assert _proximas("P04", a_partir_de=f"{QUARTA}T19:00") == []


def test_rf05_linha_e_viagem_inativas_nao_aparecem(monkeypatch):
    monkeypatch.setattr(dados, "LINHAS", [{**L1, "ativa": True}, {**L2, "ativa": False}])
    viagens = [{**v, "ativa": v["id"] != "L1-U-1230"} for v in dados.VIAGENS]
    monkeypatch.setattr(dados, "VIAGENS", viagens)
    passagens = _proximas(a_partir_de=f"{QUARTA}T00:00")
    assert [p["viagem_id"] for p in passagens] == ["L1-U-0700", "L1-U-2430"]


def test_rf05_paragem_inexistente_devolve_404():
    resposta = cliente.get(
        "/paragens/NAO-EXISTE/proximas-passagens", params={"a_partir_de": f"{QUARTA}T07:00"}
    )
    assert resposta.status_code == 404
    assert resposta.headers["content-type"] == "application/json"
    assert resposta.json() == {"detail": "Paragem não encontrada"}


@pytest.mark.parametrize("limite", ["0", "21", "-1", "abc", "2.5", "", "100", "٥"])
def test_rf05_limite_invalido_devolve_422_em_portugues(limite):
    resposta = cliente.get(
        "/paragens/P02/proximas-passagens",
        params={"limite": limite, "a_partir_de": f"{QUARTA}T07:00"},
    )
    assert resposta.status_code == 422
    assert resposta.headers["content-type"] == "application/json"
    assert resposta.json() == {"detail": "Limite inválido: usar um número inteiro de 1 a 20"}
    if limite:
        assert f'"{limite}"' not in resposta.text


@pytest.mark.parametrize(
    "a_partir_de",
    ["2026-12-02", "2026-13-01T07:00", "2026-12-02T25:00", "07:00", "2026-12-02 07:00", "", "abc"],
)
def test_rf05_a_partir_de_invalido_devolve_422_em_portugues(a_partir_de):
    resposta = cliente.get("/paragens/P02/proximas-passagens", params={"a_partir_de": a_partir_de})
    assert resposta.status_code == 422
    assert resposta.headers["content-type"] == "application/json"
    assert resposta.json() == {"detail": "Data e hora inválidas: usar o formato AAAA-MM-DDTHH:MM"}
    if a_partir_de:
        assert a_partir_de not in resposta.text


def test_rf05_a_partir_de_com_fuso_e_convertido_para_lisboa():
    # 1 de julho: Lisboa está em UTC+1, por isso 06:00Z são 07:00 em Lisboa
    passagens = _proximas(a_partir_de="2027-07-01T06:00:00Z", limite="1")
    assert _resumo(passagens) == [("L1-U-0700", "2027-07-01T07:10:00+01:00")]


def test_rf05_sem_a_partir_de_usa_agora_em_lisboa(monkeypatch):
    agora = datetime(2026, 12, 5, 0, 10, tzinfo=ZoneInfo("Europe/Lisbon"))
    monkeypatch.setattr(main, "_agora", lambda: agora)
    passagens = _proximas()
    assert passagens[0]["viagem_id"] == "L1-U-2430"


def test_rf05_agora_e_a_hora_no_fuso_de_lisboa():
    antes = datetime.now(UTC)
    agora = main._agora()
    depois = datetime.now(UTC)
    assert agora.tzinfo == ZoneInfo("Europe/Lisbon")
    assert antes <= agora <= depois


def test_rf05_regista_log_da_consulta(caplog):
    with caplog.at_level(logging.INFO, logger="app.main"):
        _proximas(a_partir_de=f"{QUARTA}T07:00", limite="3")
    registos = [r for r in caplog.records if r.getMessage() == "próximas passagens consultadas"]
    assert len(registos) == 1
    assert registos[0].dados == {
        "paragem_id": "P02",
        "a_partir_de": "2026-12-02T07:00:00+00:00",
        "limite": 3,
        "passagens": 3,
    }


def test_rf05_erro_interno_nao_expoe_detalhes(monkeypatch):
    def falhar(_paragem_id, _instante, _limite):
        raise psycopg.OperationalError('relation "viagem_horas" does not exist: SELECT v.id')

    monkeypatch.setattr(repositorio, "obter_proximas_passagens", falhar)
    resposta = cliente.get(
        "/paragens/P02/proximas-passagens", params={"a_partir_de": f"{QUARTA}T07:00"}
    )
    assert resposta.status_code == 500
    assert resposta.json() == {"detail": "Erro interno"}
    assert "SELECT" not in resposta.text and "viagem_horas" not in resposta.text


def test_rf05_minutos_acima_de_24h_passam_para_o_dia_civil_seguinte():
    instante = repositorio._instante(date(2026, 12, 4), 1480)
    assert instante.isoformat() == "2026-12-05T00:40:00+00:00"


def test_rf05_instante_usa_o_desvio_da_hora_de_verao():
    # 29/03/2026: muda para a hora de verão à 01:00; às 10:00 já é +01:00
    assert repositorio._instante(date(2026, 3, 29), 600).isoformat() == "2026-03-29T10:00:00+01:00"
    assert repositorio._instante(date(2026, 3, 28), 600).isoformat() == "2026-03-28T10:00:00+00:00"


# RF-06: L1-U-1230 não tem perturbações nos dados de exemplo (o resultado não muda com a #13)
NAO_ENCONTRADA = {"detail": "Viagem não encontrada"}
NAO_CIRCULA_UTIL = {"detail": "A viagem não se realiza nesta data: circula em dia útil"}


def _viagem(viagem_id="L1-U-1230", **params):
    return cliente.get(f"/viagens/{viagem_id}", params=params)


def test_rf06_viagem_devolve_linha_partida_passagens_e_estado():
    resposta = _viagem("L1-U-1230", data=QUARTA)
    assert resposta.status_code == 200
    assert resposta.json() == {
        "id": "L1-U-1230",
        "linha_id": "L1",
        "data": QUARTA,
        "partida": "12:30",
        "estado": "normal",
        "passagens": [
            {"paragem_id": "P01", "nome": "Estação Central", "hora_prevista": "12:30"},
            {"paragem_id": "P02", "nome": "Praça da República", "hora_prevista": "12:40"},
            {"paragem_id": "P03", "nome": "Hospital", "hora_prevista": "12:55"},
        ],
    }


def test_rf06_passagens_pela_ordem_da_linha_e_nao_pela_ordem_dos_dados(monkeypatch):
    viagens = [{**v, "horas": list(reversed(v["horas"]))} for v in dados.VIAGENS]
    monkeypatch.setattr(dados, "VIAGENS", viagens)
    passagens = _viagem("L2-U-1830", data=QUARTA).json()["passagens"]
    assert [(p["paragem_id"], p["hora_prevista"]) for p in passagens] == [
        ("P04", "18:30"),
        ("P02", "18:42"),
        ("P05", "18:50"),
    ]


def test_rf06_viagem_depois_da_meia_noite_pertence_ao_dia_de_servico_anterior():
    resposta = _viagem("L1-U-2430", data=SEXTA)
    assert resposta.status_code == 200
    viagem = resposta.json()
    assert viagem["data"] == SEXTA
    assert viagem["partida"] == "24:30"
    assert [p["hora_prevista"] for p in viagem["passagens"]] == ["24:30", "24:40", "24:55"]
    # No sábado (o dia civil em que circula) não se realiza: é do dia de serviço de sexta
    resposta = _viagem("L1-U-2430", data=SABADO)
    assert resposta.status_code == 404
    assert resposta.json() == NAO_CIRCULA_UTIL


def test_rf06_feriado_no_calendario_usa_o_tipo_domingo_feriado():
    assert date.fromisoformat(FERIADO_8_DEZ).weekday() < 5  # seria dia útil pelo dia da semana
    resposta = _viagem("L1-U-0700", data=FERIADO_8_DEZ)
    assert resposta.status_code == 404
    assert resposta.json() == NAO_CIRCULA_UTIL
    resposta = _viagem("L1-D-1000", data=FERIADO_8_DEZ)
    assert resposta.status_code == 200
    assert resposta.json()["partida"] == "10:00"


@pytest.mark.parametrize(
    ("viagem_id", "data", "tipo"),
    [
        ("L1-S-0900", QUARTA, "sábado"),
        ("L2-D-1100", SABADO, "domingo ou feriado"),
        ("L2-U-0730", DOMINGO, "dia útil"),
    ],
)
def test_rf06_data_em_que_nao_circula_devolve_404_com_mensagem_clara(viagem_id, data, tipo):
    resposta = _viagem(viagem_id, data=data)
    assert resposta.status_code == 404
    assert resposta.headers["content-type"] == "application/json"
    assert resposta.json() == {"detail": f"A viagem não se realiza nesta data: circula em {tipo}"}


def test_rf06_sem_data_usa_hoje_em_lisboa(monkeypatch):
    monkeypatch.setattr(main, "_hoje", lambda: date(2026, 12, 5))
    resposta = _viagem("L1-S-1800")
    assert resposta.status_code == 200
    assert resposta.json()["data"] == SABADO
    # No mesmo dia, uma viagem de dia útil não se realiza
    assert _viagem("L1-U-1230").status_code == 404


def test_rf06_estado_normal_sem_perturbacoes():
    assert _viagem("L1-U-1230", data=QUARTA).json()["estado"] == "normal"
    assert _viagem("L1-S-0900", data=SABADO).json()["estado"] == "normal"


def test_rf06_estado_e_passagens_vem_do_ponto_unico_de_perturbacoes(monkeypatch):
    chamadas = []

    def atrasar(viagem_id, dia_servico, passagens):
        chamadas.append((viagem_id, dia_servico))
        return "atrasada", [{**p, "minutos": p["minutos"] + 10} for p in passagens]

    monkeypatch.setattr(repositorio, "_estado_viagem", atrasar)
    viagem = _viagem("L1-U-1230", data=QUARTA).json()
    assert chamadas == [("L1-U-1230", date(2026, 12, 2))]
    assert viagem["estado"] == "atrasada"
    assert [p["hora_prevista"] for p in viagem["passagens"]] == ["12:40", "12:50", "13:05"]
    assert viagem["partida"] == "12:30"  # a partida é a planeada


def test_rf06_viagem_inexistente_devolve_404():
    resposta = _viagem("NAO-EXISTE", data=QUARTA)
    assert resposta.status_code == 404
    assert resposta.headers["content-type"] == "application/json"
    assert resposta.json() == NAO_ENCONTRADA


def test_rf06_viagem_inativa_devolve_404(monkeypatch):
    viagens = [{**v, "ativa": v["id"] != "L1-U-1230"} for v in dados.VIAGENS]
    monkeypatch.setattr(dados, "VIAGENS", viagens)
    resposta = _viagem("L1-U-1230", data=QUARTA)
    assert resposta.status_code == 404
    assert resposta.json() == NAO_ENCONTRADA
    # Inativa dá 404 de não encontrada mesmo numa data em que não circularia
    assert _viagem("L1-U-1230", data=SABADO).json() == NAO_ENCONTRADA
    assert _viagem("L1-U-0700", data=QUARTA).status_code == 200


def test_rf06_viagem_de_linha_inativa_devolve_404(monkeypatch):
    monkeypatch.setattr(dados, "LINHAS", [{**L1, "ativa": True}, {**L2, "ativa": False}])
    resposta = _viagem("L2-U-1830", data=QUARTA)
    assert resposta.status_code == 404
    assert resposta.json() == NAO_ENCONTRADA
    assert _viagem("L1-U-1230", data=QUARTA).status_code == 200


@pytest.mark.parametrize(
    "data", ["2026-13-01", "2026-02-30", "01-12-2026", "20261201", "2026-12-1", "", "abc"]
)
@pytest.mark.parametrize("viagem_id", ["L1-U-1230", "NAO-EXISTE"])
def test_rf06_data_invalida_devolve_422_em_portugues(viagem_id, data):
    resposta = _viagem(viagem_id, data=data)
    assert resposta.status_code == 422
    assert resposta.headers["content-type"] == "application/json"
    assert resposta.json() == {"detail": "Data inválida: usar o formato AAAA-MM-DD"}
    if data:
        assert data not in resposta.text


def test_rf06_erro_interno_nao_expoe_detalhes(monkeypatch):
    def falhar(_viagem_id, _data):
        raise psycopg.OperationalError('relation "viagem_horas" does not exist: SELECT p.id')

    monkeypatch.setattr(repositorio, "obter_viagem", falhar)
    resposta = _viagem("L1-U-1230", data=QUARTA)
    assert resposta.status_code == 500
    assert resposta.json() == {"detail": "Erro interno"}
    assert "SELECT" not in resposta.text and "viagem_horas" not in resposta.text


def test_rf06_regista_log_da_consulta(caplog):
    with caplog.at_level(logging.INFO, logger="app.main"):
        _viagem("L1-U-2430", data=SEXTA)
    registos = [r for r in caplog.records if r.getMessage() == "viagem consultada"]
    assert len(registos) == 1
    assert registos[0].dados == {
        "viagem_id": "L1-U-2430",
        "data": SEXTA,
        "estado": "normal",
        "passagens": 3,
    }
