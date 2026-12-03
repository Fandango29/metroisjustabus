"""RF-52 a RF-54 contra um PostgreSQL real: subscrições, preferências e o esquema (#92)."""

from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest
from fastapi.testclient import TestClient

from app import repositorio, subscricoes
from app.main import app

cliente = TestClient(app)
SUB_A = "aaaaaaaa-0000-4000-8000-000000000001"
SUB_B = "bbbbbbbb-0000-4000-8000-000000000002"


def _subscrever(cabecalhos, tipo="linha", alvo_id="L1"):
    return cliente.post("/subscricoes", json={"tipo": tipo, "alvo_id": alvo_id}, headers=cabecalhos)


def test_rf52_subscrever_guarda_na_base_com_o_sub_do_token(base, passageiro):
    resposta = _subscrever(passageiro, "paragem", "P1")
    assert resposta.status_code == 201
    linhas = base.sql("SELECT passageiro_id, tipo, alvo_id, ativa FROM subscricoes")
    assert linhas == [(SUB_A, "paragem", "P1", True)]


def test_rf52_subscrever_duas_vezes_nao_duplica(base, passageiro):
    primeira = _subscrever(passageiro)
    segunda = _subscrever(passageiro)
    assert (primeira.status_code, segunda.status_code) == (201, 200)
    assert segunda.json() == primeira.json()
    assert base.valor("SELECT count(*) FROM subscricoes") == 1


def test_rf52_pedidos_iguais_ao_mesmo_tempo_dao_uma_so_subscricao(base):
    with ThreadPoolExecutor(max_workers=8) as pool:
        resultados = list(
            pool.map(lambda _: repositorio.criar_subscricao(SUB_A, "linha", "L1"), range(8))
        )
    assert sum(nova for _subscricao, nova in resultados) == 1
    assert len({s["id"] for s, _nova in resultados}) == 1
    assert base.valor("SELECT count(*) FROM subscricoes") == 1


def test_rf52_limite_de_100_na_base(base, passageiro, outro_passageiro):
    for numero in range(subscricoes.MAX_SUBSCRICOES):
        repositorio.criar_subscricao(SUB_A, "linha", f"L{numero}")
    assert _subscrever(passageiro, "linha", "EXTRA").status_code == 422
    assert _subscrever(passageiro, "linha", "L0").status_code == 200
    assert _subscrever(outro_passageiro, "linha", "EXTRA").status_code == 201
    assert base.valor("SELECT count(*) FROM subscricoes WHERE passageiro_id = %s", (SUB_A,)) == 100


def test_rf53_listar_so_as_proprias_e_remover_so_as_proprias(base, passageiro, outro_passageiro):
    minha = _subscrever(passageiro, "linha", "L1").json()["id"]
    _subscrever(outro_passageiro, "linha", "L9")
    assert [s["alvo_id"] for s in cliente.get("/subscricoes", headers=passageiro).json()] == ["L1"]
    # A de outro passageiro dá 404 e continua na base
    assert cliente.delete(f"/subscricoes/{minha}", headers=outro_passageiro).status_code == 404
    assert base.valor("SELECT count(*) FROM subscricoes") == 2
    assert cliente.delete(f"/subscricoes/{minha}", headers=passageiro).status_code == 204
    assert base.sql("SELECT passageiro_id FROM subscricoes") == [(SUB_B,)]
    assert cliente.delete(f"/subscricoes/{minha}", headers=passageiro).status_code == 404


def test_rf54_sem_registo_devolve_os_valores_por_omissao(base, passageiro):
    resposta = cliente.get("/preferencias", headers=passageiro)
    assert resposta.json() == {
        "canais": ["app"],
        "tipos_evento": ["perturbacao", "horario", "rede"],
    }
    assert base.valor("SELECT count(*) FROM preferencias") == 0


def test_rf54_definir_substitui_e_cada_passageiro_tem_as_suas(base, passageiro, outro_passageiro):
    primeiras = {"canais": ["app", "email"], "tipos_evento": ["rede"]}
    segundas = {"canais": ["email"], "tipos_evento": ["horario", "rede"]}
    assert cliente.put("/preferencias", json=primeiras, headers=passageiro).json() == primeiras
    assert cliente.put("/preferencias", json=segundas, headers=passageiro).json() == segundas
    assert cliente.get("/preferencias", headers=passageiro).json() == segundas
    assert cliente.get("/preferencias", headers=outro_passageiro).json()["canais"] == ["app"]
    assert base.valor("SELECT count(*) FROM preferencias") == 1


def test_rf52_a_base_recusa_valores_fora_do_esquema(base):
    with pytest.raises(psycopg.errors.CheckViolation):
        base.sql(
            "INSERT INTO subscricoes (passageiro_id, tipo, alvo_id) VALUES ('x', 'autocarro', 'L1')"
        )
    with pytest.raises(psycopg.errors.CheckViolation):
        base.sql("INSERT INTO preferencias VALUES ('x', ARRAY['sms'], ARRAY['rede'], now())")
    with pytest.raises(psycopg.errors.CheckViolation):
        base.sql("INSERT INTO preferencias VALUES ('x', ARRAY[]::text[], ARRAY['rede'], now())")


def test_rf52_dados_em_memoria_e_na_base_dao_o_mesmo(dois_modos):
    def sequencia():
        primeira = repositorio.criar_subscricao(SUB_A, "linha", "L1")
        repetida = repositorio.criar_subscricao(SUB_A, "linha", "L1")
        repositorio.criar_subscricao(SUB_B, "paragem", "P1")
        proprias = [(s["tipo"], s["alvo_id"]) for s in repositorio.listar_subscricoes(SUB_A)]
        repositorio.remover_subscricao(SUB_A, primeira[0]["id"])
        return primeira[1], repetida[1], proprias, repositorio.obter_preferencias(SUB_A)

    memoria, base = dois_modos(sequencia)
    assert memoria == base == (True, False, [("linha", "L1")], repositorio._por_omissao())
