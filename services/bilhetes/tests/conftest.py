"""Fixtures das rotas protegidas (RNF-09): JWKS falso e tokens assinados nos testes.

As mesmas fixtures do Core (jwks, emissor, staff), para os testes de test_autenticacao.py, que
são uma cópia idêntica nos três serviços.
"""

from datetime import datetime
from types import SimpleNamespace

import pytest

from app import autenticacao, bilhetes, dados
from tests.tokens import EMISSOR, URL_JWKS, Emissor, jwk_publico, nova_chave


@pytest.fixture(autouse=True)
def tipos_isolados(monkeypatch):
    """RF-21: cada teste escreve os tipos numa lista própria (as escritas não passam para os
    outros testes); os dicionários de exemplo nunca são alterados pelo repositório."""
    monkeypatch.setattr(dados, "TIPOS_BILHETE", list(dados.TIPOS_BILHETE))


@pytest.fixture(autouse=True)
def bilhetes_isolados(monkeypatch):
    """RF-22: cada teste começa sem bilhetes em memória (as compras não passam para outros)."""
    monkeypatch.setattr(dados, "BILHETES", [])


@pytest.fixture(autouse=True)
def validacoes_isoladas(monkeypatch):
    """RF-33: cada teste começa sem validações em memória."""
    monkeypatch.setattr(dados, "VALIDACOES", [])


@pytest.fixture(autouse=True)
def outbox_isolado(monkeypatch):
    """RF-22: cada teste começa com o outbox em memória vazio e numa lista própria."""
    monkeypatch.setattr(dados, "OUTBOX", [])


@pytest.fixture
def relogio(monkeypatch):
    """RF-25, A-17: agora fixo em hora de Lisboa; o teste muda-o com relogio.agora = ...

    Substitui bilhetes.agora, o único "agora" do serviço (compra e estado).
    """
    estado = SimpleNamespace(agora=datetime(2026, 12, 1, 9, 0, tzinfo=bilhetes.FUSO))
    monkeypatch.setattr(bilhetes, "agora", lambda: estado.agora)
    return estado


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


SUB_PASSAGEIRO = "3b9d7c41-0000-4000-8000-000passageiro"


@pytest.fixture
def passageiro(emissor):
    """Cabeçalhos de um pedido com um token válido só com o papel passageiro (RF-22)."""
    return emissor.cabecalhos(papeis=("passageiro",), sub=SUB_PASSAGEIRO)


SUB_VALIDADOR = "9a7e5c3b-0000-4000-8000-000validador"


@pytest.fixture
def validador(emissor):
    """Cabeçalhos de um pedido com um token da conta de serviço do cliente validador (#86)."""
    return emissor.cabecalhos(papeis=("validador",), sub=SUB_VALIDADOR, azp="validador")
