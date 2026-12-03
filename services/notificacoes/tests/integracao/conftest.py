"""Testes de integração das Notificações com um PostgreSQL real (#92, como a #25 do Bilhetes).

Só correm com a variável TESTES_DATABASE_URL (o URL da base metro_testes); sem ela são
saltados e os testes unitários continuam em memória. Antes de cada teste, o esquema public é
apagado e criado de novo com os scripts de deploy/dev/init-db-notificacoes por ordem (01, 02...):
cada teste prova que os scripts funcionam numa base vazia e não depende dos outros.

O DATABASE_URL nunca vem do ambiente: só a fixture `base` o define, durante o teste. As
subscrições em memória estão isoladas pela fixture subscricoes_isoladas de tests/conftest.py.
"""

import os
from pathlib import Path

import pytest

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
def dois_modos(base, monkeypatch):
    """Corre a mesma função do repositório em memória e no PostgreSQL: (memória, base).

    Uma exceção num dos modos é devolvida como resultado, para comparar também os erros.
    """

    def correr_um(funcao, *args):
        try:
            return funcao(*args)
        except Exception as erro:  # compara-se a classe e a mensagem
            return (type(erro), str(erro))

    def correr(funcao, *args):
        monkeypatch.delenv("DATABASE_URL")
        try:
            em_memoria = correr_um(funcao, *args)
        finally:
            monkeypatch.setenv("DATABASE_URL", base.url)
        return em_memoria, correr_um(funcao, *args)

    return correr
