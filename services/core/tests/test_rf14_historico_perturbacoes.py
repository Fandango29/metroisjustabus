"""RF-14: o staff consulta o histórico das perturbações passadas
(GET /gestao/perturbacoes/historico).

Em memória (sem DATABASE_URL): cada teste define as suas perturbações em dados.PERTURBACOES e o
agora é fixo (main._agora). A consulta no PostgreSQL é testada com uma ligação falsa aqui e com
a base real em tests/integracao.
"""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app import dados, main, repositorio
from app.main import app

cliente = TestClient(app)

LISBOA = ZoneInfo("Europe/Lisbon")
AGORA = datetime(2026, 12, 2, 12, 0, tzinfo=LISBOA)
ROTA = "/gestao/perturbacoes/historico"


def _perturbacao(id, ambito="linha", elemento_id="L1", **campos):
    return {
        "id": id,
        "tipo": "outro",
        "ambito": ambito,
        "elemento_id": None if ambito == "periodo" else elemento_id,
        "descricao": "Perturbação de teste",
        "inicio": datetime(2026, 11, 1, tzinfo=LISBOA),
        "fim_previsto": None,
        "encerrada_em": None,
        "atraso_min": None,
        "paragens_nao_servidas": [],
        "criada_em": datetime(2026, 10, 30, tzinfo=UTC),
        "alterada_em": datetime(2026, 10, 31, tzinfo=UTC),
        **campos,
    }


def _encerrada(id, dias_antes, **campos):
    return _perturbacao(id, encerrada_em=AGORA - timedelta(days=dias_antes), **campos)


@pytest.fixture(autouse=True)
def agora(monkeypatch):
    monkeypatch.setattr(main, "_agora", lambda: AGORA)


@pytest.fixture
def perturbacoes(monkeypatch):
    def definir(*lista):
        monkeypatch.setattr(dados, "PERTURBACOES", list(lista))

    return definir


def _consultar(staff, **params):
    resposta = cliente.get(ROTA, params=params, headers=staff)
    assert resposta.status_code == 200, resposta.text
    return resposta.json()


def _ids(corpo):
    return [p["id"] for p in corpo["itens"]]


def test_rf14_sem_token_401_e_sem_papel_staff_403(emissor):
    assert cliente.get(ROTA).status_code == 401
    passageiro = emissor.cabecalhos(papeis=("passageiro",))
    assert cliente.get(ROTA, headers=passageiro).status_code == 403


def test_rf14_so_as_passadas_e_nunca_as_ativas_nem_as_planeadas(staff, perturbacoes):
    perturbacoes(
        _perturbacao(1),  # ativa, sem fim
        _perturbacao(2, inicio=AGORA + timedelta(days=1)),  # planeada
        _encerrada(3, 1),
        _perturbacao(4, fim_previsto=AGORA),  # o fim previsto é exclusivo: já passou
        _perturbacao(5, fim_previsto=AGORA + timedelta(minutes=1)),  # ainda ativa
    )
    assert sorted(_ids(_consultar(staff))) == [3, 4]


def test_rf14_encerrada_antes_de_comecar_tambem_e_passada(staff, perturbacoes):
    perturbacoes(_encerrada(1, 1, inicio=AGORA + timedelta(days=5)))
    assert _ids(_consultar(staff)) == [1]


def test_rf14_das_mais_recentes_para_as_mais_antigas_pelo_fim_efetivo(staff, perturbacoes):
    perturbacoes(
        _encerrada(1, 10),
        _encerrada(2, 1),
        _perturbacao(3, fim_previsto=AGORA - timedelta(days=5)),
        # Fim previsto antes do encerramento: conta o menor
        _encerrada(4, 0, fim_previsto=AGORA - timedelta(days=20)),
        _encerrada(5, 1),  # empate com a 2: ID maior primeiro
    )
    assert _ids(_consultar(staff)) == [5, 2, 3, 1, 4]


