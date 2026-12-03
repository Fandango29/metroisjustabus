"""Acesso aos dados das subscrições e preferências (RF-52 a RF-54).

Usa o PostgreSQL quando a variável DATABASE_URL está definida (dev e prod). Sem ela, usa
app/dados.py (testes unitários e pipeline). Todas as funções recebem o passageiro_id (o `sub`
do token) e só tocam nas linhas desse passageiro.
"""

import os
from datetime import UTC, datetime

import psycopg
from psycopg.rows import dict_row

from app import dados, subscricoes


class LimiteDeSubscricoes(Exception):
    """RF-52: o passageiro já tem MAX_SUBSCRICOES subscrições (422)."""


class SubscricaoNaoEncontrada(Exception):
    """RF-53: o passageiro não tem uma subscrição com esse ID (404). Também quando é de outro
    passageiro: a resposta não revela que existe."""


def _url_base_dados():
    return os.getenv("DATABASE_URL")


_COLUNAS = "id, tipo, alvo_id, ativa, criada_em"
_SQL_EXISTENTE = (
    f"SELECT {_COLUNAS} FROM subscricoes WHERE passageiro_id = %s AND tipo = %s AND alvo_id = %s"
)
_SQL_CONTAR = "SELECT count(*) AS total FROM subscricoes WHERE passageiro_id = %s"
_SQL_INSERIR = f"""
    INSERT INTO subscricoes (passageiro_id, tipo, alvo_id) VALUES (%s, %s, %s)
    ON CONFLICT (passageiro_id, tipo, alvo_id) DO NOTHING
    RETURNING {_COLUNAS}
"""
_SQL_LISTAR = (
    f"SELECT {_COLUNAS} FROM subscricoes WHERE passageiro_id = %s ORDER BY criada_em DESC, id DESC"
)
_SQL_REMOVER = "DELETE FROM subscricoes WHERE id = %s AND passageiro_id = %s RETURNING id"


def criar_subscricao(passageiro_id: str, tipo: str, alvo_id: str) -> tuple[dict, bool]:
    """RF-52: subscreve. Devolve (subscrição, nova); a mesma (passageiro, tipo, alvo) devolve a
    existente com nova=False, sem duplicar (também com pedidos ao mesmo tempo). Acima de
    MAX_SUBSCRICOES, LimiteDeSubscricoes."""
    url = _url_base_dados()
    if not url:
        with dados.TRINCO:
            for existente in dados.SUBSCRICOES:
                if (existente["passageiro_id"], existente["tipo"], existente["alvo_id"]) == (
                    passageiro_id,
                    tipo,
                    alvo_id,
                ):
                    return existente, False
            if (
                sum(s["passageiro_id"] == passageiro_id for s in dados.SUBSCRICOES)
                >= subscricoes.MAX_SUBSCRICOES
            ):
                raise LimiteDeSubscricoes
            nova = {
                "id": max((s["id"] for s in dados.SUBSCRICOES), default=0) + 1,
                "passageiro_id": passageiro_id,
                "tipo": tipo,
                "alvo_id": alvo_id,
                "ativa": True,
                "criada_em": datetime.now(UTC),
            }
            dados.SUBSCRICOES.append(nova)
            return nova, True
    with psycopg.connect(url, row_factory=dict_row) as ligacao, ligacao.transaction():
        # Serializa os pedidos do mesmo passageiro: o limite conta-se sem corridas
        ligacao.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (passageiro_id,))
        existente = ligacao.execute(_SQL_EXISTENTE, (passageiro_id, tipo, alvo_id)).fetchone()
        if existente:
            return existente, False
        if ligacao.execute(_SQL_CONTAR, (passageiro_id,)).fetchone()["total"] >= (
            subscricoes.MAX_SUBSCRICOES
        ):
            raise LimiteDeSubscricoes
        return ligacao.execute(_SQL_INSERIR, (passageiro_id, tipo, alvo_id)).fetchone(), True


def listar_subscricoes(passageiro_id: str) -> list[dict]:
    """RF-53: as subscrições do passageiro, da mais recente para a mais antiga."""
    url = _url_base_dados()
    if not url:
        with dados.TRINCO:
            proprias = [s for s in dados.SUBSCRICOES if s["passageiro_id"] == passageiro_id]
        return sorted(proprias, key=lambda s: (s["criada_em"], s["id"]), reverse=True)
    with psycopg.connect(url, row_factory=dict_row) as ligacao:
        return ligacao.execute(_SQL_LISTAR, (passageiro_id,)).fetchall()


def remover_subscricao(passageiro_id: str, subscricao_id: int) -> None:
    """RF-53: remove uma subscrição do passageiro; SubscricaoNaoEncontrada se não existir ou
    for de outro."""
    url = _url_base_dados()
    if not url:
        with dados.TRINCO:
            for existente in dados.SUBSCRICOES:
                if existente["id"] == subscricao_id and existente["passageiro_id"] == passageiro_id:
                    dados.SUBSCRICOES.remove(existente)
                    return
        raise SubscricaoNaoEncontrada
    with psycopg.connect(url) as ligacao:
        removida = ligacao.execute(_SQL_REMOVER, (subscricao_id, passageiro_id)).fetchone()
    if removida is None:
        raise SubscricaoNaoEncontrada


def obter_preferencias(passageiro_id: str) -> dict:
    """RF-54: as preferências do passageiro; sem registo, os valores por omissão."""
    url = _url_base_dados()
    if not url:
        with dados.TRINCO:
            guardadas = dados.PREFERENCIAS.get(passageiro_id)
        return dict(guardadas) if guardadas else _por_omissao()
    with psycopg.connect(url, row_factory=dict_row) as ligacao:
        linha = ligacao.execute(
            "SELECT canais, tipos_evento FROM preferencias WHERE passageiro_id = %s",
            (passageiro_id,),
        ).fetchone()
    return linha or _por_omissao()


def guardar_preferencias(passageiro_id: str, canais: list[str], tipos_evento: list[str]) -> dict:
    """RF-54: substitui as preferências do passageiro (cria o registo se ainda não existe)."""
    url = _url_base_dados()
    if not url:
        with dados.TRINCO:
            dados.PREFERENCIAS[passageiro_id] = {
                "canais": list(canais),
                "tipos_evento": list(tipos_evento),
            }
        return {"canais": list(canais), "tipos_evento": list(tipos_evento)}
    with psycopg.connect(url, row_factory=dict_row) as ligacao:
        return ligacao.execute(
            """
            INSERT INTO preferencias (passageiro_id, canais, tipos_evento) VALUES (%s, %s, %s)
            ON CONFLICT (passageiro_id) DO UPDATE
                SET canais = EXCLUDED.canais, tipos_evento = EXCLUDED.tipos_evento,
                    atualizada_em = now()
            RETURNING canais, tipos_evento
            """,
            (passageiro_id, canais, tipos_evento),
        ).fetchone()


def _por_omissao() -> dict:
    return {
        "canais": list(subscricoes.CANAIS_POR_OMISSAO),
        "tipos_evento": list(subscricoes.TIPOS_EVENTO_POR_OMISSAO),
    }
