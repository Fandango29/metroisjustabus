"""Fixtures das rotas protegidas (RNF-09): JWKS falso e tokens assinados nos testes.

As mesmas fixtures do Core (jwks, emissor, staff), para os testes de test_autenticacao.py, que
são uma cópia idêntica nos três serviços.
"""

from types import SimpleNamespace

import pytest

from app import autenticacao
from tests.tokens import EMISSOR, URL_JWKS, Emissor, jwk_publico, nova_chave


@pytest.fixture(scope="session")
def chave_privada():
    return nova_chave()


@pytest.fixture
def jwks(monkeypatch, chave_privada):
    """Configura o serviço para o emissor de teste e serve o JWKS a partir da memória.

    Devolve o conjunto de chaves (o teste pode trocá-lo, ou pôr lá uma exceção para simular
    o Keycloak em baixo), a lista dos URLs pedidos e o relógio da cache (`relogio.agora`).
    """
    estado = SimpleNamespace(
        conjunto={"keys": [jwk_publico(chave_privada)]},
        pedidos=[],
        relogio=SimpleNamespace(agora=1000.0),
    )

    def obter(url):
        estado.pedidos.append(url)
        if isinstance(estado.conjunto, Exception):
            raise estado.conjunto
        return estado.conjunto

    monkeypatch.setenv("KEYCLOAK_ISSUER", EMISSOR)
    monkeypatch.setenv("KEYCLOAK_JWKS_URL", URL_JWKS)
    monkeypatch.delenv("KEYCLOAK_CLIENTE", raising=False)
    monkeypatch.delenv("KEYCLOAK_CLIENTE_VALIDADOR", raising=False)
    monkeypatch.setattr(
        autenticacao, "chaves", autenticacao.ChavesJWKS(obter, lambda: estado.relogio.agora)
    )
    return estado


@pytest.fixture
def emissor(jwks, chave_privada):
    return Emissor(chave_privada)


@pytest.fixture
def staff(emissor):
    """Cabeçalhos de um pedido com um token válido com o papel staff."""
    return emissor.cabecalhos()