def test_rf14_cada_item_tem_o_encerramento_e_nao_tem_estado(staff, perturbacoes):
    perturbacoes(_encerrada(1, 1))
    [item] = _consultar(staff)["itens"]
    assert "estado" not in item
    assert item["encerrada_em"] == (AGORA - timedelta(days=1)).isoformat()
    assert {"criada_em", "alterada_em"}.isdisjoint(item)


def test_rf14_paginacao_com_tem_seguinte(staff, perturbacoes):
    perturbacoes(*(_encerrada(i, i) for i in range(1, 6)))
    primeira = _consultar(staff, limite="2")
    assert (_ids(primeira), primeira["tem_seguinte"]) == ([1, 2], True)
    assert (primeira["pagina"], primeira["limite"]) == (1, 2)
    segunda = _consultar(staff, limite="2", pagina="2")
    assert (_ids(segunda), segunda["tem_seguinte"]) == ([3, 4], True)
    ultima = _consultar(staff, limite="2", pagina="3")
    assert (_ids(ultima), ultima["tem_seguinte"]) == ([5], False)
    assert _consultar(staff, limite="2", pagina="4")["itens"] == []


def test_rf14_limite_por_omissao_50(staff, perturbacoes):
    perturbacoes(*(_encerrada(i, 1) for i in range(1, 52)))
    corpo = _consultar(staff)
    assert (len(corpo["itens"]), corpo["limite"], corpo["tem_seguinte"]) == (50, 50, True)


def test_rf14_filtro_por_linha_inclui_paragens_viagens_e_a_rede_inteira(staff, perturbacoes):
    perturbacoes(
        _encerrada(1, 1, ambito="linha", elemento_id="L1"),
        _encerrada(2, 1, ambito="linha", elemento_id="L2"),
        _encerrada(3, 1, ambito="paragem", elemento_id="P03"),  # só na L1
        _encerrada(4, 1, ambito="viagem", elemento_id="L1-U-0700"),
        _encerrada(5, 1, ambito="periodo"),
    )
    assert sorted(_ids(_consultar(staff, linha_id="L1"))) == [1, 3, 4, 5]


def test_rf14_linha_inexistente_da_lista_vazia(staff, perturbacoes):
    perturbacoes(_encerrada(1, 1, ambito="periodo"))
    assert _consultar(staff, linha_id="L99")["itens"] == []


def test_rf14_sem_passadas_da_lista_vazia(staff, perturbacoes):
    perturbacoes(_perturbacao(1))
    assert _consultar(staff) == {"itens": [], "pagina": 1, "limite": 50, "tem_seguinte": False}


@pytest.mark.parametrize(
    "params",
    [
        {"limite": "0"},
        {"limite": "101"},
        {"limite": "dez"},
        {"pagina": "0"},
        {"pagina": "-1"},
        {"pagina": "1000000"},
        {"linha_id": "L 1"},
    ],
)
def test_rf14_parametros_invalidos_dao_422(staff, perturbacoes, params):
    perturbacoes()
    assert cliente.get(ROTA, params=params, headers=staff).status_code == 422


# Base de dados (ligação falsa)


class _LigacaoFalsa:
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
    ("linha", "esperados"),
    [
        (None, (AGORA, 3, 20)),
        ("L1", (AGORA, "L1", "L1", "L1", "L1", 3, 20)),
    ],
)
def test_rf14_consulta_na_base_e_uma_so_com_parametros(base, linha, esperados):
    repositorio.listar_historico_perturbacoes(AGORA, linha, 2, 11)
    [(sql, parametros)] = base.consultas
    assert parametros == esperados
    assert sql.count("%s") == len(esperados)
    assert repositorio._SQL_TERMINA_DEPOIS in sql
    assert "L1" not in sql and "2026" not in sql


def test_rf14_na_base_le_limite_mais_um_para_o_tem_seguinte(base):
    base.linhas = [{"id": 1}, {"id": 2}, {"id": 3}]
    assert repositorio.listar_historico_perturbacoes(AGORA, None, 2, 1) == (
        [{"id": 1}, {"id": 2}],
        True,
    )
