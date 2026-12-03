"""RNF-09, #86: quem pode validar. Só o papel validador num token do cliente validador.

Um token da Web App (azp web) nunca valida, mesmo com o papel validador; um token do cliente
validador nunca serve nas rotas do passageiro nem do staff, mesmo com esses papéis.
"""

import pytest

from app import dados
from tests.apoio_validacao import cliente, comprar, corpo, validar


@pytest.fixture(autouse=True)
def sem_base_de_dados(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)


def test_rnf09_validacao_sem_token_da_401(jwks, relogio):
    resposta = validar({}, corpo("codigo", relogio.agora))
    assert resposta.status_code == 401
    assert resposta.headers["www-authenticate"] == "Bearer"


def test_rnf09_validacao_com_token_invalido_da_401(validador, relogio):
    token = validador["Authorization"]
    resposta = validar({"Authorization": token[:-4] + "AAAA"}, corpo("codigo", relogio.agora))
    assert resposta.status_code == 401


@pytest.mark.parametrize(
    "papeis", [("passageiro",), ("staff",), ("passageiro", "staff", "administrador")]
)
def test_rnf09_validacao_com_tokens_da_web_da_403(emissor, relogio, papeis):
    bilhete = comprar()
    resposta = validar(emissor.cabecalhos(papeis=papeis), corpo(bilhete["codigo"], relogio.agora))
    assert resposta.status_code == 403
    assert dados.VALIDACOES == []


def test_rnf09_papel_validador_num_token_da_web_nao_valida(emissor, relogio):
    bilhete = comprar()
    cabecalhos = emissor.cabecalhos(papeis=("validador",), azp="web")
    assert validar(cabecalhos, corpo(bilhete["codigo"], relogio.agora)).status_code == 403
    assert dados.VALIDACOES == []


def test_rnf09_token_do_validador_sem_o_papel_da_403(emissor, relogio):
    cabecalhos = emissor.cabecalhos(papeis=("passageiro",), azp="validador")
    assert validar(cabecalhos, corpo("codigo", relogio.agora)).status_code == 403


def test_rnf09_token_do_validador_nao_compra_nem_gere_tipos(emissor):
    # A conta de serviço recebe o passageiro pelos papéis por omissão: não conta neste cliente
    cabecalhos = emissor.cabecalhos(
        papeis=("validador", "passageiro", "staff"), azp="validador", sub="conta-de-servico"
    )
    compra = cliente.post(
        "/bilhetes", json={"tipo_id": "SIMPLES"}, headers={**cabecalhos, "Idempotency-Key": "k"}
    )
    assert compra.status_code == 403
    assert cliente.get("/bilhetes/meus", headers=cabecalhos).status_code == 403
    assert cliente.post("/tipos-bilhete/SIMPLES/desativar", headers=cabecalhos).status_code == 403
    assert dados.BILHETES == []


def test_rnf09_validador_valida_e_o_validador_id_e_o_sub(validador, relogio):
    bilhete = comprar()
    assert validar(validador, corpo(bilhete["codigo"], relogio.agora)).status_code == 201
    assert dados.VALIDACOES[0]["validador_id"] == "9a7e5c3b-0000-4000-8000-000validador"
