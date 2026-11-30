"""Acesso aos dados dos bilhetes.

Usa o PostgreSQL quando a variável DATABASE_URL está definida (ambientes dev e prod).
Sem ela, usa os dados de exemplo de app/dados.py (testes unitários e pipeline).
"""

import os

import psycopg
from psycopg.rows import dict_row

from app import dados

# Validade mínima de um passe: só os passes têm viagens ilimitadas (RF-21, A-01)
MIN_MINUTOS_PASSE = 1440


class DadosInvalidos(Exception):
    """RF-21: pedido com dados inválidos (422); a mensagem não repete os valores."""

    def __init__(self, mensagem: str):
        super().__init__(mensagem)
        self.mensagem = mensagem


class TipoNaoEncontrado(Exception):
    """RF-21: não há tipo de bilhete com esse ID (404)."""


class TipoJaExiste(Exception):
    """RF-21: já há um tipo de bilhete com esse ID (409)."""


def _url_base_dados():
    return os.getenv("DATABASE_URL")


def obter_tipos_bilhete_ativos():
    """Devolve os tipos de bilhete ativos para venda, do mais barato para o mais caro."""
    url = _url_base_dados()
    if not url:
        ativos = [tipo for tipo in dados.TIPOS_BILHETE if tipo["ativo"]]
        return sorted(ativos, key=lambda tipo: (tipo["preco_centimos"], tipo["id"]))
    with psycopg.connect(url, row_factory=dict_row) as ligacao:
        return ligacao.execute(
            """
            SELECT id, nome, preco_centimos, validade_tipo, validade_minutos,
                   viagens, condicoes, ativo
            FROM tipos_bilhete
            WHERE ativo
            ORDER BY preco_centimos, id
            """
        ).fetchall()


# Escrita dos tipos de bilhete pelo staff (RF-21)
#
# Cada escrita corre numa transação: bloqueia o tipo (PATCH e desativar), valida o tipo
# completo e escreve. Os campos chegam já validados no formato (app/tipos_bilhete.py). Os tipos
# nunca se apagam, desativam-se (A-15): não há DELETE. A tabela bilhetes nunca é tocada, e por
# isso o preço pago de um bilhete (preco_pago_centimos) não muda quando muda o preço do tipo.

# Lista fixa de colunas, juntada só a texto constante: os valores vão sempre em %s
_COLUNAS = (
    "id, nome, preco_centimos, validade_tipo, validade_minutos, viagens, condicoes, ativo"
)
_CAMPOS_EDITAVEIS = (
    "nome",
    "preco_centimos",
    "validade_tipo",
    "validade_minutos",
    "viagens",
    "condicoes",
)
# ON CONFLICT: um id repetido não devolve linha (409), mesmo com dois pedidos ao mesmo tempo
_SQL_INSERIR = (
    "INSERT INTO tipos_bilhete"
    " (id, nome, preco_centimos, validade_tipo, validade_minutos, viagens, condicoes)"
    " VALUES (%s, %s, %s, %s, %s, %s, %s)"
    " ON CONFLICT (id) DO NOTHING RETURNING " + _COLUNAS
)
_SQL_ALTERAR = (
    "UPDATE tipos_bilhete SET nome = %s, preco_centimos = %s, validade_tipo = %s,"
    " validade_minutos = %s, viagens = %s, condicoes = %s, alterado_em = now()"
    " WHERE id = %s RETURNING " + _COLUNAS
)
_SQL_DESATIVAR = (
    "UPDATE tipos_bilhete SET ativo = FALSE, alterado_em = now()"
    " WHERE id = %s RETURNING " + _COLUNAS
)
# FOR UPDATE: um PATCH e um desativar ao mesmo tempo não se sobrepõem
_SQL_LER_PARA_ESCRITA = "SELECT " + _COLUNAS + " FROM tipos_bilhete WHERE id = %s FOR UPDATE"


def _validar_coerencia(tipo) -> None:
    """RF-21: regras entre campos, sobre o tipo completo (no PATCH, já junto)."""
    minutos = tipo["validade_minutos"]
    if tipo["validade_tipo"] == "minutos" and minutos is None:
        raise DadosInvalidos("Falta validade_minutos: é obrigatória com validade_tipo minutos")
    if tipo["validade_tipo"] == "mes_civil" and minutos is not None:
        raise DadosInvalidos("validade_minutos só se usa com validade_tipo minutos")
    if tipo["viagens"] is None and minutos is not None and minutos < MIN_MINUTOS_PASSE:
        raise DadosInvalidos(
            "Viagens ilimitadas só nos passes: validade_tipo mes_civil ou validade_minutos "
            f"de pelo menos {MIN_MINUTOS_PASSE}"
        )


