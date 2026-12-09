"""RF-43: o passageiro vê o nível de lotação de uma viagem (baixa, media ou alta).

Em memória (sem DATABASE_URL). O mesmo caso contra o PostgreSQL real está em
tests/integracao/test_integracao_lotacao.py.
"""

from datetime import date

import psycopg
import pytest
from fastapi.testclient import TestClient

from app import dados, lotacao, repositorio
from app.main import app

cliente = TestClient(app)
VIAGEM = "L1-U-0700"
DIA = date(2099, 1, 7)
DIA_TEXTO = DIA.isoformat()


def _definir(ocupacao, capacidade=100, viagem=VIAGEM, dia=DIA):
    """Põe a capacidade da viagem e a ocupação do dia (a rede é isolada por teste)."""
    next(v for v in dados.VIAGENS if v["id"] == viagem)["capacidade"] = capacidade
    dados.OCUPACAO = {(viagem, dia): ocupacao}


def _lotacao(viagem=VIAGEM, data=DIA_TEXTO):
    parametros = {} if data is None else {"data": data}
    return cliente.get(f"/viagens/{viagem}/lotacao", params=parametros)


@pytest.mark.parametrize(
    ("ocupacao", "nivel"),
    [(0, "baixa"), (20, "baixa"), (60, "media"), (70, "media"), (90, "alta"), (100, "alta")],
)
def test_rf43_os_tres_niveis(ocupacao, nivel):
    _definir(ocupacao)
    resposta = _lotacao()
    assert resposta.status_code == 200
    assert resposta.json() == {"viagem": VIAGEM, "data": DIA_TEXTO, "nivel": nivel}


@pytest.mark.parametrize(
    ("ocupacao", "nivel"),
    [(49, "baixa"), (50, "media"), (84, "media"), (85, "alta")],
)
def test_rf43_limites_49_50_84_e_85_por_cento(ocupacao, nivel):
    _definir(ocupacao, capacidade=100)
    assert _lotacao().json()["nivel"] == nivel


def test_rf43_os_limites_valem_com_outra_capacidade_sem_arredondar():
    # 17/20 = 85 % (alta); 8/20 = 40 %; 10/20 = 50 % (media); 33/39 = 84,6 % (media)
    for ocupacao, capacidade, nivel in [
        (17, 20, "alta"),
        (8, 20, "baixa"),
        (10, 20, "media"),
        (33, 39, "media"),
    ]:
        _definir(ocupacao, capacidade)
        assert _lotacao().json()["nivel"] == nivel


def test_rf43_a_percentagem_arredondada_nao_decide_o_nivel():
    # 1699/2000 = 84,95 %: arredondada a 1 casa seria 85,0, mas o nível é media
    assert lotacao.nivel_de_lotacao(1699, 2000) == "media"
    assert lotacao.nivel_de_lotacao(1700, 2000) == "alta"


def test_rf43_ocupacao_acima_da_capacidade_e_alta():
    _definir(150, capacidade=100)
    assert _lotacao().json()["nivel"] == "alta"


def test_rf43_sem_token_responde_200_e_so_traz_o_nivel():
    _definir(60)
    resposta = _lotacao()  # sem cabeçalhos
    assert resposta.status_code == 200
    assert set(resposta.json()) == {"viagem", "data", "nivel"}
    texto = resposta.text
    for proibido in ("ocupacao", "capacidade", "disponivel", "percentagem"):
        assert proibido not in texto


def test_rf43_sem_data_usa_o_dia_de_hoje(monkeypatch):
    monkeypatch.setattr("app.main._hoje", lambda: DIA)
    _definir(90)
    resposta = _lotacao(data=None)
    assert resposta.status_code == 200
    assert resposta.json() == {"viagem": VIAGEM, "data": DIA_TEXTO, "nivel": "alta"}


def test_rf43_outro_dia_sem_validacoes_e_baixa():
    _definir(90)
    assert _lotacao(data="2099-01-08").json()["nivel"] == "baixa"


def test_rf43_viagem_inexistente_ou_com_id_invalido_da_404():
    assert _lotacao(viagem="NAO-EXISTE").status_code == 404
    assert _lotacao(viagem="id%20invalido").status_code == 404


@pytest.mark.parametrize("data", ["2099-02-30", "ontem", "07-01-2099", ""])
def test_rf43_data_invalida_da_422_sem_repetir_o_valor(data):
    resposta = _lotacao(data=data)
    assert resposta.status_code == 422
    assert data not in resposta.json()["detail"] or data == ""


def test_rf43_com_a_base_em_baixo_da_503_sem_o_texto_do_erro(monkeypatch):
    def falhar(*_):
        raise psycopg.OperationalError("segredo-do-erro")

    monkeypatch.setattr(repositorio, "obter_ocupacao", falhar)
    resposta = _lotacao()
    assert resposta.status_code == 503
    assert "segredo-do-erro" not in resposta.text
