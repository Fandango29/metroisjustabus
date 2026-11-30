"""Eventos do Core, com o envelope de docs/convencao-eventos.md (RF-13).

Só constrói os eventos: a escrita no outbox está em repositorio._depois_de_escrever e a
publicação no RabbitMQ em app/relay.py.
"""

import uuid
from datetime import UTC, datetime

from app.observabilidade import obter_correlation_id

EXCHANGE = "metro.eventos"
ORIGEM = "core"
VERSAO = 1
PERTURBACAO_ALTERADA = "PerturbacaoAlterada"

# Routing key de cada tipo de evento: <serviço>.<entidade>.<ação> (a ação vai em dados.acao)
ROUTING_KEYS = {PERTURBACAO_ALTERADA: "core.perturbacao.alterada"}

ACOES = ("registada", "alterada", "encerrada")


def instante_utc(valor: datetime | None) -> str | None:
    """Instante em UTC no formato ISO 8601 com Z (o da convenção), ou None."""
    if valor is None:
        return None
    return valor.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _envelope(tipo: str, ocorrido_em: datetime, dados: dict) -> dict:
    # Fora de um pedido (não há X-Correlation-ID), um novo: o evento nunca vai sem ele
    correlation_id = obter_correlation_id() or str(uuid.uuid4())
    return {
        "id_evento": str(uuid.uuid4()),
        "tipo": tipo,
        "versao": VERSAO,
        "ocorrido_em": instante_utc(ocorrido_em),
        "origem": ORIGEM,
        "correlation_id": correlation_id,
        "dados": dados,
    }


def perturbacao_alterada(acao: str, perturbacao) -> dict:
    """RF-13: envelope do PerturbacaoAlterada para uma escrita da perturbação.

    `ocorrido_em` é o alterada_em da perturbação (o instante da escrita), para o consumidor
    descartar versões antigas da mesma perturbação.
    """
    if acao not in ACOES:
        raise ValueError(f"Ação desconhecida: {acao}")
    dados = {
        "perturbacao_id": perturbacao["id"],
        "acao": acao,
        "tipo": perturbacao["tipo"],
        "ambito": perturbacao["ambito"],
        "elemento_id": perturbacao["elemento_id"],
        "descricao": perturbacao["descricao"],
        "inicio": instante_utc(perturbacao["inicio"]),
        "fim_previsto": instante_utc(perturbacao["fim_previsto"]),
        "encerrada_em": instante_utc(perturbacao["encerrada_em"]),
        "atraso_minutos": perturbacao["atraso_min"],
        "paragens_nao_servidas": sorted(perturbacao["paragens_nao_servidas"]),
    }
    return _envelope(PERTURBACAO_ALTERADA, perturbacao["alterada_em"], dados)
