"""Tokens de teste para as rotas protegidas (RNF-09), sem Keycloak real.

Um par de chaves RSA gerado nos testes: a pública vai para um JWKS falso (ver a fixture jwks
em conftest.py) e a privada assina os tokens, com os campos que o Keycloak põe num access
token do cliente `web`. Importar sempre como `tests.tokens`, para haver uma só cópia do SEM.
"""

import time

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm

EMISSOR = "http://keycloak.teste/realms/metroisjustabus"
URL_JWKS = "http://keycloak-interno.teste/realms/metroisjustabus/protocol/openid-connect/certs"
KID = "chave-teste"
SUB_STAFF = "6f1c2a9e-0000-4000-8000-00000000staff"
SEM = object()  # valor de um campo que deve faltar no token


def nova_chave():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


def jwk_publico(chave, kid=KID):
    jwk = RSAAlgorithm.to_jwk(chave.public_key(), as_dict=True)
    return {**jwk, "kid": kid, "alg": "RS256", "use": "sig"}


class Emissor:
    """Assina tokens como o Keycloak; cada campo pode ser mudado, ou tirado com SEM."""

    def __init__(self, chave):
        self.chave = chave

    def token(self, papeis=("passageiro", "staff"), chave=None, kid=KID, **campos):
        agora = int(time.time())
        conteudo = {
            "iss": EMISSOR,
            "sub": SUB_STAFF,
            "azp": "web",
            "typ": "Bearer",
            "iat": agora,
            "exp": agora + 300,
            "realm_access": {"roles": list(papeis)},
            **campos,
        }
        conteudo = {nome: valor for nome, valor in conteudo.items() if valor is not SEM}
        cabecalho = {} if kid is SEM else {"kid": kid}
        return jwt.encode(conteudo, chave or self.chave, algorithm="RS256", headers=cabecalho)

    def cabecalhos(self, **kwargs):
        return {"Authorization": f"Bearer {self.token(**kwargs)}"}
