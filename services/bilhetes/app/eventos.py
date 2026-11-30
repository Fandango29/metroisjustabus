"""Eventos do Bilhetes (RF-22): a origem, os tipos, as routing keys e os dados de cada evento.

O envelope de docs/convencao-eventos.md e a escrita no outbox estão em app/envelope.py
(partilhado com o Core); a escrita é chamada em repositorio._depois_de_emitir e a publicação no
RabbitMQ é do app/relay.py.

Os dados levam só o necessário (RNF-11, A-19): nunca o código do bilhete (é a credencial que o
validador lê no QR, RF-26), a chave de idempotência nem o passageiro_id (o sub do Keycloak).
"""

from app import envelope

ORIGEM = "bilhetes"
BILHETE_EMITIDO = "BilheteEmitido"

# Routing key de cada tipo de evento: <serviço>.<entidade>.<ação>
ROUTING_KEYS = {BILHETE_EMITIDO: "bilhetes.bilhete.emitido"}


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
