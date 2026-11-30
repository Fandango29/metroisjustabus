"""RF-26, A-11: formato do código do bilhete (o que o QR leva) e o código fora dos logs.

A origem no secrets, a unicidade em 1000 códigos e a nova tentativa numa colisão já estão em
tests/test_rf22_pedido_compra.py e tests/test_rf23_repositorio_compra.py; a restrição UNIQUE da
base em tests/integracao/test_integracao_rf25.py.
"""

import logging
import re

import pytest

from app import bilhetes, repositorio

# 16 bytes em base64 URL-safe sem padding: 22 caracteres que cabem num QR e num URL, sem escapes
FORMATO_QR = re.compile(r"[A-Za-z0-9_-]{22}")


@pytest.fixture(autouse=True)
def sem_base_de_dados(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)


def test_rf26_codigo_tem_o_formato_do_qr():
    for _ in range(1000):
        assert FORMATO_QR.fullmatch(bilhetes.gerar_codigo())


def test_rf26_codigos_nao_sao_sequenciais():
    codigos = [bilhetes.gerar_codigo() for _ in range(10_000)]
    assert len(set(codigos)) == len(codigos)
    assert codigos != sorted(codigos)
    # 128 bits ao acaso: dois códigos seguidos quase nunca partilham os 4 primeiros caracteres
    prefixos_iguais = sum(a[:4] == b[:4] for a, b in zip(codigos, codigos[1:], strict=False))
    assert prefixos_iguais <= 2


def test_rf26_codigo_repetido_nao_vai_para_os_logs(monkeypatch, caplog):
    codigos = iter(["codigo-repetido-xyz", "codigo-repetido-xyz", "codigo-novo"])
    monkeypatch.setattr(bilhetes, "gerar_codigo", lambda: next(codigos))
    with caplog.at_level(logging.DEBUG):
        repositorio.comprar_bilhete("p", "chave-1", "SIMPLES")
        repositorio.comprar_bilhete("p", "chave-2", "SIMPLES")
    texto = "\n".join(str(vars(r)) for r in caplog.records)
    assert "código de bilhete repetido" in texto
    assert "codigo-repetido-xyz" not in texto
    assert "codigo-novo" not in texto
