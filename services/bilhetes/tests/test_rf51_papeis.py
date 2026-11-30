"""RF-51 e RNF-09: papéis do Bilhetes, numa app de teste (as rotas reais vêm nas #25 a #28).

O staff gere os tipos de bilhete (RF-21) e consulta as validações (RF-35); o passageiro compra
e consulta os seus bilhetes (RF-22 a RF-26), e o seu passageiro_id é o `sub` do token.
"""

import time
from typing import Annotated

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from app.autenticacao import Utilizador, exigir_papel
from tests.tokens import SUB_STAFF, nova_chave

Passageiro = Annotated[Utilizador, Depends(exigir_papel("passageiro"))]
Staff = Annotated[Utilizador, Depends(exigir_papel("staff"))]

app_teste = FastAPI()


@app_teste.get("/teste/os-meus-bilhetes")
def os_meus_bilhetes(utilizador: Passageiro):
    return {"passageiro_id": utilizador.sub}


@app_teste.post("/teste/tipos-bilhete")
def criar_tipo(utilizador: Staff):
    return {"sub": utilizador.sub}


cliente = TestClient(app_teste)
SUB_PASSAGEIRO = "3b9d7c41-0000-4000-8000-000passageiro"


def _token_passageiro(emissor, **campos):
    return emissor.cabecalhos(papeis=("passageiro",), sub=SUB_PASSAGEIRO, **campos)


# Passageiro


def test_rnf09_passageiro_autenticado_da_200_e_o_passageiro_id_e_o_sub(emissor):
    resposta = cliente.get("/teste/os-meus-bilhetes", headers=_token_passageiro(emissor))
    assert resposta.status_code == 200
    assert resposta.json() == {"passageiro_id": SUB_PASSAGEIRO}


def test_rnf09_rota_do_passageiro_sem_token_da_401(jwks):
    resposta = cliente.get("/teste/os-meus-bilhetes")
    assert resposta.status_code == 401
    assert resposta.headers["www-authenticate"] == "Bearer"


def test_rnf09_rota_do_passageiro_com_token_expirado_da_401(emissor):
    agora = int(time.time())
    cabecalhos = _token_passageiro(emissor, iat=agora - 600, exp=agora - 120)
    assert cliente.get("/teste/os-meus-bilhetes", headers=cabecalhos).status_code == 401


def test_rnf09_rota_do_passageiro_com_token_de_outra_chave_da_401(emissor):
    cabecalhos = emissor.cabecalhos(papeis=("passageiro",), chave=nova_chave())
    assert cliente.get("/teste/os-meus-bilhetes", headers=cabecalhos).status_code == 401


def test_rnf09_rota_do_passageiro_sem_o_papel_passageiro_da_403(emissor):
    cabecalhos = emissor.cabecalhos(papeis=("staff",))
    assert cliente.get("/teste/os-meus-bilhetes", headers=cabecalhos).status_code == 403


# Staff (RF-51: papel distinto do passageiro)


def test_rf51_staff_acede_a_rota_do_staff(staff):
    resposta = cliente.post("/teste/tipos-bilhete", headers=staff)
    assert resposta.status_code == 200
    assert resposta.json() == {"sub": SUB_STAFF}


def test_rf51_passageiro_na_rota_do_staff_da_403(emissor):
    resposta = cliente.post("/teste/tipos-bilhete", headers=_token_passageiro(emissor))
    assert resposta.status_code == 403
    assert resposta.json() == {"detail": "Sem permissão para esta operação"}


def test_rf51_administrador_sem_staff_na_rota_do_staff_da_403(emissor):
    # O administrador gere contas de staff (A-18); o papel não inclui o staff
    cabecalhos = emissor.cabecalhos(papeis=("passageiro", "administrador"))
    assert cliente.post("/teste/tipos-bilhete", headers=cabecalhos).status_code == 403


def test_rf51_rota_do_staff_sem_token_da_401(jwks):
    assert cliente.post("/teste/tipos-bilhete").status_code == 401
