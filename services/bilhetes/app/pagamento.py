"""A-10: pagamento simulado da compra de bilhetes (RF-22).

Não há meio de pagamento nem dados de pagamento: a cobrança é sempre aprovada. Para os testes,
um pedido pode forçar a falha (campo simular_falha_pagamento), mas só nos ambientes que o
permitem com a variável PAGAMENTO_PERMITIR_FALHA_SIMULADA=1 (dev e testes; a produção não a
define).
"""

import os

VARIAVEL_FALHA = "PAGAMENTO_PERMITIR_FALHA_SIMULADA"


class PagamentoRecusado(Exception):
    """A-10: o pagamento simulado falhou (402); não se cria nenhum bilhete."""


def falha_simulada_permitida() -> bool:
    """A-10: o ambiente aceita pedidos que forçam a falha do pagamento."""
    return os.getenv(VARIAVEL_FALHA) == "1"


def cobrar(valor_centimos: int, simular_falha: bool = False) -> None:
    """A-10: cobra o valor (em cêntimos); sempre aprovado, salvo quando se força a falha."""
    if simular_falha:
        raise PagamentoRecusado
