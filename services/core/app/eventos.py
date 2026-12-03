"""Eventos do Core (RF-13, RF-15, RF-16): a origem, os tipos, as routing keys e os dados.

O envelope de docs/convencao-eventos.md e a escrita no outbox estão em app/envelope.py
(partilhado com o Bilhetes); a escrita é chamada em repositorio._depois_de_escrever
(perturbações) e repositorio._depois_de_alterar_rede (rede), e a publicação no RabbitMQ é do
app/relay.py.
"""

from app import envelope
from app.envelope import instante_utc

ORIGEM = "core"
PERTURBACAO_ALTERADA = "PerturbacaoAlterada"
REDE_ALTERADA = "RedeAlterada"

# Routing key de cada tipo de evento: <serviço>.<entidade>.<ação> (a ação vai em dados.acao)
ROUTING_KEYS = {
    PERTURBACAO_ALTERADA: "core.perturbacao.alterada",
    REDE_ALTERADA: "core.rede.alterada",
}

ACOES = ("registada", "alterada", "encerrada")

# RF-15, RF-16: ações do RedeAlterada; as de paragem levam paragem_id, as outras linha_id
ACOES_PARAGEM = ("paragem_criada", "paragem_alterada", "paragem_desativada")
ACOES_LINHA = ("linha_criada", "linha_alterada", "linha_desativada", "sequencia_alterada")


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


def rede_alterada(acao: str, ocorrido_em, *, paragem_id=None, linha_id=None, campos=()) -> dict:
    """RF-15, RF-16: envelope do RedeAlterada para uma escrita da rede pelo staff.

    Lista fixa de dados: a ação, o ID da paragem (ações de paragem) ou da linha (ações de
    linha e da sequência), o outro a null, e os nomes dos campos escritos. Sem nomes nem o sub:
    o consumidor lê o resto pela API pública. `ocorrido_em` é o instante da escrita.
    """
    if acao in ACOES_PARAGEM:
        valido = paragem_id is not None and linha_id is None
    elif acao in ACOES_LINHA:
        valido = linha_id is not None and paragem_id is None
    else:
        raise ValueError(f"Ação desconhecida: {acao}")
    if not valido:
        raise ValueError(f"IDs errados para a ação {acao}")
    dados = {
        "acao": acao,
        "paragem_id": paragem_id,
        "linha_id": linha_id,
        "campos": sorted(campos),
    }
    return envelope.novo(ORIGEM, REDE_ALTERADA, ocorrido_em, dados)
