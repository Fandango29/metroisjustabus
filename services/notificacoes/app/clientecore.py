"""Leituras públicas do Core de que o consumidor precisa (RF-60, #96).

O Core é a fonte do que o evento não traz (que linhas servem uma paragem, que viagens tem uma
linha). Só GET públicos, com o tempo limite de TEMPO_LIMITE_S. Um erro (rede, tempo, 5xx)
lança CoreIndisponivel: o consumidor não confirma a mensagem e ela volta mais tarde. Um 404
significa que o recurso já não existe: lista vazia. Os logs nunca levam o URL.
"""

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
import uuid

from app.observabilidade import CABECALHO

TEMPO_LIMITE_S = 5
_ID = re.compile(r"[A-Za-z0-9_-]{1,20}")


class CoreIndisponivel(Exception):
    """O Core não respondeu como devia (ou não está configurado)."""


def _obter(caminho: str, correlation_id: str | None):
    base = os.getenv("CORE_URL")
    if not base:
        raise CoreIndisponivel("sem CORE_URL")
    pedido = urllib.request.Request(
        base.rstrip("/") + caminho,
        headers={CABECALHO: correlation_id or str(uuid.uuid4()), "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(pedido, timeout=TEMPO_LIMITE_S) as resposta:  # noqa: S310
            return json.loads(resposta.read())
    except urllib.error.HTTPError as erro:
        if erro.code == 404:
            return None
        raise CoreIndisponivel(f"HTTP {erro.code}") from None
    except (OSError, ValueError) as erro:  # rede, tempo limite ou corpo que não é JSON
        raise CoreIndisponivel(type(erro).__name__) from None


def _ids(resposta, campo_lista: str) -> list[str]:
    itens = resposta.get(campo_lista) if isinstance(resposta, dict) else None
    if not isinstance(itens, list):
        raise CoreIndisponivel("resposta inesperada")
    return [i["id"] for i in itens if isinstance(i, dict) and isinstance(i.get("id"), str)]


def linhas_da_paragem(paragem_id: str, correlation_id: str | None = None) -> list[str]:
    """RF-60: as linhas ativas que servem a paragem (GET /paragens/{id}); [] se não existir."""
    if not _ID.fullmatch(paragem_id):
        return []
    resposta = _obter(f"/paragens/{urllib.parse.quote(paragem_id)}", correlation_id)
    return [] if resposta is None else _ids(resposta, "linhas")


def viagens_da_linha(linha_id: str, correlation_id: str | None = None) -> list[str]:
    """RF-60: as viagens da linha no horário de hoje (GET /linhas/{id}/horario); [] se não
    existir."""
    if not _ID.fullmatch(linha_id):
        return []
    resposta = _obter(f"/linhas/{urllib.parse.quote(linha_id)}/horario", correlation_id)
    return [] if resposta is None else _ids(resposta, "viagens")
