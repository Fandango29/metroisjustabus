"""RF-22, RF-25, RF-26: o bilhete em si, sem base de dados.

Ponto único do código e do estado do bilhete: a compra (#26) usa o estado inicial e o gerador
de código daqui, e a #27 acrescenta aqui a função que calcula o estado (A-01) e, se for preciso,
outro formato de código. Este módulo não importa nada da app, para o repositório o poder usar.
"""

import secrets

# RF-25: na compra o bilhete fica emitido (ainda não usado)
ESTADO_INICIAL = "emitido"

# RF-26, A-11: 16 bytes aleatórios (128 bits), 22 caracteres URL-safe (cabe no VARCHAR(64))
BYTES_CODIGO = 16


def gerar_codigo() -> str:
    """RF-26: código único e não adivinhável do bilhete (o que o validador lê, A-11).

    Vem do módulo secrets (gerador criptográfico), nunca do random, e não é sequencial. A
    unicidade é garantida pela restrição UNIQUE da base: numa colisão, o repositório pede outro.
    """
    return secrets.token_urlsafe(BYTES_CODIGO)


def representacao(bilhete) -> dict:
    """RF-22: o bilhete como a API o devolve ao passageiro (sem a chave nem o passageiro_id)."""
    return {
        "id": bilhete["id"],
        "codigo": bilhete["codigo"],
        "tipo_id": bilhete["tipo_id"],
        "estado": bilhete["estado"],
        "viagens_restantes": bilhete["viagens_restantes"],
        "preco_pago_centimos": bilhete["preco_pago_centimos"],
    }
