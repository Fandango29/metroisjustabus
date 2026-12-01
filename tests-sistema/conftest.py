"""Testes de sistema (#75): espera que o ambiente de dev esteja pronto antes de testar.

Depois do deploy, o serviço publicado (ou outro, recriado por outro run) pode ainda estar a
arrancar. A fixture ambiente_pronto espera até ESPERA_MAXIMA_S que os quatro /health
respondam ok e que o /version do serviço publicado (SERVICO) tenha o SHA do run
(SHA_ESPERADO). Se não, todos os testes falham com a lista do que faltou.
"""

import os
import time

import httpx
import pytest

from apoio import URLS, novo_cliente

ESPERA_MAXIMA_S = 90
INTERVALO_S = 3


@pytest.fixture(scope="session")
def cliente():
    with novo_cliente() as c:
        yield c


def _o_que_falta(cliente: httpx.Client, servico: str, sha: str) -> list[str]:
    """O que ainda não está pronto; só estados e classes de erro, nunca corpos."""
    falta = []
    for nome, url in URLS.items():
        try:
            resposta = cliente.get(f"{url}/health")
            if resposta.status_code != 200 or resposta.json() != {"status": "ok"}:
                falta.append(f"{nome} /health: {resposta.status_code}")
        except (httpx.HTTPError, ValueError) as erro:
            falta.append(f"{nome} /health: {type(erro).__name__}")
    if servico and sha:
        try:
            resposta = cliente.get(f"{URLS[servico]}/version")
            commit = resposta.json().get("commit") if resposta.status_code == 200 else None
            if commit != sha:
                falta.append(f"{servico} /version: ainda não tem o commit {sha}")
        except (httpx.HTTPError, ValueError, AttributeError) as erro:
            falta.append(f"{servico} /version: {type(erro).__name__}")
    return falta


@pytest.fixture(scope="session", autouse=True)
def ambiente_pronto(cliente):
    servico = os.environ.get("SERVICO", "")
    sha = os.environ.get("SHA_ESPERADO", "")
    if servico and servico not in URLS:
        pytest.fail(f"SERVICO desconhecido: {servico}", pytrace=False)
    limite = time.monotonic() + ESPERA_MAXIMA_S
    while True:
        falta = _o_que_falta(cliente, servico, sha)
        if not falta:
            return
        if time.monotonic() >= limite:
            pytest.fail(
                f"O ambiente de dev não ficou pronto em {ESPERA_MAXIMA_S} s: " + "; ".join(falta),
                pytrace=False,
            )
        time.sleep(INTERVALO_S)
