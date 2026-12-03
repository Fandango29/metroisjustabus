"""Apoio aos testes da validação (RF-30 a RF-35, #86): compra, corpo do pedido e POST.

Importar como tests.apoio_validacao. A compra usa o repositório (em memória ou na base, conforme
o DATABASE_URL), com o relógio da fixture relogio do conftest.
"""

from datetime import datetime

from fastapi.testclient import TestClient

from app import repositorio
from app.main import app
from tests.conftest import SUB_PASSAGEIRO

cliente = TestClient(app)

CHAVE = "validacao-0001"
LINHA = "L1"
VIAGEM = "L1-U-0700"
DATA = "2026-12-01"
PARAGEM = "P01"


def comprar(tipo_id="SIMPLES", chave="compra-0001", passageiro_id=SUB_PASSAGEIRO):
    """Compra um bilhete e devolve-o (com o código)."""
    bilhete, _ = repositorio.comprar_bilhete(passageiro_id, chave, tipo_id)
    return bilhete


def corpo(codigo, quando: datetime, /, **campos):
    """Corpo de um pedido de validação no instante `quando`; `campos` muda ou acrescenta campos
    (também o código e o instante, como texto)."""
    return {
        "codigo": codigo,
        "linha_id": LINHA,
        "viagem_id": VIAGEM,
        "data_servico": DATA,
        "paragem_id": PARAGEM,
        "instante": quando.isoformat(),
        **campos,
    }


def validar(cabecalhos, corpo_pedido, chave=CHAVE):
    """POST /validacoes com a chave no Idempotency-Key (None: sem o cabeçalho)."""
    cabecalhos = dict(cabecalhos)
    if chave is not None:
        cabecalhos["Idempotency-Key"] = chave
    return cliente.post("/validacoes", json=corpo_pedido, headers=cabecalhos)


def pedido_lido(codigo, instante: datetime, viagem_id=VIAGEM, data_servico=DATA, **campos):
    """O pedido já como o validacao.ler_pedido o devolve (para chamar o repositório)."""
    return {
        "codigo": codigo,
        "linha_id": campos.get("linha_id", LINHA),
        "viagem_id": viagem_id,
        "data_servico": datetime.fromisoformat(data_servico).date(),
        "paragem_id": campos.get("paragem_id", PARAGEM),
        "instante": instante,
    }
