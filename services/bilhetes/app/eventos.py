"""Eventos do Bilhetes (RF-22, RF-34): a origem, os tipos, as routing keys e os dados.

O envelope de docs/convencao-eventos.md e a escrita no outbox estão em app/envelope.py
(partilhado com o Core); a escrita é chamada em repositorio._depois_de_emitir e
repositorio._depois_de_validar, e a publicação no RabbitMQ é do app/relay.py.

Os dados levam só o necessário (RNF-11, A-19): nunca o código do bilhete (é a credencial que o
validador lê no QR, RF-26), a chave de idempotência nem o passageiro_id (o sub do Keycloak).
"""

from app import envelope

ORIGEM = "bilhetes"
BILHETE_EMITIDO = "BilheteEmitido"
BILHETE_VALIDADO = "BilheteValidado"

# Routing key de cada tipo de evento: <serviço>.<entidade>.<ação>
ROUTING_KEYS = {
    BILHETE_EMITIDO: "bilhetes.bilhete.emitido",
    BILHETE_VALIDADO: "bilhetes.bilhete.validado",
}


def bilhete_emitido(bilhete) -> dict:
    """RF-22: envelope do BilheteEmitido para um bilhete novo.

    `ocorrido_em` é o comprado_em do bilhete. Os dados são uma lista fixa de campos (um campo
    novo do bilhete nunca entra no evento sem querer).
    """
    dados = {
        "bilhete_id": bilhete["id"],
        "tipo_bilhete_id": bilhete["tipo_id"],
        "preco_pago_centimos": bilhete["preco_pago_centimos"],
    }
    return envelope.novo(ORIGEM, BILHETE_EMITIDO, bilhete["comprado_em"], dados)


def bilhete_validado(validacao) -> dict:
    """RF-34: envelope do BilheteValidado para uma validação aceite nova (#86).

    `ocorrido_em` é o instante da validação. Os dados são uma lista fixa, só com o que a lotação
    precisa: além do código, do passageiro_id e do validador_id, fica de fora o bilhete_id
    (juntá-lo às viagens permitiria seguir as deslocações de uma pessoa, A-19).
    """
    dados = {
        "validacao_id": str(validacao["id"]),
        "tipo_bilhete_id": validacao["tipo_bilhete_id"],
        "linha_id": validacao["linha_id"],
        "viagem_id": validacao["viagem_id"],
        "data_servico": validacao["data_servico"].isoformat(),
        "paragem_id": validacao["paragem_id"],
        "validado_em": envelope.instante_utc(validacao["validado_em"]),
    }
    return envelope.novo(ORIGEM, BILHETE_VALIDADO, validacao["validado_em"], dados)
