"""Envelope dos eventos e escrita no outbox (docs/convencao-eventos.md; RNF-04).

Cópia igual no Core e no Bilhetes (o build de cada serviço só vê a sua pasta), verificada pelo
scripts/verificar-copias.sh: quem a alterar altera as duas. O que é de cada serviço (a origem,
os tipos de evento, as routing keys e os dados) está no app/eventos.py de cada um. A publicação
no RabbitMQ é do app/relay.py.
"""

import uuid
from datetime import UTC, datetime

from psycopg.types.json import Jsonb

from app import dados
from app.observabilidade import obter_correlation_id

EXCHANGE = "metro.eventos"
VERSAO = 1

_SQL_OUTBOX = "INSERT INTO outbox (evento_id, tipo, conteudo) VALUES (%s, %s, %s)"


def instante_utc(valor: datetime | None) -> str | None:
    """Instante em UTC no formato ISO 8601 com Z (o da convenção), ou None."""
    if valor is None:
        return None
    return valor.astimezone(UTC).isoformat().replace("+00:00", "Z")


def novo(origem: str, tipo: str, ocorrido_em: datetime, dados_evento: dict) -> dict:
    """O envelope da convenção, com um id_evento novo e o correlation_id do pedido."""
    # Fora de um pedido (não há X-Correlation-ID), um novo: o evento nunca vai sem ele
    correlation_id = obter_correlation_id() or str(uuid.uuid4())
    return {
        "id_evento": str(uuid.uuid4()),
        "tipo": tipo,
        "versao": VERSAO,
        "ocorrido_em": instante_utc(ocorrido_em),
        "origem": origem,
        "correlation_id": correlation_id,
        "dados": dados_evento,
    }


def escrever_no_outbox(ligacao, evento: dict) -> None:
    """Escreve o evento no outbox, na transação de `ligacao` (None: dados.OUTBOX, em memória).

    Chamado dentro da transação da escrita que origina o evento, antes do commit: se ela
    falhar, não fica nem a escrita nem o evento. O id_evento é também o evento_id da linha.
    """
    if ligacao is None:
        dados.OUTBOX.append(
            {
                "evento_id": evento["id_evento"],
                "tipo": evento["tipo"],
                "conteudo": evento,
                "publicado_em": None,
            }
        )
        return
    ligacao.execute(_SQL_OUTBOX, (evento["id_evento"], evento["tipo"], Jsonb(evento)))
