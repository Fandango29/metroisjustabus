"""RNF-09 no ambiente de dev: as rotas protegidas recusam pedidos sem um token válido.

Os três casos são recusados antes de ir ao JWKS, por isso não dependem do Keycloak. Só
leitura, também se a autenticação falhasse: corpo vazio, IDs que não existem e nenhuma
Idempotency-Key, que nenhuma rota aceitaria. As Notificações ainda não têm rotas protegidas.
"""

import base64
import json

import pytest

from apoio import URLS

ROTAS = [
    ("core", "POST", "/perturbacoes"),
    ("core", "PATCH", "/perturbacoes/999999999"),
    ("core", "POST", "/perturbacoes/999999999/encerrar"),
    ("bilhetes", "POST", "/tipos-bilhete"),
    ("bilhetes", "PATCH", "/tipos-bilhete/inexistente-sistema"),
    ("bilhetes", "POST", "/tipos-bilhete/inexistente-sistema/desativar"),
    ("bilhetes", "POST", "/bilhetes"),
    ("bilhetes", "GET", "/bilhetes/meus"),
    ("bilhetes", "GET", "/bilhetes/999999999"),
]


def _b64(dados: dict) -> str:
    texto = json.dumps(dados, separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(texto).rstrip(b"=").decode()


# Token sem assinatura (alg none), com os dois papéis: tem de ser recusado na mesma
_TOKEN_ALG_NONE = (
    _b64({"alg": "none", "typ": "JWT", "kid": "sistema"})
    + "."
    + _b64({"sub": "sistema", "typ": "Bearer", "realm_access": {"roles": ["staff", "passageiro"]}})
    + "."
)

AUTORIZACOES = {
    "sem_token": {},
    "bearer_malformado": {"Authorization": "Bearer nao-e-um-jwt"},
    "alg_none": {"Authorization": f"Bearer {_TOKEN_ALG_NONE}"},
}


@pytest.mark.parametrize("autorizacao", list(AUTORIZACOES))
@pytest.mark.parametrize(
    ("servico", "metodo", "caminho"), ROTAS, ids=[f"{s}-{m}-{c}" for s, m, c in ROTAS]
)
def test_rnf09_rota_protegida_recusa_sem_token_valido(
    cliente, servico, metodo, caminho, autorizacao
):
    corpo = {} if metodo != "GET" else None
    resposta = cliente.request(
        metodo, f"{URLS[servico]}{caminho}", json=corpo, headers=AUTORIZACOES[autorizacao]
    )
    assert resposta.status_code == 401
    assert resposta.headers.get("www-authenticate") == "Bearer"
