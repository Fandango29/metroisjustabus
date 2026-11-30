"""RF-12: o visitante consulta as perturbações ativas e planeadas (A-22, A-17).

Em memória (sem DATABASE_URL): cada teste define as suas perturbações em dados.PERTURBACOES e o
agora é fixo (main._agora). A consulta no PostgreSQL é testada com uma ligação falsa e no e2e.
"""

import logging
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app import dados, main, repositorio
from app.main import app

cliente = TestClient(app)

LISBOA = ZoneInfo("Europe/Lisbon")
# Quarta 2/12/2026 ao meio-dia (inverno: Lisboa = UTC)
AGORA = datetime(2026, 12, 2, 12, 0, tzinfo=LISBOA)
UM_MINUTO = timedelta(minutes=1)
CAMPOS_PUBLICOS = {
    "id",
    "tipo",
    "ambito",
    "elemento_id",
    "descricao",
    "estado",
    "inicio",
    "fim_previsto",
    "atraso_minutos",
    "paragens_nao_servidas",
}


def _perturbacao(id, ambito="viagem", elemento_id="L1-U-1230", tipo="outro", **campos):
    """Perturbação com os campos de dados.PERTURBACOES; ativa desde 1/11, sem fim."""
    return {
        "id": id,
        "tipo": tipo,
        "ambito": ambito,
        "elemento_id": None if ambito == "periodo" else elemento_id,
        "descricao": "Perturbação de teste",
        "inicio": datetime(2026, 11, 1, tzinfo=LISBOA),
        "fim_previsto": None,
        "encerrada_em": None,
        "atraso_min": 10 if tipo == "atraso" else None,
        "paragens_nao_servidas": ["P02"] if tipo == "desvio" else [],
        "criada_em": datetime(2026, 10, 30, tzinfo=UTC),
        "alterada_em": datetime(2026, 10, 31, tzinfo=UTC),
        **campos,
    }


@pytest.fixture(autouse=True)
def agora(monkeypatch):
    """Agora fixo; o teste pode mudá-lo com agora.valor = ..."""

    class Relogio:
        valor = AGORA

    monkeypatch.setattr(main, "_agora", lambda: Relogio.valor)
    return Relogio


@pytest.fixture(autouse=True)
def perturbacoes(monkeypatch):
    """Põe as perturbações dadas em dados.PERTURBACOES (por omissão nenhuma)."""

    def definir(*lista):
        monkeypatch.setattr(dados, "PERTURBACOES", list(lista))

    definir()
    return definir


def _consultar(**params):
    resposta = cliente.get("/perturbacoes", params=params)
    assert resposta.status_code == 200, resposta.text
    return resposta.json()


def _ids(**params):
    return [p["id"] for p in _consultar(**params)]


# Sem filtro: ativas, planeadas e o que fica de fora


def test_rf12_sem_filtro_devolve_ativas_e_planeadas_com_o_estado(perturbacoes):
    perturbacoes(
        _perturbacao(1),
        _perturbacao(2, inicio=AGORA + timedelta(days=3), fim_previsto=AGORA + timedelta(days=4)),
    )
    estados = {p["id"]: p["estado"] for p in _consultar()}
    assert estados == {1: "ativa", 2: "planeada"}


def test_rf12_sem_resultados_devolve_lista_vazia():
    resposta = cliente.get("/perturbacoes")
    assert resposta.status_code == 200
    assert resposta.json() == []


def test_rf12_ordena_pelo_inicio_e_depois_pelo_id(perturbacoes):
    cedo = datetime(2026, 10, 1, tzinfo=LISBOA)
    perturbacoes(
        _perturbacao(5, inicio=AGORA + timedelta(days=1)),
        _perturbacao(4),
        _perturbacao(3, inicio=cedo),
        _perturbacao(2),
        _perturbacao(1, inicio=AGORA + timedelta(days=1)),
    )
    assert _ids() == [3, 2, 4, 1, 5]


def test_rf12_encerrada_nao_aparece(perturbacoes):
    perturbacoes(
        _perturbacao(1, encerrada_em=AGORA - timedelta(hours=1)),
        _perturbacao(2, inicio=AGORA + timedelta(days=1), encerrada_em=AGORA - UM_MINUTO),
        _perturbacao(3),
    )
    assert _ids() == [3]


def test_rf12_encerrada_nao_aparece_mesmo_com_encerramento_depois_do_agora(perturbacoes):
    # Relógios diferentes (app e base de dados): encerrada é encerrada
    perturbacoes(_perturbacao(1, encerrada_em=AGORA + timedelta(hours=1)))
    assert _ids() == []


