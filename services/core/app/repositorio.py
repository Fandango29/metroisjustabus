"""Acesso aos dados da rede.

Usa o PostgreSQL quando a variável DATABASE_URL está definida (ambientes dev e prod).
Sem ela, usa os dados de exemplo de app/dados.py (testes unitários e pipeline).
"""

import logging
import os
import threading
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import psycopg
from psycopg.rows import dict_row

from app import dados, envelope, eventos, pesquisa

logger = logging.getLogger(__name__)

# Fuso da rede: as horas dos horários são horas de Lisboa (A-17)
FUSO = ZoneInfo("Europe/Lisbon")

# Estado da viagem por tipo de perturbação, da maior para a menor prioridade (RF-08).
# As do tipo "outro" não mudam o estado.
_ESTADOS = {"cancelamento": "cancelada", "desvio": "desviada", "atraso": "atrasada"}


class DadosInvalidos(Exception):
    """RF-10, RF-11: pedido com dados inválidos (422); a mensagem não repete os valores."""

    def __init__(self, mensagem: str):
        super().__init__(mensagem)
        self.mensagem = mensagem


class PerturbacaoNaoEncontrada(Exception):
    """RF-11: não há perturbação com esse ID (404)."""


class PerturbacaoEncerrada(Exception):
    """RF-11: a perturbação já está encerrada e não se altera (409)."""


class RecursoNaoEncontrado(Exception):
    """RF-15, RF-16: a paragem ou a linha não existe (404); a mensagem não repete o ID."""

    def __init__(self, mensagem: str):
        super().__init__(mensagem)
        self.mensagem = mensagem


class Conflito(Exception):
    """RF-15, RF-16: a escrita choca com o estado da rede (409), p. ex. um ID que já existe."""

    def __init__(self, mensagem: str):
        super().__init__(mensagem)
        self.mensagem = mensagem


def _url_base_dados():
    return os.getenv("DATABASE_URL")


def obter_linhas(q: str | None = None):
    """RF-01: as linhas pelo ID; RF-07: com q, só as que têm q no nome (pesquisa.contem)."""
    url = _url_base_dados()
    if not url:
        # Só id e nome, como no SELECT abaixo
        return sorted(
            (
                {"id": linha["id"], "nome": linha["nome"]}
                for linha in dados.LINHAS
                if q is None or pesquisa.contem(linha["nome"], q)
            ),
            key=lambda linha: linha["id"],
        )
    sql, parametros = "SELECT id, nome FROM linhas", ()
    if q is not None:
        sql += " WHERE " + pesquisa.SQL_NOME_CONTEM.format(coluna="nome")
        parametros = pesquisa.parametros_sql(q)
    with psycopg.connect(url, row_factory=dict_row) as ligacao:
        return ligacao.execute(sql + " ORDER BY id", parametros).fetchall()


def obter_paragens_publicas(q: str | None = None):
    """RF-07: as paragens ativas (A-15) pelo ID, {id, nome}; com q, só as que têm q no nome."""
    url = _url_base_dados()
    if not url:
        return sorted(
            (
                {"id": paragem["id"], "nome": paragem["nome"]}
                for paragem in dados.PARAGENS
                if paragem["ativa"] and (q is None or pesquisa.contem(paragem["nome"], q))
            ),
            key=lambda paragem: paragem["id"],
        )
    sql, parametros = "SELECT id, nome FROM paragens WHERE ativa", ()
    if q is not None:
        sql += " AND " + pesquisa.SQL_NOME_CONTEM.format(coluna="nome")
        parametros = pesquisa.parametros_sql(q)
    with psycopg.connect(url, row_factory=dict_row) as ligacao:
        return ligacao.execute(sql + " ORDER BY id", parametros).fetchall()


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


def _instante(data_servico: date, minutos: int) -> datetime:
    """Minutos desde o início do dia de serviço como data e hora de Lisboa (A-17).

    A soma é feita na hora do relógio e só depois se põe o fuso, para o desvio (+00:00 ou
    +01:00) ser o dessa hora: 24:40 de sexta-feira dá sábado às 00:40.
    """
    return (datetime.combine(data_servico, time()) + timedelta(minutes=minutos)).replace(
        tzinfo=FUSO
    )


def _passagem(paragem_id: str, nome: str, minutos: int):
    """Passagem planeada de uma viagem numa paragem, com a hora do dia de serviço (A-17)."""
    return {"paragem_id": paragem_id, "nome": nome, "hora_prevista": _hora(minutos)}


def _passagem_publica(passagem):
    """Passagem depois das perturbações; só as não servidas levam servida: False (RF-08)."""
    publica = _passagem(passagem["paragem_id"], passagem["nome"], passagem["minutos"])
    if not passagem.get("servida", True):
        publica["servida"] = False
    return publica


def _viagem_publica(viagem_id, linha_id, dia_servico, partida_min, passagens, perturbacoes):
    """Viagem do horário (RF-04) com a regra única do RF-08 aplicada.

    Cada passagem planeada é {paragem_id, nome, minutos}, pela ordem. A partida é a planeada;
    as horas das passagens vêm com o atraso e as não servidas com servida: False.
    """
    estado, atraso, nao_servidas = _efeito(
        perturbacoes,
        viagem_id,
        linha_id,
        [p["paragem_id"] for p in passagens],
        _instante(dia_servico, partida_min),
    )
    viagem = {"id": viagem_id, "partida": _hora(partida_min), "estado": estado}
    if atraso:
        viagem["atraso_minutos"] = atraso
    viagem["passagens"] = [
        _passagem_publica(p) for p in _aplicar_efeito(passagens, atraso, nao_servidas)
    ]
    return viagem


def _janela(primeiro: date, ultimo: date):
    """Partidas possíveis dos dias de serviço de primeiro a ultimo, para a leitura das
    perturbações: do início do primeiro ao fim do último (horas até 48:00, A-17)."""
    return _instante(primeiro, 0), _instante(ultimo, 48 * 60)


def obter_horario(linha_id: str, data: date):
    """Devolve o tipo de dia aplicado e as viagens ativas da linha nessa data de serviço.

    As viagens vêm pela hora de partida e as passagens pela ordem da linha, com o estado e as
    horas segundo as perturbações (RF-08), lidas uma vez. Devolve None se a linha não existir
    ou estiver inativa (A-15).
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
        perturbacoes = _ler_perturbacoes(*_janela(data, data))
        return {
            "tipo_dia": {"id": tipo_dia["id"], "nome": tipo_dia["nome"]},
            "viagens": [
                _viagem_publica(
                    v["id"],
                    linha_id,
                    data,
                    v["partida_min"],
                    [
                        {
                            "paragem_id": h["paragem_id"],
                            "nome": nomes[h["paragem_id"]],
                            "minutos": h["minutos"],
                        }
                        for h in sorted(v["horas"], key=lambda h: h["ordem"])
                    ],
                    perturbacoes,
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
        perturbacoes = _ler_perturbacoes(*_janela(data, data), ligacao)
    # Agrupa as linhas da consulta por viagem, mantendo a ordem (partida, id, ordem)
    planeadas = {}
    for registo in linhas:
        viagem = planeadas.setdefault(registo["id"], (registo["partida_min"], []))
        viagem[1].append(
            {
                "paragem_id": registo["paragem_id"],
                "nome": registo["nome"],
                "minutos": registo["minutos"],
            }
        )
    viagens = [
        _viagem_publica(viagem_id, linha_id, data, partida_min, passagens, perturbacoes)
        for viagem_id, (partida_min, passagens) in planeadas.items()
    ]
    return {"tipo_dia": tipo_dia, "viagens": viagens}


def _fim_efetivo(perturbacao):
    """Fim da vigência: o menor entre o fim previsto e o encerramento, ou None se não tiver."""
    fins = [f for f in (perturbacao["fim_previsto"], perturbacao["encerrada_em"]) if f is not None]
    return min(fins, default=None)


def _termina_depois(perturbacao, instante: datetime) -> bool:
    """A vigência ainda não acabou no instante: instante < fim efetivo (ou não tem fim).

    É a regra de vigência única (RF-08, RF-12); _SQL_TERMINA_DEPOIS é a mesma regra em SQL.
    """
    fim = _fim_efetivo(perturbacao)
    return fim is None or fim > instante


def _pode_estar_ativa(perturbacao, desde: datetime, ate: datetime) -> bool:
    """A perturbação muda o estado e a vigência toca no intervalo [desde, ate]."""
    return (
        perturbacao["tipo"] in _ESTADOS
        and perturbacao["inicio"] <= ate
        and _termina_depois(perturbacao, desde)
    )


# A regra de _termina_depois em SQL, sobre a tabela perturbacoes com o alias p: um só %s
_SQL_TERMINA_DEPOIS = (
    "(LEAST(p.fim_previsto, p.encerrada_em) IS NULL"
    " OR LEAST(p.fim_previsto, p.encerrada_em) > %s)"
)

# Paragens não servidas de cada perturbação, agregadas na mesma consulta (sem N+1)
_SQL_AGREGAR_PARAGENS = """
           COALESCE(
               array_agg(n.paragem_id ORDER BY n.paragem_id)
                   FILTER (WHERE n.paragem_id IS NOT NULL),
               '{}'
           ) AS paragens_nao_servidas
    FROM perturbacoes p
    LEFT JOIN perturbacao_paragens_nao_servidas n ON n.perturbacao_id = p.id
"""

_SQL_PERTURBACOES = (
    """
    SELECT p.id, p.tipo, p.ambito, p.elemento_id, p.inicio, p.fim_previsto, p.encerrada_em,
           p.atraso_min,"""
    + _SQL_AGREGAR_PARAGENS
    + """    WHERE p.tipo = ANY(%s)
      AND p.inicio <= %s
      AND """
    + _SQL_TERMINA_DEPOIS
    + """
    GROUP BY p.id
    ORDER BY p.id
