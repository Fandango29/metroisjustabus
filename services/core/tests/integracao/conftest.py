"""Testes de integração do Core com um PostgreSQL real (issue #52).

Só correm com a variável TESTES_DATABASE_URL (o URL da base metro_testes); sem ela são
saltados e os testes unitários continuam em memória. Antes de cada teste, o esquema public é
apagado e criado de novo com os scripts de deploy/dev/init-db por ordem (01, 02, 03...): cada
teste prova que os scripts funcionam numa base vazia e não depende dos outros.

O DATABASE_URL nunca vem do ambiente: só a fixture `base` o define, durante o teste.
"""

import os
from pathlib import Path

import pytest

from app import dados
from tests.integracao.base_testes import PASTA, VARIAVEL_URL, Base, preparar_esquema


def pytest_collection_modifyitems(config, items):
    """Marca com `integracao` os testes desta pasta e salta-os se não houver base de testes."""
    saltar = pytest.mark.skip(reason=f"sem {VARIAVEL_URL}: não há PostgreSQL de testes")
    for item in items:
        if PASTA in Path(item.path).parents:
            item.add_marker(pytest.mark.integracao)
            if not os.getenv(VARIAVEL_URL):
                item.add_marker(saltar)


@pytest.fixture
def base(monkeypatch):
    url = os.environ[VARIAVEL_URL]
    preparar_esquema(url)
    monkeypatch.setenv("DATABASE_URL", url)
    return Base(url)


@pytest.fixture
def memoria(monkeypatch):
    """Perturbações em memória numa lista própria: as escritas não passam para outros testes."""
    monkeypatch.setattr(dados, "PERTURBACOES", list(dados.PERTURBACOES))


@pytest.fixture
def dois_modos(base, memoria, monkeypatch):
    """Corre a mesma função do repositório em memória e no PostgreSQL: (memória, base)."""

    def correr(funcao, *args, **kwargs):
        monkeypatch.delenv("DATABASE_URL")
        try:
            em_memoria = funcao(*args, **kwargs)
        finally:
            monkeypatch.setenv("DATABASE_URL", base.url)
        return em_memoria, funcao(*args, **kwargs)

    return correr
