"""Fixtures das rotas protegidas (RNF-09): JWKS falso e tokens assinados nos testes."""

import copy
from types import SimpleNamespace

import pytest

from app import autenticacao, dados
from tests.tokens import EMISSOR, URL_JWKS, Emissor, jwk_publico, nova_chave


@pytest.fixture(autouse=True)
def outbox_isolado(monkeypatch):
    """RF-13: cada teste começa com o outbox em memória vazio e numa lista própria."""
    monkeypatch.setattr(dados, "OUTBOX", [])


@pytest.fixture(autouse=True)
def lotacao_isolada(monkeypatch):
    """RF-41, RF-44: cada teste começa sem ocupação nem eventos já tratados (em memória)."""
    monkeypatch.setattr(dados, "OCUPACAO", {})
    monkeypatch.setattr(dados, "EVENTOS_PROCESSADOS", set())


@pytest.fixture(autouse=True)
def rede_isolada(monkeypatch):
    """RF-15, RF-16: cada teste começa com uma cópia própria da rede e dos horários de exemplo,
    para as escritas em memória não passarem para outros testes."""
    for nome in (
        "LINHAS",
        "PARAGENS",
        "PARAGENS_POR_LINHA",
        "VIAGENS",
        "TIPOS_DIA",
        "CALENDARIO_EXCECOES",
        "DESCRICOES_EXCECOES",
    ):
        monkeypatch.setattr(dados, nome, copy.deepcopy(getattr(dados, nome)))


@pytest.fixture(scope="session")
def chave_privada():
    return nova_chave()


@pytest.fixture
def jwks(monkeypatch, chave_privada):
    """Configura o Core para o emissor de teste e serve o JWKS a partir da memória.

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
