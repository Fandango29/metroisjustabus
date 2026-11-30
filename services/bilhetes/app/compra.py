"""RF-22, RF-23: leitura e validação do pedido de compra de um bilhete.

Aqui só se valida o formato, sem base de dados: a chave de idempotência (cabeçalho
Idempotency-Key) e o corpo (tipo_id e, nos ambientes de teste, simular_falha_pagamento). O
passageiro nunca vem do pedido: é o sub do token.

As mensagens de erro nunca repetem o valor recebido.
"""

import re

from app import pagamento, tipos_bilhete
from app.repositorio import DadosInvalidos, TipoNaoEncontrado

CABECALHO_CHAVE = "Idempotency-Key"
MAX_CHAVE = 100  # VARCHAR(100) de bilhetes.chave_idempotencia
CAMPOS = ("tipo_id", "simular_falha_pagamento")

# Letras, algarismos, - e _ (um UUID cabe), até 100 caracteres
_FORMATO_CHAVE = re.compile(rf"[A-Za-z0-9_-]{{1,{MAX_CHAVE}}}", re.ASCII)


class ChaveInvalida(Exception):
    """RF-23: falta o cabeçalho Idempotency-Key ou não tem o formato aceite (400)."""

    mensagem = (
        f"Falta o cabeçalho {CABECALHO_CHAVE} ou é inválido: usar de 1 a {MAX_CHAVE} letras, "
        "algarismos, - ou _ (por exemplo, um UUID)"
    )


def ler_chave(valor) -> str:
    """RF-23: a chave de idempotência do cabeçalho, já validada."""
    if not isinstance(valor, str) or _FORMATO_CHAVE.fullmatch(valor) is None:
        raise ChaveInvalida
    return valor


def ler_pedido(corpo: dict) -> dict:
    """RF-22: o tipo pedido e se se força a falha do pagamento (A-10).

    Campos desconhecidos (o passageiro_id incluído) e tipo_id que não é texto dão 422. Um
    tipo_id fora do formato dos IDs não pode existir: dá 404, como um tipo inexistente.
    """
    if any(campo not in CAMPOS for campo in corpo):
        raise DadosInvalidos(
            "O pedido tem campos que não são permitidos. Campos aceites: " + ", ".join(CAMPOS)
        )
    tipo_id = corpo.get("tipo_id")
    if not isinstance(tipo_id, str):
        raise DadosInvalidos("Falta o tipo_id: enviar o ID do tipo de bilhete como texto")
    simular_falha = corpo.get("simular_falha_pagamento", False)
    if not isinstance(simular_falha, bool):
        raise DadosInvalidos("simular_falha_pagamento inválido: usar true ou false")
    if simular_falha and not pagamento.falha_simulada_permitida():
        raise DadosInvalidos("simular_falha_pagamento só está disponível em ambientes de teste")
    if not tipos_bilhete.id_valido(tipo_id):
        raise TipoNaoEncontrado
    return {"tipo_id": tipo_id, "simular_falha": simular_falha}