def test_rf12_fim_previsto_ja_passado_nao_aparece(perturbacoes):
    perturbacoes(_perturbacao(1, fim_previsto=AGORA - timedelta(days=1)), _perturbacao(2))
    assert _ids() == [2]


# Limites do período


def test_rf12_inicio_igual_a_agora_ja_e_ativa(perturbacoes):
    perturbacoes(_perturbacao(1, inicio=AGORA))
    assert _consultar()[0]["estado"] == "ativa"


def test_rf12_inicio_um_minuto_depois_de_agora_e_planeada(perturbacoes):
    perturbacoes(_perturbacao(1, inicio=AGORA + UM_MINUTO))
    assert _consultar()[0]["estado"] == "planeada"


def test_rf12_fim_previsto_igual_a_agora_ja_nao_aparece(perturbacoes):
    perturbacoes(_perturbacao(1, fim_previsto=AGORA))
    assert _ids() == []


def test_rf12_fim_previsto_um_minuto_depois_de_agora_ainda_aparece(perturbacoes):
    perturbacoes(_perturbacao(1, fim_previsto=AGORA + UM_MINUTO))
    assert _consultar()[0]["estado"] == "ativa"


def test_rf12_compara_instantes_no_fuso_de_lisboa_na_hora_de_verao(perturbacoes, agora):
    agora.valor = datetime(2026, 7, 1, 12, 0, tzinfo=LISBOA)  # 11:00 UTC
    perturbacoes(
        _perturbacao(1, inicio=datetime(2026, 7, 1, 11, 0, tzinfo=UTC)),
        _perturbacao(2, inicio=datetime(2026, 7, 1, 11, 1, tzinfo=UTC)),
    )
    [ativa, planeada] = _consultar()
    assert (ativa["estado"], planeada["estado"]) == ("ativa", "planeada")
    assert ativa["inicio"] == "2026-07-01T12:00:00+01:00"


# Filtros


def _rede():
    """Uma perturbação de cada âmbito em cada elemento relevante da rede de exemplo."""
    return [
        _perturbacao(1, "linha", "L1"),
        _perturbacao(2, "linha", "L2"),
        _perturbacao(3, "paragem", "P01"),
        _perturbacao(4, "paragem", "P02"),
        _perturbacao(5, "paragem", "P03"),
        _perturbacao(6, "paragem", "P04"),
        _perturbacao(7, "paragem", "P05"),
        _perturbacao(8, "viagem", "L1-U-1230"),
        _perturbacao(9, "viagem", "L2-U-1300"),
        _perturbacao(10, "periodo"),
    ]


def test_rf12_filtro_linha_inclui_paragens_viagens_e_periodo(perturbacoes):
    perturbacoes(*_rede())
    assert _ids(linha="L1") == [1, 3, 4, 5, 8, 10]
    assert _ids(linha="L2") == [2, 4, 6, 7, 9, 10]


def test_rf12_filtro_paragem_inclui_linhas_viagens_e_periodo(perturbacoes):
    perturbacoes(*_rede())
    # P02 é servida pelas duas linhas: todas as suas viagens passam lá
    assert _ids(paragem="P02") == [1, 2, 4, 8, 9, 10]
    assert _ids(paragem="P03") == [1, 5, 8, 10]
    assert _ids(paragem="P05") == [2, 7, 9, 10]


def test_rf12_os_dois_filtros_juntos_tem_de_se_cumprir_ambos(perturbacoes):
    perturbacoes(*_rede())
    assert _ids(linha="L1", paragem="P03") == [1, 5, 8, 10]
    assert _ids(linha="L2", paragem="P03") == [10]


def test_rf12_filtro_mantem_a_regra_de_vigencia(perturbacoes):
    perturbacoes(
        _perturbacao(1, "linha", "L1", encerrada_em=AGORA - UM_MINUTO),
        _perturbacao(2, "linha", "L1", inicio=AGORA + UM_MINUTO),
    )
    assert [(p["id"], p["estado"]) for p in _consultar(linha="L1")] == [(2, "planeada")]


def test_rf12_id_inexistente_devolve_lista_vazia_e_nao_404(perturbacoes):
    perturbacoes(_perturbacao(1, "linha", "L1"))
    for params in ({"linha": "L9"}, {"paragem": "P99"}):
        resposta = cliente.get("/perturbacoes", params=params)
        assert resposta.status_code == 200
        assert resposta.json() == []


