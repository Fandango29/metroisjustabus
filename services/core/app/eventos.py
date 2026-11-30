"""Eventos do Core (RF-13): a origem, os tipos, as routing keys e os dados de cada evento.

O envelope de docs/convencao-eventos.md e a escrita no outbox estão em app/envelope.py
(partilhado com o Bilhetes); a escrita é chamada em repositorio._depois_de_escrever e a
publicação no RabbitMQ é do app/relay.py.
"""

from app import envelope
from app.envelope import instante_utc

ORIGEM = "core"
PERTURBACAO_ALTERADA = "PerturbacaoAlterada"

# Routing key de cada tipo de evento: <serviço>.<entidade>.<ação> (a ação vai em dados.acao)
ROUTING_KEYS = {PERTURBACAO_ALTERADA: "core.perturbacao.alterada"}

ACOES = ("registada", "alterada", "encerrada")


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
    return envelope.novo(ORIGEM, PERTURBACAO_ALTERADA, perturbacao["alterada_em"], dados)
