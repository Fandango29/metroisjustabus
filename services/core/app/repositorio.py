"""Acesso aos dados da rede.

Usa o PostgreSQL quando a variável DATABASE_URL está definida (ambientes dev e prod).
Sem ela, usa os dados de exemplo de app/dados.py (testes unitários e pipeline).
"""

import os
from datetime import date

import psycopg
from psycopg.rows import dict_row

from app import dados


def _url_base_dados():
    return os.getenv("DATABASE_URL")


def obter_linhas():
    url = _url_base_dados()
    if not url:
        # Só id e nome, como no SELECT abaixo
        return [{"id": linha["id"], "nome": linha["nome"]} for linha in dados.LINHAS]
    with psycopg.connect(url, row_factory=dict_row) as ligacao:
        return ligacao.execute("SELECT id, nome FROM linhas ORDER BY id").fetchall()


def obter_paragens(linha_id: str):
    """Devolve as paragens da linha pela ordem do percurso, ou None se a linha não existir."""
    url = _url_base_dados()
    if not url:
        return dados.PARAGENS_POR_LINHA.get(linha_id)
    with psycopg.connect(url, row_factory=dict_row) as ligacao:
        linha = ligacao.execute("SELECT 1 FROM linhas WHERE id = %s", (linha_id,)).fetchone()
        if linha is None:
            return None
        return ligacao.execute(
            """
            SELECT p.id, p.nome, lp.ordem
            FROM linha_paragens lp
            JOIN paragens p ON p.id = lp.paragem_id
            WHERE lp.linha_id = %s
            ORDER BY lp.ordem
            """,
            (linha_id,),
        ).fetchall()


def obter_paragem(paragem_id: str):
    """Devolve a paragem e as linhas ativas que a servem (A-15), ou None se não existir."""
    url = _url_base_dados()
    if not url:
        paragem = next((p for p in dados.PARAGENS if p["id"] == paragem_id), None)
        if paragem is None:
            return None
        linhas = sorted(
            (
                {"id": linha["id"], "nome": linha["nome"]}
                for linha in dados.LINHAS
                if linha["ativa"]
                and any(
                    p["id"] == paragem_id for p in dados.PARAGENS_POR_LINHA.get(linha["id"], [])
                )
            ),
            key=lambda linha: linha["id"],
        )
        return {"id": paragem["id"], "nome": paragem["nome"], "linhas": linhas}
    with psycopg.connect(url, row_factory=dict_row) as ligacao:
        paragem = ligacao.execute(
            "SELECT id, nome FROM paragens WHERE id = %s", (paragem_id,)
        ).fetchone()
        if paragem is None:
            return None
        # DISTINCT: uma linha pode passar mais de uma vez pela mesma paragem
        linhas = ligacao.execute(
            """
            SELECT DISTINCT l.id, l.nome
            FROM linha_paragens lp
            JOIN linhas l ON l.id = lp.linha_id
            WHERE lp.paragem_id = %s AND l.ativa
            ORDER BY l.id
            """,
            (paragem_id,),
        ).fetchall()
        return {"id": paragem["id"], "nome": paragem["nome"], "linhas": linhas}


def _tipo_dia_da_semana(data: date) -> str:
    """Tipo de dia pelo dia da semana, sem contar com o calendário de exceções (A-07)."""
    dia = data.weekday()  # 0 = segunda-feira
    if dia < 5:
        return "util"
    if dia == 5:
        return "sabado"
    return "domingo_feriado"


def _tipo_dia_memoria(data: date) -> str:
    """ID do tipo de dia da data: o do calendário de exceções ou o do dia da semana (A-07)."""
    return dados.CALENDARIO_EXCECOES.get(data, _tipo_dia_da_semana(data))


def _tipo_dia_bd(ligacao, data: date):
    """Tipo de dia (id e nome) da data, lido da base de dados com a mesma regra (A-07)."""
    return ligacao.execute(
        """
        SELECT id, nome
        FROM tipos_dia
        WHERE id = COALESCE(
            (SELECT tipo_dia_id FROM calendario_excecoes WHERE data = %s), %s
        )
        """,
        (data, _tipo_dia_da_semana(data)),
    ).fetchone()


def _hora(minutos: int) -> str:
    """Minutos desde o início do dia de serviço em HH:MM; depois da meia-noite dá 24:30 (A-17)."""
    return f"{minutos // 60:02d}:{minutos % 60:02d}"


def _viagem_publica(viagem_id, partida_min, passagens):
    return {"id": viagem_id, "partida": _hora(partida_min), "passagens": passagens}


def obter_horario(linha_id: str, data: date):
    """Devolve o tipo de dia aplicado e as viagens ativas da linha nessa data de serviço.

    As viagens vêm pela hora de partida e as passagens pela ordem da linha. Devolve None se a
    linha não existir ou estiver inativa (A-15).
    """
    url = _url_base_dados()
    if not url:
        linha = next((li for li in dados.LINHAS if li["id"] == linha_id), None)
        if linha is None or not linha["ativa"]:
            return None
        tipo_id = _tipo_dia_memoria(data)
        tipo_dia = next(t for t in dados.TIPOS_DIA if t["id"] == tipo_id)
        nomes = {p["id"]: p["nome"] for p in dados.PARAGENS}
        viagens = sorted(
            (
                v
                for v in dados.VIAGENS
                if v["linha_id"] == linha_id and v["tipo_dia_id"] == tipo_id and v["ativa"]
            ),
            key=lambda v: (v["partida_min"], v["id"]),
        )
        return {
            "tipo_dia": {"id": tipo_dia["id"], "nome": tipo_dia["nome"]},
            "viagens": [
                _viagem_publica(
                    v["id"],
                    v["partida_min"],
                    [
                        {
                            "paragem_id": h["paragem_id"],
                            "nome": nomes[h["paragem_id"]],
                            "hora_prevista": _hora(h["minutos"]),
                        }
                        for h in sorted(v["horas"], key=lambda h: h["ordem"])
                    ],
                )
                for v in viagens
            ],
        }
    with psycopg.connect(url, row_factory=dict_row) as ligacao:
        linha = ligacao.execute("SELECT ativa FROM linhas WHERE id = %s", (linha_id,)).fetchone()
        if linha is None or not linha["ativa"]:
            return None
        tipo_dia = _tipo_dia_bd(ligacao, data)
        linhas = ligacao.execute(
            """
            SELECT v.id, v.partida_min, vh.minutos, p.id AS paragem_id, p.nome
            FROM viagens v
            JOIN viagem_horas vh ON vh.viagem_id = v.id
            JOIN linha_paragens lp ON lp.linha_id = vh.linha_id AND lp.ordem = vh.ordem
            JOIN paragens p ON p.id = lp.paragem_id
            WHERE v.linha_id = %s AND v.tipo_dia_id = %s AND v.ativa
            ORDER BY v.partida_min, v.id, vh.ordem
            """,
            (linha_id, tipo_dia["id"]),
        ).fetchall()
    viagens = []
    for registo in linhas:
        if not viagens or viagens[-1]["id"] != registo["id"]:
            viagens.append(_viagem_publica(registo["id"], registo["partida_min"], []))
        viagens[-1]["passagens"].append(
            {
                "paragem_id": registo["paragem_id"],
                "nome": registo["nome"],
                "hora_prevista": _hora(registo["minutos"]),
            }
        )
    return {"tipo_dia": tipo_dia, "viagens": viagens}