"""
)


def _ler_perturbacoes(desde: datetime, ate: datetime, ligacao=None):
    """RF-08: perturbações que podem afetar viagens com partida entre desde e ate.

    É lida uma vez por pedido e passada à regra (_efeito), que decide viagem a viagem. Usa a
    ligação já aberta, se a houver; sem base de dados, usa dados.PERTURBACOES.
    """
    url = _url_base_dados()
    if not url:
        perturbacoes = [p for p in dados.PERTURBACOES if _pode_estar_ativa(p, desde, ate)]
    elif ligacao is None:
        with psycopg.connect(url, row_factory=dict_row) as nova:
            perturbacoes = nova.execute(_SQL_PERTURBACOES, (list(_ESTADOS), ate, desde)).fetchall()
    else:
        perturbacoes = ligacao.execute(_SQL_PERTURBACOES, (list(_ESTADOS), ate, desde)).fetchall()
    logger.info(
        "perturbações lidas",
        extra={"dados": {"perturbacoes": [p["id"] for p in perturbacoes]}},
    )
    return perturbacoes


def situacao(perturbacao, agora: datetime) -> str | None:
    """RF-12: "ativa" (início <= agora < fim efetivo), "planeada" (começa depois de agora) ou
    None (encerrada ou já terminou), com a regra de vigência do RF-08 (_termina_depois).

    Uma encerrada nunca conta, mesmo que o agora seja anterior ao encerramento.
    """
    if perturbacao["encerrada_em"] is not None or not _termina_depois(perturbacao, agora):
        return None
    return "ativa" if perturbacao["inicio"] <= agora else "planeada"


# RF-12: consulta pública. Os fragmentos são texto constante; os valores vão sempre em %s.
_SQL_PERTURBACOES_PUBLICAS = (
    """
    SELECT p.id, p.tipo, p.ambito, p.elemento_id, p.descricao, p.inicio, p.fim_previsto,
           p.encerrada_em, p.atraso_min,"""
    + _SQL_AGREGAR_PARAGENS
    + """    WHERE p.encerrada_em IS NULL
      AND """
    + _SQL_TERMINA_DEPOIS
)
# A linha tem de existir (senão a lista fica vazia, mesmo com periodo); depois, a linha, as
# suas paragens, as suas viagens e a rede inteira (periodo): 4 parâmetros
_SQL_FILTRO_LINHA = """
      AND EXISTS (SELECT 1 FROM linhas l WHERE l.id = %s)
      AND (p.ambito = 'periodo'
           OR (p.ambito = 'linha' AND p.elemento_id = %s)
           OR (p.ambito = 'paragem' AND p.elemento_id IN
                   (SELECT lp.paragem_id FROM linha_paragens lp WHERE lp.linha_id = %s))
           OR (p.ambito = 'viagem' AND p.elemento_id IN
                   (SELECT v.id FROM viagens v WHERE v.linha_id = %s)))"""
# A paragem tem de existir; depois, a paragem, as linhas que a servem, as viagens que lá
# passam e o periodo: 4 parâmetros
_SQL_FILTRO_PARAGEM = """
      AND EXISTS (SELECT 1 FROM paragens pa WHERE pa.id = %s)
      AND (p.ambito = 'periodo'
           OR (p.ambito = 'paragem' AND p.elemento_id = %s)
           OR (p.ambito = 'linha' AND p.elemento_id IN
                   (SELECT lp.linha_id FROM linha_paragens lp WHERE lp.paragem_id = %s))
           OR (p.ambito = 'viagem' AND p.elemento_id IN
                   (SELECT vh.viagem_id
                    FROM viagem_horas vh
                    JOIN linha_paragens lp ON lp.linha_id = vh.linha_id AND lp.ordem = vh.ordem
                    WHERE lp.paragem_id = %s)))"""


def _elementos_da_linha(linha_id: str):
    """Em memória: (paragens, viagens) da linha, para o filtro por linha."""
    paragens = {p["id"] for p in dados.PARAGENS_POR_LINHA.get(linha_id, [])}
    viagens = {v["id"] for v in dados.VIAGENS if v["linha_id"] == linha_id}
    return paragens, viagens


def _elementos_da_paragem(paragem_id: str):
    """Em memória: (linhas, viagens) que passam na paragem, para o filtro por paragem."""
    linhas = {
        linha_id
        for linha_id, paragens in dados.PARAGENS_POR_LINHA.items()
        if any(p["id"] == paragem_id for p in paragens)
    }
    viagens = {
        v["id"] for v in dados.VIAGENS if any(h["paragem_id"] == paragem_id for h in v["horas"])
    }
    return linhas, viagens


def _no_filtro(perturbacao, ambito_proprio: str, elemento_id: str, outros) -> bool:
    """O âmbito da perturbação está dentro do filtro: a rede inteira, o próprio elemento ou
    um elemento relacionado (outros: {âmbito: IDs})."""
    ambito = perturbacao["ambito"]
    if ambito == "periodo":
        return True
    if ambito == ambito_proprio:
        return perturbacao["elemento_id"] == elemento_id
    return perturbacao["elemento_id"] in outros.get(ambito, set())


def _filtrar_em_memoria(linha: str | None, paragem: str | None):
    """Mesma regra da consulta SQL: um filtro com um ID que não existe dá lista vazia."""
    if linha is not None and not any(li["id"] == linha for li in dados.LINHAS):
        return []
    if paragem is not None and not any(p["id"] == paragem for p in dados.PARAGENS):
        return []
    perturbacoes = list(dados.PERTURBACOES)
    if linha is not None:
        paragens, viagens = _elementos_da_linha(linha)
        relacionados = {"paragem": paragens, "viagem": viagens}
        perturbacoes = [p for p in perturbacoes if _no_filtro(p, "linha", linha, relacionados)]
    if paragem is not None:
        linhas, viagens = _elementos_da_paragem(paragem)
        relacionados = {"linha": linhas, "viagem": viagens}
        perturbacoes = [
            p for p in perturbacoes if _no_filtro(p, "paragem", paragem, relacionados)
        ]
    return perturbacoes


def obter_perturbacoes_publicas(
    agora: datetime, linha: str | None = None, paragem: str | None = None
):
    """RF-12: perturbações ativas e planeadas em agora, com os filtros dados.

    Devolve [(perturbação, "ativa" | "planeada")] por início e depois id. A linha inclui as
    suas paragens e viagens; a paragem inclui as linhas que a servem e as viagens que lá
    passam; o periodo (rede inteira) entra sempre, desde que a linha ou a paragem do filtro
    exista: um ID inexistente dá lista vazia. Com os dois filtros, tem de cumprir ambos.
    Na base de dados é uma só consulta; a decisão final é sempre a de situacao().
    """
    url = _url_base_dados()
    if not url:
        candidatas = _filtrar_em_memoria(linha, paragem)
    else:
        sql, parametros = _SQL_PERTURBACOES_PUBLICAS, [agora]
        if linha is not None:
            sql += _SQL_FILTRO_LINHA
            parametros += [linha] * 4
        if paragem is not None:
            sql += _SQL_FILTRO_PARAGEM
            parametros += [paragem] * 4
        sql += "\n    GROUP BY p.id"
        with psycopg.connect(url, row_factory=dict_row) as ligacao:
            candidatas = ligacao.execute(sql, tuple(parametros)).fetchall()
    resultado = [(p, situacao(p, agora)) for p in candidatas]
    return sorted(
        ((p, estado) for p, estado in resultado if estado is not None),
        key=lambda par: (par[0]["inicio"], par[0]["id"]),
    )


# RF-14: as perturbações passadas são o complemento das do RF-12 (situacao() é None): as
# encerradas e as que, sem encerramento, já passaram o fim previsto. 1 parâmetro (agora)
_SQL_HISTORICO = (
    """
    SELECT p.id, p.tipo, p.ambito, p.elemento_id, p.descricao, p.inicio, p.fim_previsto,
           p.encerrada_em, p.atraso_min,"""
    + _SQL_AGREGAR_PARAGENS
    + """    WHERE NOT (p.encerrada_em IS NULL
               AND """
    + _SQL_TERMINA_DEPOIS
    + ")"
)
# Mais recentes primeiro (pelo fim efetivo, nunca NULL aqui) e depois o ID; 2 parâmetros
_SQL_HISTORICO_ORDEM = """
    GROUP BY p.id
    ORDER BY LEAST(p.fim_previsto, p.encerrada_em) DESC, p.id DESC
    LIMIT %s OFFSET %s"""


def listar_historico_perturbacoes(
    agora: datetime, linha: str | None, limite: int, pagina: int
) -> tuple[list[dict], bool]:
    """RF-14: as perturbações passadas em agora, das mais recentes para as mais antigas.

    Passadas = situacao(p, agora) is None (encerradas ou com o fim previsto já passado). O
    filtro por linha é o do RF-12 (a linha, as suas paragens e viagens e o periodo; uma linha
    inexistente dá lista vazia). Lê limite + 1 para saber se há página seguinte, sem COUNT.
    Devolve (perturbações da página, tem_seguinte).
    """
    inicio = (pagina - 1) * limite
    url = _url_base_dados()
    if not url:
        passadas = sorted(
            (p for p in _filtrar_em_memoria(linha, None) if situacao(p, agora) is None),
            key=lambda p: (_fim_efetivo(p), p["id"]),
            reverse=True,
        )
        lidas = passadas[inicio : inicio + limite + 1]
    else:
        sql, parametros = _SQL_HISTORICO, [agora]
        if linha is not None:
            sql += _SQL_FILTRO_LINHA
            parametros += [linha] * 4
        sql += _SQL_HISTORICO_ORDEM
        parametros += [limite + 1, inicio]
        with psycopg.connect(url, row_factory=dict_row) as ligacao:
            lidas = ligacao.execute(sql, tuple(parametros)).fetchall()
    return lidas[:limite], len(lidas) > limite


def _afeta(perturbacao, viagem_id: str, linha_id: str, paragens) -> bool:
    """O âmbito da perturbação inclui a viagem: ela, a sua linha, uma paragem do seu percurso
    ou a rede inteira (período)."""
    ambito = perturbacao["ambito"]
    if ambito == "periodo":
        return True
    if ambito == "viagem":
        return perturbacao["elemento_id"] == viagem_id
    if ambito == "linha":
        return perturbacao["elemento_id"] == linha_id
    return perturbacao["elemento_id"] in paragens


def _efeito(perturbacoes, viagem_id: str, linha_id: str, paragens, partida: datetime):
    """RF-08: a regra única de como as perturbações afetam uma viagem (RF-04, RF-05 e RF-06).

    Conta uma perturbação se o âmbito incluir a viagem e se estiver em vigor na partida
    planeada (hora de Lisboa, A-17): início <= partida < fim efetivo (_fim_efetivo). O estado
    segue a prioridade cancelada > desviada > atrasada; os efeitos somam-se: o atraso é o
    maior dos atrasos e as paragens não servidas são a união das dos desvios (A-08). Uma
    viagem cancelada não se realiza: não tem atraso nem paragens não servidas (as horas
    ficam as planeadas e nenhuma passagem leva servida: false).
    Devolve (estado, atraso em minutos, paragens não servidas).
    """
    aplicaveis = [
        p
        for p in perturbacoes
        # Com desde = ate = partida: início <= partida < fim efetivo
        if _pode_estar_ativa(p, partida, partida) and _afeta(p, viagem_id, linha_id, paragens)
    ]
    tipos = {p["tipo"] for p in aplicaveis}
    estado = next((_ESTADOS[tipo] for tipo in _ESTADOS if tipo in tipos), "normal")
    if estado == "cancelada":
        return estado, 0, set()
    atraso = max((p["atraso_min"] for p in aplicaveis if p["tipo"] == "atraso"), default=0)
    nao_servidas = {
        paragem_id
        for p in aplicaveis
        if p["tipo"] == "desvio"
        for paragem_id in p["paragens_nao_servidas"]
    }
    return estado, atraso, nao_servidas


def _aplicar_efeito(passagens, atraso: int, nao_servidas):
    """Soma o atraso aos minutos de cada passagem e marca as não servidas (servida: False)."""
    return [
        {
            **p,
            "minutos": p["minutos"] + atraso,
            **({"servida": False} if p["paragem_id"] in nao_servidas else {}),
        }
        for p in passagens
    ]


def _aplicar_perturbacoes(candidatas, perturbacoes, paragem_id: str):
    """RF-08: passagens do RF-05 na paragem, com a regra única (_efeito) aplicada.

    Cada candidata é (dia de serviço, viagem_id, linha_id, partida_min, paragens do percurso,
    minutos na paragem). O estado é o da viagem ("prevista" quando normal); as canceladas
    continuam a aparecer. A hora já vem com o atraso, e corre antes do filtro pela hora, para
    uma viagem atrasada ainda aparecer depois da hora planeada.
    """
    passagens = []
    for dia_servico, viagem_id, linha_id, partida_min, paragens, minutos in candidatas:
        estado, atraso, nao_servidas = _efeito(
            perturbacoes, viagem_id, linha_id, paragens, _instante(dia_servico, partida_min)
        )
        [efetiva] = _aplicar_efeito(
            [{"paragem_id": paragem_id, "minutos": minutos}], atraso, nao_servidas
        )
        passagem = {
            "viagem_id": viagem_id,
            "linha_id": linha_id,
            "hora": _instante(dia_servico, efetiva["minutos"]),
            # Dia de serviço da viagem, para consultar o RF-06: a passagem das 00:40 de sábado
            # pertence à viagem das 24:40 de sexta (A-17)
            "data_servico": dia_servico.isoformat(),
            "estado": "prevista" if estado == "normal" else estado,
        }
        if atraso:
            passagem["atraso_minutos"] = atraso
        if "servida" in efetiva:
            passagem["servida"] = efetiva["servida"]
        passagens.append(passagem)
    return passagens


def _estado_viagem(viagem_id: str, dia_servico: date, passagens):
    """RF-08: estado de uma viagem num dia de serviço e as suas passagens (RF-06).

    Cada passagem traz paragem_id, nome, minutos desde o início do dia de serviço e linha_id,
    pela ordem; os minutos da primeira são a partida planeada. Lê as perturbações uma vez e
    aplica a regra única (_efeito): horas somadas com o atraso e paragens não servidas
    marcadas. Devolve (estado, passagens).
    """
    partida = _instante(dia_servico, passagens[0]["minutos"])
    perturbacoes = _ler_perturbacoes(partida, partida)
    estado, atraso, nao_servidas = _efeito(
        perturbacoes,
        viagem_id,
        passagens[0]["linha_id"],
        [p["paragem_id"] for p in passagens],
        partida,
    )
    return estado, _aplicar_efeito(passagens, atraso, nao_servidas)


class ViagemNaoCircula(Exception):
    """A viagem existe e está ativa, mas o tipo de dia da data não é o dela (A-07)."""

    def __init__(self, tipo_dia):
        super().__init__(tipo_dia["id"])
        self.tipo_dia = tipo_dia


def _detalhe_viagem(viagem_id, linha_id, dia_servico, partida_min, passagens):
    """Detalhe público da viagem; cada passagem é (paragem_id, nome, minutos) pela ordem.

    A partida é a planeada; as horas das passagens já vêm com o atraso (RF-08).
    """
    planeadas = [
        {"paragem_id": p, "nome": n, "minutos": m, "linha_id": linha_id} for p, n, m in passagens
    ]
    estado, efetivas = _estado_viagem(viagem_id, dia_servico, planeadas)
    detalhe = {
        "id": viagem_id,
        "linha_id": linha_id,
        "partida": _hora(partida_min),
        "estado": estado,
    }
    atraso = efetivas[0]["minutos"] - planeadas[0]["minutos"]
    if atraso:
        detalhe["atraso_minutos"] = atraso
    detalhe["passagens"] = [_passagem_publica(p) for p in efetivas]
    return detalhe


def obter_viagem(viagem_id: str, data: date):
    """Detalhe e estado da viagem no dia de serviço da data (A-17).

    Devolve None se a viagem não existir, estiver inativa ou for de uma linha inativa (A-15).
    Se o tipo de dia da data não for o da viagem (A-07), lança ViagemNaoCircula.
    """
    url = _url_base_dados()
    if not url:
        viagem = next((v for v in dados.VIAGENS if v["id"] == viagem_id), None)
        ativas = {linha["id"] for linha in dados.LINHAS if linha["ativa"]}
        if viagem is None or not viagem["ativa"] or viagem["linha_id"] not in ativas:
            return None
        if _tipo_dia_memoria(data) != viagem["tipo_dia_id"]:
            raise ViagemNaoCircula(
                next(t for t in dados.TIPOS_DIA if t["id"] == viagem["tipo_dia_id"])
            )
        nomes = {p["id"]: p["nome"] for p in dados.PARAGENS}
        passagens = [
            (h["paragem_id"], nomes[h["paragem_id"]], h["minutos"])
            for h in sorted(viagem["horas"], key=lambda h: h["ordem"])
        ]
        return _detalhe_viagem(
            viagem_id, viagem["linha_id"], data, viagem["partida_min"], passagens
        )
    with psycopg.connect(url, row_factory=dict_row) as ligacao:
        viagem = ligacao.execute(
            """
            SELECT v.linha_id, v.partida_min, t.id AS tipo_dia_id, t.nome AS tipo_dia_nome
            FROM viagens v
            JOIN linhas l ON l.id = v.linha_id
            JOIN tipos_dia t ON t.id = v.tipo_dia_id
            WHERE v.id = %s AND v.ativa AND l.ativa
            """,
            (viagem_id,),
        ).fetchone()
        if viagem is None:
            return None
        if _tipo_dia_bd(ligacao, data)["id"] != viagem["tipo_dia_id"]:
            raise ViagemNaoCircula({"id": viagem["tipo_dia_id"], "nome": viagem["tipo_dia_nome"]})
        registos = ligacao.execute(
            """
            SELECT p.id, p.nome, vh.minutos
            FROM viagem_horas vh
            JOIN linha_paragens lp ON lp.linha_id = vh.linha_id AND lp.ordem = vh.ordem
            JOIN paragens p ON p.id = lp.paragem_id
            WHERE vh.viagem_id = %s
            ORDER BY vh.ordem
            """,
            (viagem_id,),
        ).fetchall()
    passagens = [(r["id"], r["nome"], r["minutos"]) for r in registos]
    return _detalhe_viagem(viagem_id, viagem["linha_id"], data, viagem["partida_min"], passagens)


def _proximas(candidatas, perturbacoes, paragem_id: str, instante: datetime, limite: int):
    """Passagens a partir do instante, ordenadas pela hora (já com o atraso) e cortadas no
    limite.

    Cada candidata é (data de serviço, viagem_id, linha_id, partida_min, paragens do percurso,
    minutos na paragem), venha da memória ou da base de dados.
    """
    passagens = _aplicar_perturbacoes(candidatas, perturbacoes, paragem_id)
    seguintes = sorted(
        (p for p in passagens if p["hora"] >= instante),
        key=lambda p: (p["hora"], p["linha_id"], p["viagem_id"]),
    )
    return [
        {
            "viagem_id": p["viagem_id"],
            "linha_id": p["linha_id"],
            "hora_prevista": p["hora"].isoformat(),
            **{k: v for k, v in p.items() if k not in ("viagem_id", "linha_id", "hora")},
        }
        for p in seguintes[:limite]
    ]


def obter_proximas_passagens(paragem_id: str, instante: datetime, limite: int):
    """Próximas passagens na paragem a partir do instante (hora de Lisboa), de todas as linhas.

    Junta o dia de serviço anterior (viagens com horas acima de 24:00) com o do próprio dia
    (A-17); cada dia usa o seu tipo de dia (A-07). Só contam viagens ativas de linhas ativas
    (A-15). Devolve None se a paragem não existir. As perturbações (RF-08) são lidas uma vez.
    """
    dias = (instante.date() - timedelta(days=1), instante.date())
    url = _url_base_dados()
    if not url:
        if not any(p["id"] == paragem_id for p in dados.PARAGENS):
            return None
        ativas = {linha["id"] for linha in dados.LINHAS if linha["ativa"]}
        tipos = {dia: _tipo_dia_memoria(dia) for dia in dias}
        candidatas = [
            (
                dia,
                v["id"],
                v["linha_id"],
                v["partida_min"],
                [x["paragem_id"] for x in v["horas"]],
                h["minutos"],
            )
            for dia in dias
            for v in dados.VIAGENS
            if v["ativa"] and v["linha_id"] in ativas and v["tipo_dia_id"] == tipos[dia]
            for h in v["horas"]
            if h["paragem_id"] == paragem_id
        ]
        perturbacoes = _ler_perturbacoes(*_janela(*dias))
        return _proximas(candidatas, perturbacoes, paragem_id, instante, limite)
    with psycopg.connect(url, row_factory=dict_row) as ligacao:
        paragem = ligacao.execute("SELECT 1 FROM paragens WHERE id = %s", (paragem_id,)).fetchone()
        if paragem is None:
            return None
        candidatas = []
        for dia in dias:
            tipo_dia = _tipo_dia_bd(ligacao, dia)
            registos = ligacao.execute(
                """
                SELECT v.id, v.linha_id, v.partida_min, vh.minutos,
                       ARRAY(
                           SELECT lp2.paragem_id
                           FROM viagem_horas vh2
                           JOIN linha_paragens lp2
                               ON lp2.linha_id = vh2.linha_id AND lp2.ordem = vh2.ordem
                           WHERE vh2.viagem_id = v.id
                           ORDER BY vh2.ordem
                       ) AS paragens
                FROM viagens v
                JOIN linhas l ON l.id = v.linha_id
                JOIN viagem_horas vh ON vh.viagem_id = v.id
                JOIN linha_paragens lp ON lp.linha_id = vh.linha_id AND lp.ordem = vh.ordem
                WHERE lp.paragem_id = %s AND v.tipo_dia_id = %s AND v.ativa AND l.ativa
                """,
                (paragem_id, tipo_dia["id"]),
            ).fetchall()
            candidatas.extend(
                (dia, r["id"], r["linha_id"], r["partida_min"], r["paragens"], r["minutos"])
                for r in registos
            )
        perturbacoes = _ler_perturbacoes(*_janela(*dias), ligacao)
    return _proximas(candidatas, perturbacoes, paragem_id, instante, limite)


# Escrita das perturbações pelo staff (RF-10, RF-11)
#
# Cada escrita corre numa transação: bloqueia a perturbação (PATCH e encerrar), valida as
# referências à rede, escreve e chama _depois_de_escrever antes do commit. Os campos chegam já
# no formato do repositório (app/perturbacoes.py). As perturbações nunca se apagam (A-15,
# RNF-13): não há DELETE FROM perturbacoes.

# Lista fixa de colunas, juntada só a texto constante: os valores vão sempre em %s
_COLUNAS = (
    "id, tipo, ambito, elemento_id, descricao, inicio, fim_previsto, encerrada_em, atraso_min, "
    "criada_em, alterada_em"
)
_SQL_INSERIR = (
    "INSERT INTO perturbacoes"
    " (tipo, ambito, elemento_id, descricao, inicio, fim_previsto, atraso_min)"
    " VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING " + _COLUNAS
)
_SQL_ALTERAR = (
    "UPDATE perturbacoes SET tipo = %s, ambito = %s, elemento_id = %s, descricao = %s,"
    " inicio = %s, fim_previsto = %s, atraso_min = %s, alterada_em = now()"
    " WHERE id = %s RETURNING " + _COLUNAS
)
_SQL_ENCERRAR = (
    "UPDATE perturbacoes SET encerrada_em = now(), alterada_em = now()"
    " WHERE id = %s RETURNING " + _COLUNAS
)
# FOR UPDATE: um PATCH e um encerrar ao mesmo tempo não se sobrepõem
_SQL_LER_PARA_ESCRITA = "SELECT " + _COLUNAS + " FROM perturbacoes WHERE id = %s FOR UPDATE"
_SQL_PARAGENS_NAO_SERVIDAS = (
    "SELECT paragem_id FROM perturbacao_paragens_nao_servidas"
    " WHERE perturbacao_id = %s ORDER BY paragem_id"
)
_SQL_TIRAR_PARAGENS = "DELETE FROM perturbacao_paragens_nao_servidas WHERE perturbacao_id = %s"
_SQL_POR_PARAGEM = (
    "INSERT INTO perturbacao_paragens_nao_servidas (perturbacao_id, paragem_id) VALUES (%s, %s)"
)
# Uma paragem inativa conta como inexistente (RF-15): as perturbações novas não a referem
_SQL_ELEMENTO_EXISTE = {
    "linha": "SELECT 1 FROM linhas WHERE id = %s",
    "paragem": "SELECT 1 FROM paragens WHERE id = %s AND ativa",
    "viagem": "SELECT 1 FROM viagens WHERE id = %s",
}
_SQL_PARAGENS_DO_AMBITO = {
    "linha": (
        "SELECT paragem_id FROM linha_paragens WHERE linha_id = %s AND paragem_id = ANY(%s)"
    ),
    "viagem": """
        SELECT lp.paragem_id
        FROM viagem_horas vh
        JOIN linha_paragens lp ON lp.linha_id = vh.linha_id AND lp.ordem = vh.ordem
        WHERE vh.viagem_id = %s AND lp.paragem_id = ANY(%s)
    """,
}
_SQL_PARAGENS_EXISTENTES = "SELECT id AS paragem_id FROM paragens WHERE id = ANY(%s) AND ativa"

_MENSAGEM_ELEMENTO = {
    "linha": "A linha do âmbito não existe",
    "paragem": "A paragem do âmbito não existe",
    "viagem": "A viagem do âmbito não existe",
}
_MENSAGEM_PARAGENS = {
    "linha": "As paragens não servidas têm de ser paragens da linha do âmbito",
    "viagem": "As paragens não servidas têm de ser paragens do percurso da viagem do âmbito",
    "paragem": "Com âmbito paragem, a única paragem não servida possível é a própria paragem",
    "periodo": "As paragens não servidas têm de ser paragens existentes",
}


def _validar_coerencia(perturbacao) -> None:
    """RF-10, RF-11: regras entre campos, sobre a perturbação completa (no PATCH, já junta)."""
    ambito = perturbacao["ambito"]
    if ambito == "periodo" and perturbacao["elemento_id"] is not None:
        raise DadosInvalidos("O âmbito periodo abrange a rede inteira: não leva elemento_id")
    if ambito != "periodo" and perturbacao["elemento_id"] is None:
        raise DadosInvalidos(f"Falta elemento_id: o ID da {ambito} do âmbito")
    fim = perturbacao["fim_previsto"]
    if fim is not None and fim <= perturbacao["inicio"]:
        raise DadosInvalidos("O fim previsto tem de ser depois do início")
    if perturbacao["tipo"] == "atraso" and perturbacao["atraso_min"] is None:
        raise DadosInvalidos("Falta atraso_minutos: é obrigatório nos atrasos")
    if perturbacao["tipo"] != "atraso" and perturbacao["atraso_min"] is not None:
        raise DadosInvalidos("atraso_minutos só se usa nos atrasos")
    if perturbacao["tipo"] != "desvio" and perturbacao["paragens_nao_servidas"]:
        raise DadosInvalidos("paragens_nao_servidas só se usa nos desvios")


def _elemento_existe(ambito: str, elemento_id: str, ligacao) -> bool:
    """O elemento existe; uma paragem só conta se estiver ativa (RF-15)."""
    if ligacao is None:
        fonte = {"linha": dados.LINHAS, "paragem": dados.PARAGENS, "viagem": dados.VIAGENS}
        return any(
            elemento["id"] == elemento_id and (ambito != "paragem" or elemento["ativa"])
            for elemento in fonte[ambito]
        )
    return ligacao.execute(_SQL_ELEMENTO_EXISTE[ambito], (elemento_id,)).fetchone() is not None


def _paragens_do_ambito(ambito: str, elemento_id, pedidas, ligacao) -> set:
    """Das paragens pedidas, as que pertencem ao âmbito: as da linha, as do percurso da
    viagem, a própria paragem, ou qualquer paragem existente (periodo)."""
    if ambito == "paragem":
        return {elemento_id} & set(pedidas)
    if ligacao is None:
        if ambito == "linha":
            ids = {p["id"] for p in dados.PARAGENS_POR_LINHA.get(elemento_id, [])}
        elif ambito == "viagem":
            viagem = next(v for v in dados.VIAGENS if v["id"] == elemento_id)
            ids = {h["paragem_id"] for h in viagem["horas"]}
        else:
            ids = {p["id"] for p in dados.PARAGENS if p["ativa"]}
        return ids & set(pedidas)
    if ambito == "periodo":
        registos = ligacao.execute(_SQL_PARAGENS_EXISTENTES, (list(pedidas),)).fetchall()
    else:
        sql = _SQL_PARAGENS_DO_AMBITO[ambito]
        registos = ligacao.execute(sql, (elemento_id, list(pedidas))).fetchall()
    return {registo["paragem_id"] for registo in registos}


def _validar_referencias(perturbacao, ligacao=None) -> None:
    """RF-10, RF-11: o elemento do âmbito existe e as paragens não servidas pertencem-lhe.

    Com base de dados, corre dentro da transação da escrita.
    """
    ambito = perturbacao["ambito"]
    elemento_id = perturbacao["elemento_id"]
    if ambito != "periodo" and not _elemento_existe(ambito, elemento_id, ligacao):
        raise DadosInvalidos(_MENSAGEM_ELEMENTO[ambito])
    pedidas = perturbacao["paragens_nao_servidas"]
    if pedidas and _paragens_do_ambito(ambito, elemento_id, pedidas, ligacao) != set(pedidas):
        raise DadosInvalidos(_MENSAGEM_PARAGENS[ambito])


def _depois_de_escrever(ligacao, acao: str, perturbacao) -> None:
    """RF-13: ponto único onde se escreve o evento PerturbacaoAlterada no outbox.

    É chamado uma vez por escrita (acao: registada, alterada ou encerrada), dentro da
    transação e antes do commit, com a perturbação já escrita. `ligacao` é a ligação dessa
    transação (None em memória): se a transação falhar, não fica nem a perturbação nem o
    evento. O evento segue docs/convencao-eventos.md, com o correlation_id do pedido. A
    publicação no RabbitMQ é do relay (app/relay.py).
    """
    envelope.escrever_no_outbox(ligacao, eventos.perturbacao_alterada(acao, perturbacao))


def _agora_utc() -> datetime:
    return datetime.now(UTC)


def _depois_de_alterar_rede(ligacao, acao: str, *, paragem_id=None, linha_id=None, campos=()):
    """RF-15, RF-16: ponto único onde se escreve o evento RedeAlterada no outbox.

    Como _depois_de_escrever: uma vez por escrita que muda a rede, dentro da transação e antes
    do commit (`ligacao` None em memória). As escritas que não mudam nada não o chamam.
    """
    evento = eventos.rede_alterada(
        acao, _agora_utc(), paragem_id=paragem_id, linha_id=linha_id, campos=campos
    )
    envelope.escrever_no_outbox(ligacao, evento)


def _depois_de_alterar_horario(
    ligacao, acao: str, *, viagem_id=None, linha_id=None, tipo_dia_id=None, data=None, campos=()
):
    """RF-17, RF-18: ponto único onde se escreve o evento HorarioAlterado no outbox.

    Como _depois_de_alterar_rede: uma vez por escrita que muda os horários, dentro da transação
    e antes do commit (`ligacao` None em memória). As que não mudam nada não o chamam.
    """
    evento = eventos.horario_alterado(
        acao,
        _agora_utc(),
        viagem_id=viagem_id,
        linha_id=linha_id,
        tipo_dia_id=tipo_dia_id,
        data=data,
        campos=campos,
    )
    envelope.escrever_no_outbox(ligacao, evento)


def _em_memoria(perturbacao_id: int):
    perturbacao = next((p for p in dados.PERTURBACOES if p["id"] == perturbacao_id), None)
    if perturbacao is None:
        raise PerturbacaoNaoEncontrada
    return perturbacao


def _guardar_em_memoria(perturbacao) -> None:
    """Põe a perturbação em dados.PERTURBACOES numa lista nova, sem mexer nos dicionários que
    lá estão (podem ser os dados de exemplo)."""
    outras = [p for p in dados.PERTURBACOES if p["id"] != perturbacao["id"]]
    dados.PERTURBACOES = sorted([*outras, perturbacao], key=lambda p: p["id"])


def _ler_para_escrita(ligacao, perturbacao_id: int):
    """Lê e bloqueia a perturbação até ao fim da transação, com as paragens não servidas."""
    perturbacao = ligacao.execute(_SQL_LER_PARA_ESCRITA, (perturbacao_id,)).fetchone()
    if perturbacao is None:
        raise PerturbacaoNaoEncontrada
    registos = ligacao.execute(_SQL_PARAGENS_NAO_SERVIDAS, (perturbacao_id,)).fetchall()
    perturbacao["paragens_nao_servidas"] = [registo["paragem_id"] for registo in registos]
    return perturbacao


def _escrever_paragens(ligacao, perturbacao_id: int, paragens, substituir: bool) -> None:
    if substituir:
        ligacao.execute(_SQL_TIRAR_PARAGENS, (perturbacao_id,))
    for paragem_id in paragens:
        ligacao.execute(_SQL_POR_PARAGEM, (perturbacao_id, paragem_id))


def _valores(perturbacao):
    """Valores das colunas editáveis, pela ordem de _SQL_INSERIR e _SQL_ALTERAR."""
    return tuple(
        perturbacao[campo]
        for campo in (
            "tipo",
            "ambito",
            "elemento_id",
            "descricao",
            "inicio",
            "fim_previsto",
            "atraso_min",
        )
    )


def registar_perturbacao(nova):
    """RF-10: regista uma perturbação e devolve-a com o id, as datas e as paragens.

    `nova` traz tipo, ambito, elemento_id, descricao, inicio, fim_previsto, atraso_min e
    paragens_nao_servidas. Lança DadosInvalidos se as regras ou as referências falharem.
    """
    _validar_coerencia(nova)
    url = _url_base_dados()
    if not url:
        _validar_referencias(nova)
        agora = _agora_utc()
        perturbacao = {
            **nova,
            "id": max((p["id"] for p in dados.PERTURBACOES), default=0) + 1,
            "encerrada_em": None,
            "criada_em": agora,
            "alterada_em": agora,
        }
        _depois_de_escrever(None, "registada", perturbacao)
        _guardar_em_memoria(perturbacao)
        return perturbacao
    with psycopg.connect(url, row_factory=dict_row) as ligacao, ligacao.transaction():
        _validar_referencias(nova, ligacao)
        perturbacao = ligacao.execute(_SQL_INSERIR, _valores(nova)).fetchone()
        _escrever_paragens(ligacao, perturbacao["id"], nova["paragens_nao_servidas"], False)
        perturbacao["paragens_nao_servidas"] = list(nova["paragens_nao_servidas"])
        _depois_de_escrever(ligacao, "registada", perturbacao)
    return perturbacao


def _juntar(atual, alteracoes):
    """A perturbação depois do PATCH; uma encerrada não se altera (409)."""
    if atual["encerrada_em"] is not None:
        raise PerturbacaoEncerrada
    perturbacao = {**atual, **alteracoes}
    _validar_coerencia(perturbacao)
    return perturbacao


def alterar_perturbacao(perturbacao_id: int, alteracoes):
    """RF-11: altera os campos enviados de uma perturbação ativa e devolve-a.

    Lança PerturbacaoNaoEncontrada, PerturbacaoEncerrada ou DadosInvalidos. As regras aplicam-se
    à perturbação já junta com as alterações.
    """
    url = _url_base_dados()
    if not url:
        perturbacao = _juntar(_em_memoria(perturbacao_id), alteracoes)
        _validar_referencias(perturbacao)
        perturbacao["alterada_em"] = _agora_utc()
        _depois_de_escrever(None, "alterada", perturbacao)
        _guardar_em_memoria(perturbacao)
        return perturbacao
    with psycopg.connect(url, row_factory=dict_row) as ligacao, ligacao.transaction():
        atual = _ler_para_escrita(ligacao, perturbacao_id)
        perturbacao = _juntar(atual, alteracoes)
        _validar_referencias(perturbacao, ligacao)
        alterada = ligacao.execute(
            _SQL_ALTERAR, (*_valores(perturbacao), perturbacao_id)
        ).fetchone()
        paragens = perturbacao["paragens_nao_servidas"]
        if paragens != atual["paragens_nao_servidas"]:
            _escrever_paragens(ligacao, perturbacao_id, paragens, True)
        alterada["paragens_nao_servidas"] = list(paragens)
        _depois_de_escrever(ligacao, "alterada", alterada)
    return alterada


def encerrar_perturbacao(perturbacao_id: int):
    """RF-11: encerra a perturbação agora; devolve (perturbação, se mudou).

    Encerrar uma já encerrada não muda nada nem dá erro (idempotente, RNF-03): devolve-a tal
    como está, sem escrever. Lança PerturbacaoNaoEncontrada.
    """
    url = _url_base_dados()
    if not url:
        atual = _em_memoria(perturbacao_id)
        if atual["encerrada_em"] is not None:
            return atual, False
        agora = _agora_utc()
        perturbacao = {**atual, "encerrada_em": agora, "alterada_em": agora}
        _depois_de_escrever(None, "encerrada", perturbacao)
        _guardar_em_memoria(perturbacao)
        return perturbacao, True
    with psycopg.connect(url, row_factory=dict_row) as ligacao, ligacao.transaction():
        atual = _ler_para_escrita(ligacao, perturbacao_id)
        if atual["encerrada_em"] is not None:
            return atual, False
        perturbacao = ligacao.execute(_SQL_ENCERRAR, (perturbacao_id,)).fetchone()
        perturbacao["paragens_nao_servidas"] = atual["paragens_nao_servidas"]
        _depois_de_escrever(ligacao, "encerrada", perturbacao)
    return perturbacao, True


# Escrita da rede pelo staff (RF-15, RF-16)
#
# Cada escrita corre numa transação, com os trincos que garantem as regras entre recursos:
# desativar uma paragem bloqueia-a (FOR UPDATE), e quem põe paragens numa sequência lê-as com
# FOR SHARE; substituir a sequência bloqueia a linha (FOR UPDATE). Os nomes seguem "o último a
# escrever ganha", como as perturbações. Cada escrita que muda a rede chama
# _depois_de_alterar_rede antes do commit; as que não mudam nada (desativar de novo, o mesmo
# nome) não escrevem nem geram evento. Nada se apaga: paragens e linhas desativam-se (A-15).
# Em memória, um trinco do módulo faz o papel da transação.

_TRINCO_REDE = threading.Lock()

PARAGEM_NAO_ENCONTRADA = "Paragem não encontrada"
_PARAGEM_JA_EXISTE = "Já existe uma paragem com esse ID"
_PARAGEM_EM_LINHA_ATIVA = (
    "A paragem está na sequência de uma linha ativa e não se desativa. Desativar é tirá-la da"
    " rede de vez: um fecho temporário regista-se como perturbação (desvio com paragens não"
    " servidas)"
)

_COLUNAS_PARAGEM = "id, nome, ativa"
_SQL_INSERIR_PARAGEM = (
    "INSERT INTO paragens (id, nome) VALUES (%s, %s) ON CONFLICT (id) DO NOTHING"
    " RETURNING " + _COLUNAS_PARAGEM
)
_SQL_PARAGEM_PARA_ESCRITA = "SELECT " + _COLUNAS_PARAGEM + " FROM paragens WHERE id = %s FOR UPDATE"
_SQL_NOME_PARAGEM = "UPDATE paragens SET nome = %s WHERE id = %s RETURNING " + _COLUNAS_PARAGEM
_SQL_DESATIVAR_PARAGEM = (
    "UPDATE paragens SET ativa = FALSE WHERE id = %s RETURNING " + _COLUNAS_PARAGEM
)
_SQL_PARAGEM_EM_LINHA_ATIVA = """
    SELECT 1
    FROM linha_paragens lp
    JOIN linhas l ON l.id = lp.linha_id
    WHERE lp.paragem_id = %s AND l.ativa
    LIMIT 1
"""


def _paragem_em_memoria(paragem_id: str):
    paragem = next((p for p in dados.PARAGENS if p["id"] == paragem_id), None)
    if paragem is None:
        raise RecursoNaoEncontrado(PARAGEM_NAO_ENCONTRADA)
    return paragem


def _paragem_para_escrita(ligacao, paragem_id: str):
    """Lê e bloqueia a paragem até ao fim da transação."""
    paragem = ligacao.execute(_SQL_PARAGEM_PARA_ESCRITA, (paragem_id,)).fetchone()
    if paragem is None:
        raise RecursoNaoEncontrado(PARAGEM_NAO_ENCONTRADA)
    return paragem


def _substituir_paragem_em_memoria(paragem) -> None:
    """Põe a paragem em listas novas, sem mexer nos dicionários que lá estão; o nome também
    muda nas sequências das linhas (em memória, cada sequência guarda o nome)."""
    dados.PARAGENS = [paragem if p["id"] == paragem["id"] else p for p in dados.PARAGENS]
    dados.PARAGENS_POR_LINHA = {
        linha_id: [
            {**p, "nome": paragem["nome"]} if p["id"] == paragem["id"] else p for p in sequencia
        ]
        for linha_id, sequencia in dados.PARAGENS_POR_LINHA.items()
    }


def criar_paragem(nova):
    """RF-15: cria uma paragem ativa com o id e o nome dados; um id que já existe dá Conflito."""
    url = _url_base_dados()
    if not url:
        with _TRINCO_REDE:
            if any(p["id"] == nova["id"] for p in dados.PARAGENS):
                raise Conflito(_PARAGEM_JA_EXISTE)
            paragem = {"id": nova["id"], "nome": nova["nome"], "ativa": True}
            _depois_de_alterar_rede(
                None, "paragem_criada", paragem_id=paragem["id"], campos=["nome"]
            )
            dados.PARAGENS = [*dados.PARAGENS, paragem]
        return paragem
    with psycopg.connect(url, row_factory=dict_row) as ligacao, ligacao.transaction():
        # ON CONFLICT: dois pedidos com o mesmo id ao mesmo tempo dão um 201 e um 409, sem 500
        paragem = ligacao.execute(_SQL_INSERIR_PARAGEM, (nova["id"], nova["nome"])).fetchone()
        if paragem is None:
            raise Conflito(_PARAGEM_JA_EXISTE)
        _depois_de_alterar_rede(
            ligacao, "paragem_criada", paragem_id=paragem["id"], campos=["nome"]
        )
    return paragem


def alterar_paragem(paragem_id: str, alteracoes):
    """RF-15: muda o nome da paragem (também de uma inativa: não a reativa).

    Devolve (paragem, se mudou); o mesmo nome não escreve nem gera evento. Lança
    RecursoNaoEncontrado.
    """
    url = _url_base_dados()
    if not url:
        with _TRINCO_REDE:
            atual = _paragem_em_memoria(paragem_id)
            if atual["nome"] == alteracoes["nome"]:
                return atual, False
            paragem = {**atual, "nome": alteracoes["nome"]}
            _depois_de_alterar_rede(
                None, "paragem_alterada", paragem_id=paragem_id, campos=["nome"]
            )
            _substituir_paragem_em_memoria(paragem)
        return paragem, True
    with psycopg.connect(url, row_factory=dict_row) as ligacao, ligacao.transaction():
        atual = _paragem_para_escrita(ligacao, paragem_id)
        if atual["nome"] == alteracoes["nome"]:
            return atual, False
        paragem = ligacao.execute(_SQL_NOME_PARAGEM, (alteracoes["nome"], paragem_id)).fetchone()
        _depois_de_alterar_rede(ligacao, "paragem_alterada", paragem_id=paragem_id, campos=["nome"])
    return paragem, True


def desativar_paragem(paragem_id: str):
    """RF-15: desativa a paragem (nunca a apaga, A-15); devolve (paragem, se mudou).

    Desativar uma já inativa não muda nada (idempotente, RNF-03). Uma paragem na sequência de
    uma linha ativa dá Conflito (pressuposto novo da #91). Lança RecursoNaoEncontrado.
    """
    url = _url_base_dados()
    if not url:
        with _TRINCO_REDE:
            atual = _paragem_em_memoria(paragem_id)
            if not atual["ativa"]:
                return atual, False
            if any(
                linha["ativa"]
                and any(p["id"] == paragem_id for p in dados.PARAGENS_POR_LINHA[linha["id"]])
                for linha in dados.LINHAS
            ):
                raise Conflito(_PARAGEM_EM_LINHA_ATIVA)
            paragem = {**atual, "ativa": False}
            _depois_de_alterar_rede(
                None, "paragem_desativada", paragem_id=paragem_id, campos=["ativa"]
            )
            _substituir_paragem_em_memoria(paragem)
        return paragem, True
    with psycopg.connect(url, row_factory=dict_row) as ligacao, ligacao.transaction():
        # Depois do FOR UPDATE, nenhuma sequência nova a pode incluir (lêem-na com FOR SHARE), e
        # esta consulta já vê as sequências confirmadas enquanto se esperava pelo trinco
        atual = _paragem_para_escrita(ligacao, paragem_id)
        if not atual["ativa"]:
            return atual, False
        if ligacao.execute(_SQL_PARAGEM_EM_LINHA_ATIVA, (paragem_id,)).fetchone() is not None:
            raise Conflito(_PARAGEM_EM_LINHA_ATIVA)
        paragem = ligacao.execute(_SQL_DESATIVAR_PARAGEM, (paragem_id,)).fetchone()
        _depois_de_alterar_rede(
            ligacao, "paragem_desativada", paragem_id=paragem_id, campos=["ativa"]
        )
    return paragem, True


LINHA_NAO_ENCONTRADA = "Linha não encontrada"
_LINHA_JA_EXISTE = "Já existe uma linha com esse ID"
_PARAGENS_DA_SEQUENCIA = "As paragens da sequência têm de existir e estar ativas"
_SEQUENCIA_COM_VIAGENS = (
    "A linha já tem viagens e a sequência das paragens já não se muda: as horas das viagens"
    " estão guardadas pela ordem das paragens. Um percurso novo é uma linha nova (e esta"
    " desativa-se)"
)

_COLUNAS_LINHA = "id, nome, ativa"
_SQL_INSERIR_LINHA = (
    "INSERT INTO linhas (id, nome) VALUES (%s, %s) ON CONFLICT (id) DO NOTHING"
    " RETURNING " + _COLUNAS_LINHA
)
_SQL_LINHA_PARA_ESCRITA = "SELECT " + _COLUNAS_LINHA + " FROM linhas WHERE id = %s FOR UPDATE"
_SQL_NOME_LINHA = "UPDATE linhas SET nome = %s WHERE id = %s RETURNING " + _COLUNAS_LINHA
_SQL_DESATIVAR_LINHA = "UPDATE linhas SET ativa = FALSE WHERE id = %s RETURNING " + _COLUNAS_LINHA
# FOR SHARE: enquanto a transação durar, nenhuma destas paragens se desativa (FOR UPDATE)
_SQL_PARAGENS_PARA_SEQUENCIA = (
    "SELECT id, nome, ativa FROM paragens WHERE id = ANY(%s) ORDER BY id FOR SHARE"
)
_SQL_SEQUENCIA = """
    SELECT p.id, p.nome, lp.ordem
    FROM linha_paragens lp
    JOIN paragens p ON p.id = lp.paragem_id
    WHERE lp.linha_id = %s
    ORDER BY lp.ordem
"""
_SQL_LINHA_TEM_VIAGENS = "SELECT 1 FROM viagens WHERE linha_id = %s LIMIT 1"
_SQL_TIRAR_SEQUENCIA = "DELETE FROM linha_paragens WHERE linha_id = %s"
_SQL_POR_NA_SEQUENCIA = (
    "INSERT INTO linha_paragens (linha_id, paragem_id, ordem) VALUES (%s, %s, %s)"
)


def _sequencia(ids, paragens) -> list:
    """A sequência {id, nome, ordem} pela ordem pedida (ordem = posição, de 1 a n).

    `paragens` são as encontradas, por ID; uma em falta ou inativa dá DadosInvalidos (422).
    """
    if any(i not in paragens or not paragens[i]["ativa"] for i in ids):
        raise DadosInvalidos(_PARAGENS_DA_SEQUENCIA)
    return [
        {"id": i, "nome": paragens[i]["nome"], "ordem": ordem} for ordem, i in enumerate(ids, 1)
    ]


def _sequencia_na_base(ligacao, ids) -> list:
    """Lê as paragens pedidas com FOR SHARE, dentro da transação, e monta a sequência."""
    registos = ligacao.execute(_SQL_PARAGENS_PARA_SEQUENCIA, (list(ids),)).fetchall()
    return _sequencia(ids, {registo["id"]: registo for registo in registos})


def _escrever_sequencia(ligacao, linha_id: str, sequencia, substituir: bool) -> None:
    """Escreve a sequência; ao substituir, tira primeiro a anterior (só sem viagens: a FK
    das horas das viagens recusava apagar uma ordem que uma viagem usa)."""
    if substituir:
        ligacao.execute(_SQL_TIRAR_SEQUENCIA, (linha_id,))
    with ligacao.cursor() as cursor:
        cursor.executemany(
            _SQL_POR_NA_SEQUENCIA, [(linha_id, p["id"], p["ordem"]) for p in sequencia]
        )


def _linha_em_memoria(linha_id: str):
    linha = next((li for li in dados.LINHAS if li["id"] == linha_id), None)
    if linha is None:
        raise RecursoNaoEncontrado(LINHA_NAO_ENCONTRADA)
    return linha


def _com_sequencia_em_memoria(linha):
    return {**linha, "paragens": [dict(p) for p in dados.PARAGENS_POR_LINHA[linha["id"]]]}


def _linha_para_escrita(ligacao, linha_id: str):
    """Lê e bloqueia a linha até ao fim da transação."""
    linha = ligacao.execute(_SQL_LINHA_PARA_ESCRITA, (linha_id,)).fetchone()
    if linha is None:
        raise RecursoNaoEncontrado(LINHA_NAO_ENCONTRADA)
    return linha


def _com_sequencia(ligacao, linha):
    return {**linha, "paragens": ligacao.execute(_SQL_SEQUENCIA, (linha["id"],)).fetchall()}


def _guardar_linha_em_memoria(linha, sequencia=None) -> None:
    """Põe a linha (e a sequência, se vier) em listas novas, sem mexer nas que lá estão."""
    outras = [li for li in dados.LINHAS if li["id"] != linha["id"]]
    dados.LINHAS = sorted([*outras, linha], key=lambda li: li["id"])
    if sequencia is not None:
        dados.PARAGENS_POR_LINHA = {**dados.PARAGENS_POR_LINHA, linha["id"]: sequencia}


def criar_linha(nova):
    """RF-16: cria uma linha ativa com o id, o nome e a sequência das paragens.

    As paragens têm de existir e estar ativas (DadosInvalidos); um id que já existe dá
    Conflito. Devolve a linha com a sequência.
    """
    url = _url_base_dados()
    if not url:
        with _TRINCO_REDE:
            sequencia = _sequencia(nova["paragens"], {p["id"]: p for p in dados.PARAGENS})
            if any(li["id"] == nova["id"] for li in dados.LINHAS):
                raise Conflito(_LINHA_JA_EXISTE)
            linha = {"id": nova["id"], "nome": nova["nome"], "ativa": True}
            _depois_de_alterar_rede(
                None, "linha_criada", linha_id=linha["id"], campos=["nome", "paragens"]
            )
            _guardar_linha_em_memoria(linha, sequencia)
        return {**linha, "paragens": sequencia}
    with psycopg.connect(url, row_factory=dict_row) as ligacao, ligacao.transaction():
        sequencia = _sequencia_na_base(ligacao, nova["paragens"])
        linha = ligacao.execute(_SQL_INSERIR_LINHA, (nova["id"], nova["nome"])).fetchone()
        if linha is None:
            raise Conflito(_LINHA_JA_EXISTE)
        _escrever_sequencia(ligacao, linha["id"], sequencia, False)
        _depois_de_alterar_rede(
            ligacao, "linha_criada", linha_id=linha["id"], campos=["nome", "paragens"]
        )
    return {**linha, "paragens": sequencia}


def alterar_linha(linha_id: str, alteracoes):
    """RF-16: muda o nome da linha (também de uma inativa: não a reativa).

    Devolve (linha com a sequência, se mudou); o mesmo nome não escreve nem gera evento.
    Lança RecursoNaoEncontrado.
    """
    url = _url_base_dados()
    if not url:
        with _TRINCO_REDE:
            atual = _linha_em_memoria(linha_id)
            if atual["nome"] == alteracoes["nome"]:
                return _com_sequencia_em_memoria(atual), False
            linha = {**atual, "nome": alteracoes["nome"]}
            _depois_de_alterar_rede(None, "linha_alterada", linha_id=linha_id, campos=["nome"])
            _guardar_linha_em_memoria(linha)
        return _com_sequencia_em_memoria(linha), True
    with psycopg.connect(url, row_factory=dict_row) as ligacao, ligacao.transaction():
        atual = _linha_para_escrita(ligacao, linha_id)
        if atual["nome"] == alteracoes["nome"]:
            return _com_sequencia(ligacao, atual), False
        linha = ligacao.execute(_SQL_NOME_LINHA, (alteracoes["nome"], linha_id)).fetchone()
        _depois_de_alterar_rede(ligacao, "linha_alterada", linha_id=linha_id, campos=["nome"])
        return _com_sequencia(ligacao, linha), True


def desativar_linha(linha_id: str):
    """RF-16, A-15: desativa a linha (nunca a apaga); devolve (linha com a sequência, se mudou).

    Desativar uma já inativa não muda nada (idempotente, RNF-03). As viagens ficam como estão:
    as consultas já não mostram as de linhas inativas. Lança RecursoNaoEncontrado.
    """
    url = _url_base_dados()
    if not url:
        with _TRINCO_REDE:
            atual = _linha_em_memoria(linha_id)
            if not atual["ativa"]:
                return _com_sequencia_em_memoria(atual), False
            linha = {**atual, "ativa": False}
            _depois_de_alterar_rede(None, "linha_desativada", linha_id=linha_id, campos=["ativa"])
            _guardar_linha_em_memoria(linha)
        return _com_sequencia_em_memoria(linha), True
    with psycopg.connect(url, row_factory=dict_row) as ligacao, ligacao.transaction():
        atual = _linha_para_escrita(ligacao, linha_id)
        if not atual["ativa"]:
            return _com_sequencia(ligacao, atual), False
        linha = ligacao.execute(_SQL_DESATIVAR_LINHA, (linha_id,)).fetchone()
        _depois_de_alterar_rede(ligacao, "linha_desativada", linha_id=linha_id, campos=["ativa"])
        return _com_sequencia(ligacao, linha), True


def substituir_sequencia(linha_id: str, ids):
    """RF-16: substitui a sequência das paragens da linha, numa só transação.

    A ordem de cada paragem é a sua posição na lista. As paragens têm de existir e estar ativas
    (DadosInvalidos). A mesma sequência não muda nada (devolve mudou False, sem evento). Uma
    linha com viagens, ativas ou inativas, dá Conflito (pressuposto novo da #91): as horas das
    viagens estão guardadas pela ordem. Devolve (linha com a sequência, se mudou).
    """
    url = _url_base_dados()
    if not url:
        with _TRINCO_REDE:
            atual = _linha_em_memoria(linha_id)
            sequencia = _sequencia(ids, {p["id"]: p for p in dados.PARAGENS})
            if [p["id"] for p in dados.PARAGENS_POR_LINHA[linha_id]] == list(ids):
                return _com_sequencia_em_memoria(atual), False
            if any(v["linha_id"] == linha_id for v in dados.VIAGENS):
                raise Conflito(_SEQUENCIA_COM_VIAGENS)
            _depois_de_alterar_rede(
                None, "sequencia_alterada", linha_id=linha_id, campos=["paragens"]
            )
            _guardar_linha_em_memoria(atual, sequencia)
        return {**atual, "paragens": sequencia}, True
    with psycopg.connect(url, row_factory=dict_row) as ligacao, ligacao.transaction():
        # FOR UPDATE na linha: quem cria uma viagem ou muda as horas lê-a com FOR SHARE (#91,
        # parte B), por isso a verificação das viagens abaixo não fica desatualizada
        atual = _linha_para_escrita(ligacao, linha_id)
        sequencia = _sequencia_na_base(ligacao, ids)
        anterior = ligacao.execute(_SQL_SEQUENCIA, (linha_id,)).fetchall()
        if [p["id"] for p in anterior] == list(ids):
            return {**atual, "paragens": anterior}, False
        if ligacao.execute(_SQL_LINHA_TEM_VIAGENS, (linha_id,)).fetchone() is not None:
            raise Conflito(_SEQUENCIA_COM_VIAGENS)
        _escrever_sequencia(ligacao, linha_id, sequencia, True)
        _depois_de_alterar_rede(
            ligacao, "sequencia_alterada", linha_id=linha_id, campos=["paragens"]
        )
    return {**atual, "paragens": sequencia}, True


# Escrita dos horários pelo staff (RF-17, RF-18): como a da rede, cada escrita numa transação
# (em memória, sob o _TRINCO_REDE), publicada logo ("publicada" = transação confirmada) com um
# HorarioAlterado no outbox. As que não mudam nada não escrevem nem geram evento. Nada se apaga.

TIPO_DIA_NAO_ENCONTRADO = "Tipo de dia não encontrado"
_TIPO_DIA_JA_EXISTE = "Já existe um tipo de dia com esse ID"
_TIPO_DIA_INEXISTENTE = "O tipo de dia não existe"

_SQL_INSERIR_TIPO_DIA = (
    "INSERT INTO tipos_dia (id, nome) VALUES (%s, %s) ON CONFLICT (id) DO NOTHING"
    " RETURNING id, nome"
)
_SQL_TIPO_DIA_PARA_ESCRITA = "SELECT id, nome FROM tipos_dia WHERE id = %s FOR UPDATE"
_SQL_NOME_TIPO_DIA = "UPDATE tipos_dia SET nome = %s WHERE id = %s RETURNING id, nome"
# FOR SHARE: enquanto a transação durar, o tipo de dia não muda de ID nem desaparece
_SQL_TIPO_DIA_EXISTE = "SELECT id FROM tipos_dia WHERE id = %s FOR SHARE"
_SQL_EXCECAO_PARA_ESCRITA = (
    "SELECT tipo_dia_id, descricao FROM calendario_excecoes WHERE data = %s FOR UPDATE"
)
_SQL_DEFINIR_EXCECAO = """
    INSERT INTO calendario_excecoes (data, tipo_dia_id, descricao) VALUES (%s, %s, %s)
    ON CONFLICT (data) DO UPDATE SET tipo_dia_id = EXCLUDED.tipo_dia_id,
                                     descricao = EXCLUDED.descricao
"""


def _tipo_dia_em_memoria(tipo_dia_id: str):
    tipo = next((t for t in dados.TIPOS_DIA if t["id"] == tipo_dia_id), None)
    if tipo is None:
        raise RecursoNaoEncontrado(TIPO_DIA_NAO_ENCONTRADO)
    return tipo


def criar_tipo_dia(novo):
    """RF-17: cria um tipo de dia com o id e o nome dados; um id que já existe dá Conflito."""
    url = _url_base_dados()
    if not url:
        with _TRINCO_REDE:
            if any(t["id"] == novo["id"] for t in dados.TIPOS_DIA):
                raise Conflito(_TIPO_DIA_JA_EXISTE)
            tipo = {"id": novo["id"], "nome": novo["nome"]}
            _depois_de_alterar_horario(
                None, "tipo_dia_criado", tipo_dia_id=tipo["id"], campos=["nome"]
            )
            dados.TIPOS_DIA = [*dados.TIPOS_DIA, tipo]
        return tipo
    with psycopg.connect(url, row_factory=dict_row) as ligacao, ligacao.transaction():
        tipo = ligacao.execute(_SQL_INSERIR_TIPO_DIA, (novo["id"], novo["nome"])).fetchone()
        if tipo is None:
            raise Conflito(_TIPO_DIA_JA_EXISTE)
        _depois_de_alterar_horario(
            ligacao, "tipo_dia_criado", tipo_dia_id=tipo["id"], campos=["nome"]
        )
    return tipo


def alterar_tipo_dia(tipo_dia_id: str, alteracoes):
    """RF-17: muda o nome do tipo de dia; devolve (tipo de dia, se mudou).

    O mesmo nome não escreve nem gera evento. Lança RecursoNaoEncontrado.
    """
    url = _url_base_dados()
    if not url:
        with _TRINCO_REDE:
            atual = _tipo_dia_em_memoria(tipo_dia_id)
            if atual["nome"] == alteracoes["nome"]:
                return atual, False
            tipo = {**atual, "nome": alteracoes["nome"]}
            _depois_de_alterar_horario(
                None, "tipo_dia_alterado", tipo_dia_id=tipo_dia_id, campos=["nome"]
            )
            dados.TIPOS_DIA = [tipo if t["id"] == tipo_dia_id else t for t in dados.TIPOS_DIA]
        return tipo, True
    with psycopg.connect(url, row_factory=dict_row) as ligacao, ligacao.transaction():
        atual = ligacao.execute(_SQL_TIPO_DIA_PARA_ESCRITA, (tipo_dia_id,)).fetchone()
        if atual is None:
            raise RecursoNaoEncontrado(TIPO_DIA_NAO_ENCONTRADO)
        if atual["nome"] == alteracoes["nome"]:
            return atual, False
        tipo = ligacao.execute(_SQL_NOME_TIPO_DIA, (alteracoes["nome"], tipo_dia_id)).fetchone()
        _depois_de_alterar_horario(
            ligacao, "tipo_dia_alterado", tipo_dia_id=tipo_dia_id, campos=["nome"]
        )
    return tipo, True


def _campos_da_excecao(anterior, nova) -> list[str]:
    """Os campos da exceção que mudam; todos se ainda não havia exceção nessa data."""
    if anterior is None:
        return ["tipo_dia_id", "descricao"]
    return [campo for campo in ("tipo_dia_id", "descricao") if anterior[campo] != nova[campo]]


def definir_excecao(data: date, nova):
    """RF-17, A-07: cria ou substitui a exceção do calendário dessa data.

    Devolve (exceção, se mudou); a mesma exceção não escreve nem gera evento. Um tipo de dia que
    não existe dá DadosInvalidos. Nada se apaga: corrige-se com outro pedido.
    """
    url = _url_base_dados()
    if not url:
        with _TRINCO_REDE:
            if not any(t["id"] == nova["tipo_dia_id"] for t in dados.TIPOS_DIA):
                raise DadosInvalidos(_TIPO_DIA_INEXISTENTE)
            tipo_antes = dados.CALENDARIO_EXCECOES.get(data)
            anterior = (
                None
                if tipo_antes is None
                else {
                    "tipo_dia_id": tipo_antes,
                    "descricao": dados.DESCRICOES_EXCECOES.get(data),
                }
            )
            campos = _campos_da_excecao(anterior, nova)
            if campos:
                _depois_de_alterar_horario(
                    None,
                    "excecao_definida",
                    tipo_dia_id=nova["tipo_dia_id"],
                    data=data,
                    campos=campos,
                )
                dados.CALENDARIO_EXCECOES = {**dados.CALENDARIO_EXCECOES, data: nova["tipo_dia_id"]}
                dados.DESCRICOES_EXCECOES = {**dados.DESCRICOES_EXCECOES, data: nova["descricao"]}
        return dict(nova), bool(campos)
    with psycopg.connect(url, row_factory=dict_row) as ligacao, ligacao.transaction():
        if ligacao.execute(_SQL_TIPO_DIA_EXISTE, (nova["tipo_dia_id"],)).fetchone() is None:
            raise DadosInvalidos(_TIPO_DIA_INEXISTENTE)
        anterior = ligacao.execute(_SQL_EXCECAO_PARA_ESCRITA, (data,)).fetchone()
        campos = _campos_da_excecao(anterior, nova)
        if campos:
            ligacao.execute(
                _SQL_DEFINIR_EXCECAO, (data, nova["tipo_dia_id"], nova["descricao"])
            )
            _depois_de_alterar_horario(
                ligacao,
                "excecao_definida",
                tipo_dia_id=nova["tipo_dia_id"],
                data=data,
                campos=campos,
            )
    return dict(nova), bool(campos)


VIAGEM_NAO_ENCONTRADA = "Viagem não encontrada"
_VIAGEM_JA_EXISTE = "Já existe uma viagem com esse ID"
_LINHA_INEXISTENTE = "A linha não existe"
_LINHA_INATIVA = "A linha está desativada: as suas viagens já não se criam nem se mudam"
_VIAGEM_INATIVA = "A viagem está desativada e já não se altera"
_HORAS_E_PARAGENS = "As horas têm de ser uma por paragem da linha, pela ordem da sequência"

_SQL_LINHA_PARA_PARTILHA = "SELECT id, ativa FROM linhas WHERE id = %s FOR SHARE"
_SQL_NUMERO_DE_PARAGENS = "SELECT count(*) AS n FROM linha_paragens WHERE linha_id = %s"
_COLUNAS_VIAGEM = "id, linha_id, tipo_dia_id, partida_min, capacidade, ativa"
_SQL_INSERIR_VIAGEM = (
    "INSERT INTO viagens (id, linha_id, tipo_dia_id, partida_min, capacidade)"
    " VALUES (%s, %s, %s, %s, %s)"
    " ON CONFLICT (id) DO NOTHING RETURNING " + _COLUNAS_VIAGEM
)
_SQL_INSERIR_HORA = (
    "INSERT INTO viagem_horas (viagem_id, linha_id, ordem, minutos) VALUES (%s, %s, %s, %s)"
)
_SQL_VIAGEM_PARA_ESCRITA = (
    "SELECT " + _COLUNAS_VIAGEM + " FROM viagens WHERE id = %s FOR UPDATE"
)
_SQL_HORAS_DA_VIAGEM = "SELECT minutos FROM viagem_horas WHERE viagem_id = %s ORDER BY ordem"
_SQL_MUDAR_VIAGEM = (
    "UPDATE viagens SET tipo_dia_id = %s, partida_min = %s, capacidade = %s WHERE id = %s"
    " RETURNING "
    + _COLUNAS_VIAGEM
)
_SQL_MUDAR_HORA = "UPDATE viagem_horas SET minutos = %s WHERE viagem_id = %s AND ordem = %s"
_SQL_DESATIVAR_VIAGEM = (
    "UPDATE viagens SET ativa = FALSE WHERE id = %s RETURNING " + _COLUNAS_VIAGEM
)


def _viagem_do_staff(viagem, horas) -> dict:
    """A viagem como o staff a vê, com as horas (minutos desde o início do dia) pela ordem."""
    return {
        "id": viagem["id"],
        "linha_id": viagem["linha_id"],
        "tipo_dia_id": viagem["tipo_dia_id"],
        "capacidade": viagem["capacidade"],
        "ativa": viagem["ativa"],
        "horas": list(horas),
    }


def _horas_da_viagem_em_memoria(viagem) -> list[int]:
    return [h["minutos"] for h in sorted(viagem["horas"], key=lambda h: h["ordem"])]


def _viagem_em_memoria(viagem_id: str):
    viagem = next((v for v in dados.VIAGENS if v["id"] == viagem_id), None)
    if viagem is None:
        raise RecursoNaoEncontrado(VIAGEM_NAO_ENCONTRADA)
    return viagem


def _guardar_viagem_em_memoria(viagem) -> None:
    """Põe a viagem numa lista nova (acrescenta ou substitui), sem mexer na que lá está."""
    if any(v["id"] == viagem["id"] for v in dados.VIAGENS):
        dados.VIAGENS = [viagem if v["id"] == viagem["id"] else v for v in dados.VIAGENS]
    else:
        dados.VIAGENS = [*dados.VIAGENS, viagem]


def _viagem_em_memoria_com(viagem, tipo_dia_id, horas):
    """A viagem com o tipo de dia e as horas (minutos), nas paragens da sequência da linha."""
    paragens = dados.PARAGENS_POR_LINHA[viagem["linha_id"]]
    return {
        **viagem,
        "tipo_dia_id": tipo_dia_id,
        "partida_min": horas[0],
        "horas": [
            {"paragem_id": p["id"], "ordem": p["ordem"], "minutos": m}
            for p, m in zip(paragens, horas, strict=True)
        ],
    }


def criar_viagem(nova):
    """RF-17: cria uma viagem ativa na linha, com uma hora por paragem da sequência.

    A linha e o tipo de dia têm de existir (DadosInvalidos), as horas têm de ser tantas como as
    paragens (DadosInvalidos), a linha tem de estar ativa e o ID de ser novo (Conflito). A
    capacidade (RF-40) é a dada pelo staff ou a por omissão (80). Devolve a viagem com as horas.
    """
    url = _url_base_dados()
    capacidade = nova.get("capacidade", dados.CAPACIDADE_OMISSAO)
    campos_novos = ["horas", "linha_id", "tipo_dia_id"]
    if "capacidade" in nova:
        campos_novos.insert(0, "capacidade")
    if not url:
        with _TRINCO_REDE:
            linha = next((li for li in dados.LINHAS if li["id"] == nova["linha_id"]), None)
            if linha is None:
                raise DadosInvalidos(_LINHA_INEXISTENTE)
            if not any(t["id"] == nova["tipo_dia_id"] for t in dados.TIPOS_DIA):
                raise DadosInvalidos(_TIPO_DIA_INEXISTENTE)
            if len(nova["horas"]) != len(dados.PARAGENS_POR_LINHA[linha["id"]]):
                raise DadosInvalidos(_HORAS_E_PARAGENS)
            if not linha["ativa"]:
                raise Conflito(_LINHA_INATIVA)
            if any(v["id"] == nova["id"] for v in dados.VIAGENS):
                raise Conflito(_VIAGEM_JA_EXISTE)
            viagem = _viagem_em_memoria_com(
                {
                    "id": nova["id"],
                    "linha_id": linha["id"],
                    "capacidade": capacidade,
                    "ativa": True,
                },
                nova["tipo_dia_id"],
                nova["horas"],
            )
            _depois_de_alterar_horario(
                None,
                "viagem_criada",
                viagem_id=viagem["id"],
                linha_id=viagem["linha_id"],
                tipo_dia_id=viagem["tipo_dia_id"],
                campos=campos_novos,
            )
            _guardar_viagem_em_memoria(viagem)
        return _viagem_do_staff(viagem, nova["horas"])
    with psycopg.connect(url, row_factory=dict_row) as ligacao, ligacao.transaction():
        # FOR SHARE na linha: a sequência não se substitui enquanto esta viagem se cria
        linha = ligacao.execute(_SQL_LINHA_PARA_PARTILHA, (nova["linha_id"],)).fetchone()
        if linha is None:
            raise DadosInvalidos(_LINHA_INEXISTENTE)
        if ligacao.execute(_SQL_TIPO_DIA_EXISTE, (nova["tipo_dia_id"],)).fetchone() is None:
            raise DadosInvalidos(_TIPO_DIA_INEXISTENTE)
        paragens = ligacao.execute(_SQL_NUMERO_DE_PARAGENS, (linha["id"],)).fetchone()["n"]
        if len(nova["horas"]) != paragens:
            raise DadosInvalidos(_HORAS_E_PARAGENS)
        if not linha["ativa"]:
            raise Conflito(_LINHA_INATIVA)
        viagem = ligacao.execute(
            _SQL_INSERIR_VIAGEM,
            (nova["id"], linha["id"], nova["tipo_dia_id"], nova["horas"][0], capacidade),
        ).fetchone()
        if viagem is None:
            raise Conflito(_VIAGEM_JA_EXISTE)
        with ligacao.cursor() as cursor:
            cursor.executemany(
                _SQL_INSERIR_HORA,
                [(viagem["id"], linha["id"], ordem, m) for ordem, m in enumerate(nova["horas"], 1)],
            )
        _depois_de_alterar_horario(
            ligacao,
            "viagem_criada",
            viagem_id=viagem["id"],
            linha_id=viagem["linha_id"],
            tipo_dia_id=viagem["tipo_dia_id"],
            campos=campos_novos,
        )
    return _viagem_do_staff(viagem, nova["horas"])


def _campos_da_viagem(atual, horas_atuais, alteracoes) -> list[str]:
    campos = []
    if "tipo_dia_id" in alteracoes and alteracoes["tipo_dia_id"] != atual["tipo_dia_id"]:
        campos.append("tipo_dia_id")
    if "horas" in alteracoes and alteracoes["horas"] != horas_atuais:
        campos.append("horas")
    if "capacidade" in alteracoes and alteracoes["capacidade"] != atual["capacidade"]:
        campos.append("capacidade")
    return campos


def alterar_viagem(viagem_id: str, alteracoes):
    """RF-17, RF-40: muda o tipo de dia, as horas (todas, de uma vez) e/ou a capacidade de uma
    viagem ativa.

    Devolve (viagem, se mudou); sem diferenças não escreve nem gera evento. Lança
    RecursoNaoEncontrado; DadosInvalidos (tipo de dia inexistente, horas em número diferente do
    das paragens); Conflito (viagem desativada, ou horas novas numa linha desativada).
    """
    url = _url_base_dados()
    if not url:
        with _TRINCO_REDE:
            atual = _viagem_em_memoria(viagem_id)
            if not atual["ativa"]:
                raise Conflito(_VIAGEM_INATIVA)
            horas_atuais = _horas_da_viagem_em_memoria(atual)
            if "tipo_dia_id" in alteracoes and not any(
                t["id"] == alteracoes["tipo_dia_id"] for t in dados.TIPOS_DIA
            ):
                raise DadosInvalidos(_TIPO_DIA_INEXISTENTE)
            if "horas" in alteracoes:
                if len(alteracoes["horas"]) != len(horas_atuais):
                    raise DadosInvalidos(_HORAS_E_PARAGENS)
                linha = next(li for li in dados.LINHAS if li["id"] == atual["linha_id"])
                if not linha["ativa"]:
                    raise Conflito(_LINHA_INATIVA)
            campos = _campos_da_viagem(atual, horas_atuais, alteracoes)
            if not campos:
                return _viagem_do_staff(atual, horas_atuais), False
            horas = alteracoes.get("horas", horas_atuais)
            viagem = _viagem_em_memoria_com(
                atual, alteracoes.get("tipo_dia_id", atual["tipo_dia_id"]), horas
            )
            viagem["capacidade"] = alteracoes.get("capacidade", atual["capacidade"])
            _depois_de_alterar_horario(
                None,
                "viagem_alterada",
                viagem_id=viagem_id,
                linha_id=viagem["linha_id"],
                tipo_dia_id=viagem["tipo_dia_id"],
                campos=campos,
            )
            _guardar_viagem_em_memoria(viagem)
        return _viagem_do_staff(viagem, horas), True
    with psycopg.connect(url, row_factory=dict_row) as ligacao, ligacao.transaction():
        atual = ligacao.execute(_SQL_VIAGEM_PARA_ESCRITA, (viagem_id,)).fetchone()
        if atual is None:
            raise RecursoNaoEncontrado(VIAGEM_NAO_ENCONTRADA)
        if not atual["ativa"]:
            raise Conflito(_VIAGEM_INATIVA)
        horas_atuais = [
            r["minutos"] for r in ligacao.execute(_SQL_HORAS_DA_VIAGEM, (viagem_id,)).fetchall()
        ]
        if (
            "tipo_dia_id" in alteracoes
            and ligacao.execute(_SQL_TIPO_DIA_EXISTE, (alteracoes["tipo_dia_id"],)).fetchone()
            is None
        ):
            raise DadosInvalidos(_TIPO_DIA_INEXISTENTE)
        if "horas" in alteracoes:
            # FOR SHARE na linha: a sequência não se substitui enquanto as horas mudam
            linha = ligacao.execute(_SQL_LINHA_PARA_PARTILHA, (atual["linha_id"],)).fetchone()
            if len(alteracoes["horas"]) != len(horas_atuais):
                raise DadosInvalidos(_HORAS_E_PARAGENS)
            if not linha["ativa"]:
                raise Conflito(_LINHA_INATIVA)
        campos = _campos_da_viagem(atual, horas_atuais, alteracoes)
        if not campos:
            return _viagem_do_staff(atual, horas_atuais), False
        horas = alteracoes.get("horas", horas_atuais)
        viagem = ligacao.execute(
            _SQL_MUDAR_VIAGEM,
            (
                alteracoes.get("tipo_dia_id", atual["tipo_dia_id"]),
                horas[0],
                alteracoes.get("capacidade", atual["capacidade"]),
                viagem_id,
            ),
        ).fetchone()
        if "horas" in campos:
            with ligacao.cursor() as cursor:
                cursor.executemany(
                    _SQL_MUDAR_HORA, [(m, viagem_id, ordem) for ordem, m in enumerate(horas, 1)]
                )
        _depois_de_alterar_horario(
            ligacao,
            "viagem_alterada",
            viagem_id=viagem_id,
            linha_id=viagem["linha_id"],
            tipo_dia_id=viagem["tipo_dia_id"],
            campos=campos,
        )
    return _viagem_do_staff(viagem, horas), True


def desativar_viagem(viagem_id: str):
    """RF-17, A-15: desativa a viagem (nunca a apaga: o viagem_id está nas validações, na
    lotação e nas subscrições); devolve (viagem, se mudou).

    Desativar uma já inativa não muda nada (idempotente, RNF-03). Lança RecursoNaoEncontrado.
    """
    url = _url_base_dados()
    if not url:
        with _TRINCO_REDE:
            atual = _viagem_em_memoria(viagem_id)
            horas = _horas_da_viagem_em_memoria(atual)
            if not atual["ativa"]:
                return _viagem_do_staff(atual, horas), False
            viagem = {**atual, "ativa": False}
            _depois_de_alterar_horario(
                None,
                "viagem_desativada",
                viagem_id=viagem_id,
                linha_id=viagem["linha_id"],
                tipo_dia_id=viagem["tipo_dia_id"],
                campos=["ativa"],
            )
            _guardar_viagem_em_memoria(viagem)
        return _viagem_do_staff(viagem, horas), True
    with psycopg.connect(url, row_factory=dict_row) as ligacao, ligacao.transaction():
        atual = ligacao.execute(_SQL_VIAGEM_PARA_ESCRITA, (viagem_id,)).fetchone()
        if atual is None:
            raise RecursoNaoEncontrado(VIAGEM_NAO_ENCONTRADA)
        horas = [
            r["minutos"] for r in ligacao.execute(_SQL_HORAS_DA_VIAGEM, (viagem_id,)).fetchall()
        ]
        if not atual["ativa"]:
            return _viagem_do_staff(atual, horas), False
        viagem = ligacao.execute(_SQL_DESATIVAR_VIAGEM, (viagem_id,)).fetchone()
        _depois_de_alterar_horario(
            ligacao,
            "viagem_desativada",
            viagem_id=viagem_id,
            linha_id=viagem["linha_id"],
            tipo_dia_id=viagem["tipo_dia_id"],
            campos=["ativa"],
        )
    return _viagem_do_staff(viagem, horas), True


# ---- Leituras do staff para a gestão da rede (RF-15, RF-16, RF-17) ----
# Ao contrário das consultas públicas, incluem o que está desativado.


def listar_paragens_gestao() -> list[dict]:
    """RF-15: todas as paragens, ativas e inativas, por ID, como {id, nome, ativa}."""
    url = _url_base_dados()
    if not url:
        paragens = list(dados.PARAGENS)
    else:
        with psycopg.connect(url, row_factory=dict_row) as ligacao:
            paragens = ligacao.execute(
                "SELECT " + _COLUNAS_PARAGEM + " FROM paragens ORDER BY id"
            ).fetchall()
    return [
        {"id": p["id"], "nome": p["nome"], "ativa": p.get("ativa", True)}
        for p in sorted(paragens, key=lambda p: p["id"])
    ]


def listar_tipos_dia_gestao() -> dict:
    """RF-17: todos os tipos de dia (por ID) e todas as exceções do calendário (por data)."""
    url = _url_base_dados()
    if not url:
        tipos = [{"id": t["id"], "nome": t["nome"]} for t in dados.TIPOS_DIA]
        excecoes = [
            {
                "data": data,
                "tipo_dia_id": tipo_dia_id,
                "descricao": dados.DESCRICOES_EXCECOES.get(data, ""),
            }
            for data, tipo_dia_id in dados.CALENDARIO_EXCECOES.items()
        ]
    else:
        with psycopg.connect(url, row_factory=dict_row) as ligacao:
            tipos = ligacao.execute("SELECT id, nome FROM tipos_dia").fetchall()
            excecoes = ligacao.execute(
                "SELECT data, tipo_dia_id, descricao FROM calendario_excecoes"
            ).fetchall()
    return {
        "tipos_dia": sorted(tipos, key=lambda t: t["id"]),
        "excecoes": sorted(excecoes, key=lambda e: e["data"]),
    }


def listar_viagens_gestao(linha_id: str) -> list[dict]:
    """RF-17, RF-40: todas as viagens da linha (ativas e inativas, de todos os tipos de dia),
    pela partida e pelo ID, com as horas em minutos pela ordem. Lança RecursoNaoEncontrado."""
    url = _url_base_dados()
    if not url:
        if not any(linha["id"] == linha_id for linha in dados.LINHAS):
            raise RecursoNaoEncontrado(LINHA_NAO_ENCONTRADA)
        viagens = [
            _viagem_do_staff(v, _horas_da_viagem_em_memoria(v))
            | {"partida_min": v["partida_min"]}
            for v in dados.VIAGENS
            if v["linha_id"] == linha_id
        ]
    else:
        with psycopg.connect(url, row_factory=dict_row) as ligacao:
            existe = ligacao.execute("SELECT 1 FROM linhas WHERE id = %s", (linha_id,)).fetchone()
            if existe is None:
                raise RecursoNaoEncontrado(LINHA_NAO_ENCONTRADA)
            linhas = ligacao.execute(
                "SELECT " + _COLUNAS_VIAGEM + " FROM viagens WHERE linha_id = %s", (linha_id,)
            ).fetchall()
            horas = ligacao.execute(
                "SELECT viagem_id, minutos FROM viagem_horas WHERE linha_id = %s"
                " ORDER BY viagem_id, ordem",
                (linha_id,),
            ).fetchall()
        por_viagem: dict[str, list[int]] = {}
        for h in horas:
            por_viagem.setdefault(h["viagem_id"], []).append(h["minutos"])
        viagens = [
            _viagem_do_staff(v, por_viagem.get(v["id"], [])) | {"partida_min": v["partida_min"]}
            for v in linhas
        ]
    viagens.sort(key=lambda v: (v["partida_min"], v["id"]))
    for v in viagens:
        del v["partida_min"]
    return viagens


# ---- Lotação (RF-41, RF-42, RF-44) ----

_SQL_REGISTAR_EVENTO = (
    "INSERT INTO eventos_processados (id_evento) VALUES (%s)"
    " ON CONFLICT (id_evento) DO NOTHING RETURNING id_evento"
)
_SQL_VIAGEM_EXISTE = "SELECT 1 FROM viagens WHERE id = %s"
_SQL_SOMAR_OCUPACAO = (
    "INSERT INTO ocupacao_viagens (viagem_id, data_servico, ocupacao) VALUES (%s, %s, 1)"
    " ON CONFLICT (viagem_id, data_servico)"
    " DO UPDATE SET ocupacao = ocupacao_viagens.ocupacao + 1"
)
_SQL_CAPACIDADE_E_OCUPACAO = (
    "SELECT v.capacidade, coalesce(o.ocupacao, 0) AS ocupacao FROM viagens v"
    " LEFT JOIN ocupacao_viagens o ON o.viagem_id = v.id AND o.data_servico = %s"
    " WHERE v.id = %s"
)

# Resultados de contar_validacao
CONTADA = "contada"
REPETIDA = "repetida"
VIAGEM_DESCONHECIDA = "viagem_desconhecida"

_TRINCO_LOTACAO = threading.Lock()


def contar_validacao(id_evento: str, viagem_id: str, data_servico: date) -> str:
    """RF-41, RF-44: conta uma validação aceite na ocupação da viagem nesse dia de serviço.

    Numa só transação: regista o id_evento (ON CONFLICT DO NOTHING) e, só se a linha for nova,
    soma 1 à ocupação (upsert). Devolve CONTADA, REPETIDA (o evento já tinha sido tratado: nada
    muda) ou VIAGEM_DESCONHECIDA (o evento fica registado como tratado e a ocupação não muda).
    O commit acontece à saída: quem consome só confirma a mensagem depois de esta função voltar.
    """
    url = _url_base_dados()
    if not url:
        with _TRINCO_LOTACAO:
            if id_evento in dados.EVENTOS_PROCESSADOS:
                return REPETIDA
            dados.EVENTOS_PROCESSADOS.add(id_evento)
            if not any(v["id"] == viagem_id for v in dados.VIAGENS):
                return VIAGEM_DESCONHECIDA
            chave = (viagem_id, data_servico)
            dados.OCUPACAO = {**dados.OCUPACAO, chave: dados.OCUPACAO.get(chave, 0) + 1}
            return CONTADA
    with psycopg.connect(url) as ligacao, ligacao.transaction():
        if ligacao.execute(_SQL_REGISTAR_EVENTO, (id_evento,)).fetchone() is None:
            return REPETIDA
        if ligacao.execute(_SQL_VIAGEM_EXISTE, (viagem_id,)).fetchone() is None:
            return VIAGEM_DESCONHECIDA
        ligacao.execute(_SQL_SOMAR_OCUPACAO, (viagem_id, data_servico))
        return CONTADA


def obter_ocupacao(viagem_id: str, data_servico: date) -> dict:
    """RF-42: capacidade, ocupação e lugares disponíveis de uma viagem num dia de serviço.

    Viagem inexistente: RecursoNaoEncontrado. Uma viagem desativada consulta-se na mesma (nada se
    apaga, A-15). `disponivel` nunca é negativo; a `percentagem` pode passar de 100 (a ocupação
    é uma estimativa a partir das validações).
    """
    url = _url_base_dados()
    if not url:
        viagem = next((v for v in dados.VIAGENS if v["id"] == viagem_id), None)
        if viagem is None:
            raise RecursoNaoEncontrado(VIAGEM_NAO_ENCONTRADA)
        capacidade = viagem["capacidade"]
        ocupacao = dados.OCUPACAO.get((viagem_id, data_servico), 0)
    else:
        with psycopg.connect(url, row_factory=dict_row) as ligacao:
            linha = ligacao.execute(
                _SQL_CAPACIDADE_E_OCUPACAO, (data_servico, viagem_id)
            ).fetchone()
        if linha is None:
            raise RecursoNaoEncontrado(VIAGEM_NAO_ENCONTRADA)
        capacidade, ocupacao = linha["capacidade"], linha["ocupacao"]
    return {
        "viagem_id": viagem_id,
        "data": data_servico.isoformat(),
        "capacidade": capacidade,
        "ocupacao": ocupacao,
        "disponivel": max(0, capacidade - ocupacao),
        "percentagem": round(ocupacao * 100 / capacidade, 1),
    }
