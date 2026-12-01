"""Endereços dos serviços e pedidos comuns aos testes de sistema (#75)."""

import os

import httpx


def _url(variavel: str, omissao: str) -> str:
    return os.environ.get(variavel, omissao).rstrip("/")


# Portas publicadas pelo compose de dev na metro-dev
URLS = {
    "core": _url("CORE_URL", "http://localhost:8000"),
    "bilhetes": _url("BILHETES_URL", "http://localhost:8001"),
    "notificacoes": _url("NOTIFICACOES_URL", "http://localhost:8002"),
    "web": _url("WEB_URL", "http://localhost:8003"),
}
SERVICOS_PYTHON = ("core", "bilhetes", "notificacoes")

# Cada pedido tem um limite próprio: um serviço pendurado não pendura o job
TEMPO_LIMITE_S = 5


def novo_cliente() -> httpx.Client:
    return httpx.Client(timeout=TEMPO_LIMITE_S, follow_redirects=False)


def obter_json(cliente: httpx.Client, servico: str, caminho: str):
    """GET que tem de dar 200 com JSON; a mensagem de erro diz o pedido e o estado."""
    resposta = cliente.get(f"{URLS[servico]}{caminho}")
    assert resposta.status_code == 200, f"{servico} GET {caminho}: {resposta.status_code}"
    return resposta.json()
