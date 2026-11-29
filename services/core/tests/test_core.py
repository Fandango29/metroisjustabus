import psycopg
from fastapi.testclient import TestClient

from app import dados, repositorio
from app.main import app

cliente = TestClient(app)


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