def test_rf12_id_inexistente_da_lista_vazia_mesmo_com_greve_de_rede(perturbacoes):
    perturbacoes(*_rede())
    assert _ids(linha="L9") == []
    assert _ids(paragem="P99") == []


def test_rf12_id_existente_continua_a_incluir_o_periodo(perturbacoes):
    perturbacoes(_perturbacao(10, "periodo"))
    assert _ids(linha="L1") == [10]
    assert _ids(paragem="P02") == [10]


def test_rf12_dois_filtros_com_um_inexistente_dao_lista_vazia(perturbacoes):
    perturbacoes(*_rede())
    assert _ids(linha="L9", paragem="P02") == []
    assert _ids(linha="L1", paragem="P99") == []


@pytest.mark.parametrize("nome", ["linha", "paragem"])
@pytest.mark.parametrize("valor", ["", "L 1", "L" * 21, "<script>", "L1';--", "Ç1"])
def test_rf12_filtro_invalido_da_422_sem_repetir_o_valor(nome, valor):
    resposta = cliente.get("/perturbacoes", params={nome: valor})
    assert resposta.status_code == 422
    mensagem = resposta.json()["detail"]
    assert mensagem == main._MENSAGEM_FILTRO[nome]
    if valor:
        assert valor not in resposta.text


# Pública (A-22) e sem dados internos


def test_rf12_sem_token_responde_200(perturbacoes):
    perturbacoes(_perturbacao(1))
    assert cliente.get("/perturbacoes").status_code == 200


def test_rf12_nao_depende_do_keycloak(perturbacoes, monkeypatch):
    perturbacoes(_perturbacao(1))
    monkeypatch.delenv("KEYCLOAK_ISSUER", raising=False)
    monkeypatch.delenv("KEYCLOAK_JWKS_URL", raising=False)
    resposta = cliente.get("/perturbacoes", headers={"Authorization": "Bearer lixo"})
    assert resposta.status_code == 200
    assert [p["id"] for p in resposta.json()] == [1]


def test_rf12_representacao_publica_sem_campos_internos(perturbacoes):
    perturbacoes(
        _perturbacao(
            1,
            tipo="desvio",
            ambito="linha",
            elemento_id="L1",
            fim_previsto=AGORA + timedelta(days=1),
            paragens_nao_servidas=["P03", "P02"],
        ),
        _perturbacao(2, tipo="atraso"),
    )
    [desvio, atraso] = _consultar()
    assert desvio == {
        "id": 1,
        "tipo": "desvio",
        "ambito": "linha",
        "elemento_id": "L1",
        "descricao": "Perturbação de teste",
        "estado": "ativa",
        "inicio": "2026-11-01T00:00:00+00:00",
        "fim_previsto": "2026-12-03T12:00:00+00:00",
        "atraso_minutos": None,
        "paragens_nao_servidas": ["P02", "P03"],
    }
    assert set(atraso) == CAMPOS_PUBLICOS
    assert atraso["atraso_minutos"] == 10


# Escritas do staff (RF-10, RF-11) aparecem e desaparecem logo


def _registar(staff, **campos):
    corpo = {
        "tipo": "outro",
        "ambito": "linha",
        "elemento_id": "L1",
        "descricao": "Obras na Avenida",
        "inicio": "2026-11-01T00:00",
        **campos,
    }
    resposta = cliente.post("/perturbacoes", json=corpo, headers=staff)
    assert resposta.status_code == 201, resposta.text
    return resposta.json()["id"]


def test_rf12_perturbacao_registada_aparece_logo(staff):
    ativa = _registar(staff)
    planeada = _registar(staff, inicio="2026-12-10T08:00", fim_previsto="2026-12-10T18:00")
    estados = [(p["id"], p["estado"]) for p in _consultar(linha="L1")]
    assert estados == [(ativa, "ativa"), (planeada, "planeada")]


def test_rf12_perturbacao_alterada_reflete_logo(staff):
    numero = _registar(staff)
    resposta = cliente.patch(
        f"/perturbacoes/{numero}", json={"inicio": "2026-12-05T08:00"}, headers=staff
    )
    assert resposta.status_code == 200
    assert _consultar()[0]["estado"] == "planeada"


def test_rf12_perturbacao_encerrada_desaparece_logo(staff):
    numero = _registar(staff)
    assert _ids() == [numero]
    assert cliente.post(f"/perturbacoes/{numero}/encerrar", headers=staff).status_code == 200
    assert _ids() == []


# Logs (RNF-12)


