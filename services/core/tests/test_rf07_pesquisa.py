"""RF-07: o visitante pesquisa paragens e linhas por parte do nome, sem distinguir maiúsculas
nem acentos (GET /linhas?q= e GET /paragens?q=).

Em memória (sem DATABASE_URL), com a rede de exemplo de app/dados.py. A consulta no PostgreSQL
é testada com uma ligação falsa aqui e com a base real em tests/integracao.
"""

import pytest
from fastapi.testclient import TestClient

from app import dados, pesquisa, repositorio
from app.main import app

cliente = TestClient(app)


def _ids(caminho, q=None):
    resposta = cliente.get(caminho, params={} if q is None else {"q": q})
    assert resposta.status_code == 200, resposta.text
    return [item["id"] for item in resposta.json()]


def test_rf07_pesquisa_de_linhas_por_parte_do_nome():
    assert _ids("/linhas", "hospital") == ["L1"]
    assert _ids("/linhas", "PRAIA") == ["L2"]


def test_rf07_pesquisa_de_linhas_ignora_acentos_nos_dois_sentidos():
    # "Estação Central - Hospital": sem acento na pesquisa, e com acento numa letra que não o tem
    assert _ids("/linhas", "estacao") == ["L1"]
    assert _ids("/linhas", "ÉSTAÇÃO") == ["L1"]


def test_rf07_linhas_sem_q_continuam_todas_como_no_rf01():
    assert _ids("/linhas") == ["L1", "L2"]


def test_rf07_pesquisa_sem_resultados_e_lista_vazia():
    assert _ids("/linhas", "aeroporto") == []
    assert _ids("/paragens", "aeroporto") == []


def test_rf07_pesquisa_de_paragens_por_parte_do_nome_e_sem_acentos():
    assert _ids("/paragens", "republica") == ["P02"]
    assert _ids("/paragens", "  praÇa  ") == ["P02"]
    assert _ids("/paragens", "ia") == ["P05"]  # Praia


def test_rf07_paragens_sem_q_sao_todas_as_ativas_com_id_e_nome():
    resposta = cliente.get("/paragens")
    assert resposta.status_code == 200
    assert resposta.json()[0] == {"id": "P01", "nome": "Estação Central"}
    assert [p["id"] for p in resposta.json()] == ["P01", "P02", "P03", "P04", "P05"]


def test_rf07_paragem_inativa_nao_aparece_na_pesquisa():
    dados.PARAGENS[2]["ativa"] = False  # P03 Hospital
    assert _ids("/paragens", "hospital") == []
    assert "P03" not in _ids("/paragens")


@pytest.mark.parametrize("caminho", ["/linhas", "/paragens"])
def test_rf07_percentagem_e_sublinhado_sao_texto_e_nao_curingas(caminho):
    assert _ids(caminho, "%") == []
    assert _ids(caminho, "_") == []


def test_rf07_percentagem_no_nome_encontra_se_como_texto():
    dados.LINHAS.append({"id": "L9", "nome": "Linha 100% elétrica", "ativa": True})
    assert _ids("/linhas", "100%") == ["L9"]
    assert _ids("/linhas", "ELETRICA") == ["L9"]


@pytest.mark.parametrize("caminho", ["/linhas", "/paragens"])
@pytest.mark.parametrize("q", ["", "   ", "x" * 61])
def test_rf07_pesquisa_vazia_ou_longa_demais_da_422_sem_repetir_o_valor(caminho, q):
    resposta = cliente.get(caminho, params={"q": q})
    assert resposta.status_code == 422
    assert resposta.json() == {"detail": pesquisa.MENSAGEM_INVALIDA}


def test_rf07_pesquisa_com_60_caracteres_e_aceite():
    assert _ids("/paragens", "x" * 60) == []


def test_rf07_as_duas_strings_da_regra_tem_o_mesmo_tamanho_e_so_ascii_no_resultado():
    assert len(pesquisa.ACENTOS) == len(pesquisa.SEM_ACENTOS)
    assert pesquisa.SEM_ACENTOS.isascii()
    assert pesquisa.normalizar("ÁÀÂÃÄÇÉÈÊËÍÌÎÏÑÓÒÔÕÖÚÙÛÜ") == "aaaaaceeeeiiiinooooouuuu"


def test_rf07_parametros_sql_escapam_os_curingas_e_a_barra():
    acentos, sem_acentos, padrao = pesquisa.parametros_sql("A%b_c\\Ç")
    assert (acentos, sem_acentos) == (pesquisa.ACENTOS, pesquisa.SEM_ACENTOS)
    assert padrao == "%a\\%b\\_c\\\\c%"


# Base de dados (ligação falsa)


class _LigacaoFalsa:
    def __init__(self):
        self.consultas = []

    def execute(self, sql, parametros):
        self.consultas.append((sql, parametros))
        return self

    def fetchall(self):
        return []

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


@pytest.fixture
def base(monkeypatch):
    ligacao = _LigacaoFalsa()
    monkeypatch.setattr(repositorio, "_url_base_dados", lambda: "postgresql://falso")
    monkeypatch.setattr(repositorio.psycopg, "connect", lambda *_a, **_k: ligacao)
    return ligacao


@pytest.mark.parametrize(
    "funcao", [repositorio.obter_linhas, repositorio.obter_paragens_publicas]
)
def test_rf07_consulta_na_base_usa_parametros_e_o_mesmo_fragmento(base, funcao):
    funcao("Praça%")
    [(sql, parametros)] = base.consultas
    assert pesquisa.SQL_NOME_CONTEM.format(coluna="nome") in sql
    assert "Pra" not in sql and "%%" not in sql
    assert parametros == pesquisa.parametros_sql("Praça%")


def test_rf07_paragens_na_base_so_ativas_e_sem_q_sem_parametros(base):
    repositorio.obter_paragens_publicas()
    [(sql, parametros)] = base.consultas
    assert "WHERE ativa" in sql
    assert parametros == ()