def _em_memoria(tipo_id: str):
    tipo = next((t for t in dados.TIPOS_BILHETE if t["id"] == tipo_id), None)
    if tipo is None:
        raise TipoNaoEncontrado
    return tipo


def _guardar_em_memoria(tipo) -> None:
    """Põe o tipo em dados.TIPOS_BILHETE numa lista nova, sem mexer nos dicionários que lá
    estão (podem ser os dados de exemplo)."""
    if any(t["id"] == tipo["id"] for t in dados.TIPOS_BILHETE):
        dados.TIPOS_BILHETE = [tipo if t["id"] == tipo["id"] else t for t in dados.TIPOS_BILHETE]
    else:
        dados.TIPOS_BILHETE = [*dados.TIPOS_BILHETE, tipo]


def _ler_para_escrita(ligacao, tipo_id: str):
    """Lê e bloqueia o tipo até ao fim da transação."""
    tipo = ligacao.execute(_SQL_LER_PARA_ESCRITA, (tipo_id,)).fetchone()
    if tipo is None:
        raise TipoNaoEncontrado
    return tipo


def _valores(tipo):
    """Valores das colunas editáveis, pela ordem de _SQL_ALTERAR (e de _SQL_INSERIR, sem o id)."""
    return tuple(tipo[campo] for campo in _CAMPOS_EDITAVEIS)


def criar_tipo_bilhete(novo):
    """RF-21: cria um tipo de bilhete ativo e devolve-o.

    `novo` traz id, nome, preco_centimos, validade_tipo, validade_minutos, viagens e condicoes.
    Lança DadosInvalidos se as regras entre campos falharem e TipoJaExiste se o id já existir
    (também se estiver desativado: os IDs nunca se reutilizam).
    """
    _validar_coerencia(novo)
    url = _url_base_dados()
    if not url:
        if any(t["id"] == novo["id"] for t in dados.TIPOS_BILHETE):
            raise TipoJaExiste
        tipo = {
            "id": novo["id"],
            **{campo: novo[campo] for campo in _CAMPOS_EDITAVEIS},
            "ativo": True,
        }
        _guardar_em_memoria(tipo)
        return tipo
    with psycopg.connect(url, row_factory=dict_row) as ligacao, ligacao.transaction():
        tipo = ligacao.execute(_SQL_INSERIR, (novo["id"], *_valores(novo))).fetchone()
        if tipo is None:
            raise TipoJaExiste
    return tipo


def alterar_tipo_bilhete(tipo_id: str, alteracoes):
    """RF-21: altera os campos enviados de um tipo (ativo ou não) e devolve-o.

    As regras aplicam-se ao tipo já junto com as alterações. Nunca muda o ativo nem os
    bilhetes já comprados. Lança TipoNaoEncontrado ou DadosInvalidos.
    """
    url = _url_base_dados()
    if not url:
        tipo = {**_em_memoria(tipo_id), **alteracoes}
        _validar_coerencia(tipo)
        _guardar_em_memoria(tipo)
        return tipo
    with psycopg.connect(url, row_factory=dict_row) as ligacao, ligacao.transaction():
        tipo = {**_ler_para_escrita(ligacao, tipo_id), **alteracoes}
        _validar_coerencia(tipo)
        alterado = ligacao.execute(_SQL_ALTERAR, (*_valores(tipo), tipo_id)).fetchone()
    return alterado


def desativar_tipo_bilhete(tipo_id: str):
    """RF-21: tira o tipo das novas vendas; devolve (tipo, se mudou).

    Desativar um já desativado não muda nada nem dá erro (idempotente): devolve-o tal como
    está, sem escrever. O tipo nunca se apaga (A-15) e os bilhetes já emitidos não mudam.
    Lança TipoNaoEncontrado.
    """
    url = _url_base_dados()
    if not url:
        atual = _em_memoria(tipo_id)
        if not atual["ativo"]:
            return atual, False
        tipo = {**atual, "ativo": False}
        _guardar_em_memoria(tipo)
        return tipo, True
    with psycopg.connect(url, row_factory=dict_row) as ligacao, ligacao.transaction():
        atual = _ler_para_escrita(ligacao, tipo_id)
        if not atual["ativo"]:
            return atual, False
        tipo = ligacao.execute(_SQL_DESATIVAR, (tipo_id,)).fetchone()
    return tipo, True
