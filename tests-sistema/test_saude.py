"""RNF-12 e RNF-17 no ambiente de dev: saúde, versão e /metrics fora da porta da API."""

import os
import re

import pytest

from apoio import SERVICOS_PYTHON, URLS, obter_json

_SHA = re.compile(r"[0-9a-f]{40}")


@pytest.mark.parametrize("servico", list(URLS))
def test_rnf12_health_responde_ok(cliente, servico):
    assert obter_json(cliente, servico, "/health") == {"status": "ok"}


@pytest.mark.parametrize("servico", list(URLS))
def test_rnf17_version_tem_o_sha_do_commit(cliente, servico):
    versao = obter_json(cliente, servico, "/version")
    assert versao["servico"] == servico
    # As imagens da pipeline levam o SHA completo; "desconhecido" é uma imagem sem ele
    assert _SHA.fullmatch(versao["commit"]), f"{servico}: commit {versao['commit']!r}"
    if servico == os.environ.get("SERVICO") and os.environ.get("SHA_ESPERADO"):
        assert versao["commit"] == os.environ["SHA_ESPERADO"]


@pytest.mark.parametrize("servico", SERVICOS_PYTHON)
def test_rnf12_metrics_nao_esta_na_porta_da_api(cliente, servico):
    # O /metrics só é servido na porta interna 9000, lida pelo Prometheus (#74)
    assert cliente.get(f"{URLS[servico]}/metrics").status_code == 404