def test_rf12_regista_log_so_com_filtros_e_contagem(perturbacoes, caplog):
    perturbacoes(_perturbacao(1, "linha", "L1"))
    with caplog.at_level(logging.INFO, logger="app.main"):
        _consultar(linha="L1")
    [registo] = [r for r in caplog.records if r.getMessage() == "perturbações consultadas"]
    assert registo.dados == {"linha_id": "L1", "paragem_id": None, "perturbacoes": 1}


# Regra de vigência única (RF-08 e RF-12)


def test_rf12_situacao_usa_a_regra_de_vigencia_do_rf08(perturbacoes, monkeypatch):
    chamadas = []
    original = repositorio._termina_depois

    def registar(perturbacao, instante):
        chamadas.append(perturbacao["id"])
        return original(perturbacao, instante)

    monkeypatch.setattr(repositorio, "_termina_depois", registar)
    perturbacoes(_perturbacao(1, tipo="atraso"))
    _consultar()
    assert chamadas == [1]
    repositorio._pode_estar_ativa(dados.PERTURBACOES[0], AGORA, AGORA)
    assert chamadas == [1, 1]


def test_rf12_situacao_ativa_planeada_e_none():
    assert repositorio.situacao(_perturbacao(1), AGORA) == "ativa"
    assert repositorio.situacao(_perturbacao(1, inicio=AGORA + UM_MINUTO), AGORA) == "planeada"
    assert repositorio.situacao(_perturbacao(1, fim_previsto=AGORA), AGORA) is None
    assert repositorio.situacao(_perturbacao(1, encerrada_em=AGORA), AGORA) is None


# Base de dados (ligação falsa)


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


@pytest.fixture
def base(monkeypatch):
    ligacao = _LigacaoFalsa([])
    monkeypatch.setattr(repositorio, "_url_base_dados", lambda: "postgresql://falso")
    monkeypatch.setattr(repositorio.psycopg, "connect", lambda *_a, **_k: ligacao)
    return ligacao


@pytest.mark.parametrize(
    ("linha", "paragem", "esperados"),
    [
        (None, None, (AGORA,)),
        ("L1", None, (AGORA, "L1", "L1", "L1", "L1")),
        (None, "P02", (AGORA, "P02", "P02", "P02", "P02")),
        ("L1", "P02", (AGORA, "L1", "L1", "L1", "L1", "P02", "P02", "P02", "P02")),
    ],
)
def test_rf12_consulta_na_base_e_uma_so_com_parametros(base, linha, paragem, esperados):
    repositorio.obter_perturbacoes_publicas(AGORA, linha, paragem)
    [(sql, parametros)] = base.consultas
    assert parametros == esperados
    assert sql.count("%s") == len(esperados)
    assert "L1" not in sql and "P02" not in sql and "2026" not in sql
    assert "encerrada_em IS NULL" in sql


@pytest.mark.parametrize(
    ("linha", "paragem", "existencias"),
    [
        (None, None, []),
        ("L1", None, ["FROM linhas l WHERE l.id = %s"]),
        (None, "P02", ["FROM paragens pa WHERE pa.id = %s"]),
        ("L1", "P02", ["FROM linhas l WHERE l.id = %s", "FROM paragens pa WHERE pa.id = %s"]),
    ],
)
def test_rf12_consulta_na_base_confirma_que_o_filtro_existe_na_mesma_consulta(
    base, linha, paragem, existencias
):
    repositorio.obter_perturbacoes_publicas(AGORA, linha, paragem)
    [(sql, _)] = base.consultas
    assert sql.count("EXISTS (SELECT 1") == len(existencias)
    for existencia in existencias:
        assert existencia in sql


def test_rf12_consulta_na_base_usa_o_mesmo_fragmento_de_vigencia_do_rf08():
    assert repositorio._SQL_TERMINA_DEPOIS in repositorio._SQL_PERTURBACOES_PUBLICAS
    assert repositorio._SQL_TERMINA_DEPOIS in repositorio._SQL_PERTURBACOES


def test_rf12_consulta_na_base_aplica_a_situacao_e_ordena(base):
    base.linhas = [
        _perturbacao(3, inicio=AGORA + UM_MINUTO),
        _perturbacao(2, encerrada_em=AGORA + UM_MINUTO),
        _perturbacao(1),
    ]
    encontradas = repositorio.obter_perturbacoes_publicas(AGORA)
    assert [(p["id"], estado) for p, estado in encontradas] == [(1, "ativa"), (3, "planeada")]
