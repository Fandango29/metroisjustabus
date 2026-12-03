"""Acesso aos dados dos bilhetes.

Usa o PostgreSQL quando a variável DATABASE_URL está definida (ambientes dev e prod).
Sem ela, usa os dados de exemplo de app/dados.py (testes unitários e pipeline).
"""

import logging
import os
import threading
import uuid
from datetime import UTC, datetime
from typing import NamedTuple

import psycopg
from psycopg import errors
from psycopg.rows import dict_row

from app import bilhetes, dados, envelope, eventos, pagamento

logger = logging.getLogger(__name__)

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


class TipoInativo(Exception):
    """RF-22: o tipo de bilhete existe, mas foi desativado para novas vendas (409)."""


class ChaveReutilizada(Exception):
    """RF-23: a chave de idempotência do passageiro já foi usada noutro pedido de compra (409)."""


class CodigoIndisponivel(Exception):
    """RF-26: não se conseguiu um código livre em TENTATIVAS_CODIGO tentativas."""


class BilheteNaoEncontrado(Exception):
    """RF-24: o passageiro não tem um bilhete com esse ID (404). Também quando o bilhete é de
    outro passageiro: a resposta não revela que existe."""


class ChaveValidacaoReutilizada(Exception):
    """RF-33: a chave de idempotência do validador já foi usada noutro pedido de validação
    (409)."""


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


# Compra de bilhetes pelo passageiro (RF-22, RF-23, RNF-03)
#
# Tudo numa transação: procura a chave do passageiro, lê o tipo (FOR SHARE: um desativar ou um
# PATCH, que usam FOR UPDATE, esperam pelo fim da compra, e por isso o preço pago é o lido aqui),
# cobra (pagamento simulado, A-10), insere e chama _depois_de_emitir antes do commit. A
# idempotência é garantida pela restrição UNIQUE (passageiro_id, chave_idempotencia) com
# INSERT ... ON CONFLICT DO NOTHING: dois pedidos iguais ao mesmo tempo nunca criam dois
# bilhetes, e o que perde recebe o bilhete do outro (sem erro 500).

TENTATIVAS_CODIGO = 5
_RESTRICAO_CODIGO = "bilhetes_codigo_key"  # nome que o PostgreSQL dá ao UNIQUE de codigo
_COLUNAS_BILHETE = (
    "id, codigo, tipo_id, passageiro_id, estado, viagens_restantes, preco_pago_centimos,"
    " chave_idempotencia, comprado_em, inicio_validade, fim_validade, primeira_validacao_em"
)
_SQL_BILHETE_POR_CHAVE = (
    "SELECT " + _COLUNAS_BILHETE + " FROM bilhetes"
    " WHERE passageiro_id = %s AND chave_idempotencia = %s"
)
_SQL_TIPO_PARA_VENDA = "SELECT " + _COLUNAS + " FROM tipos_bilhete WHERE id = %s FOR SHARE"
_SQL_EMITIR = (
    "INSERT INTO bilhetes (codigo, tipo_id, passageiro_id, estado, viagens_restantes,"
    " preco_pago_centimos, chave_idempotencia, comprado_em, inicio_validade, fim_validade,"
    " primeira_validacao_em) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)"
    " ON CONFLICT (passageiro_id, chave_idempotencia) DO NOTHING"
    " RETURNING " + _COLUNAS_BILHETE
)

# Sem base de dados, o trinco faz o papel da restrição UNIQUE entre threads
_TRINCO_MEMORIA = threading.Lock()


def _depois_de_emitir(ligacao, bilhete) -> None:
    """RF-22: ponto único onde se escreve o evento BilheteEmitido no outbox (#59).

    É chamado uma vez por bilhete novo, dentro da transação da compra e antes do commit, com o
    bilhete já escrito. `ligacao` é a ligação dessa transação (None em memória): se a transação
    falhar, não fica nem o bilhete nem o evento. Nunca é chamado numa compra repetida (RF-23)
    nem quando o pagamento falha. O evento segue docs/convencao-eventos.md, com o
    correlation_id do pedido; a publicação no RabbitMQ é do relay (app/relay.py).
    """
    envelope.escrever_no_outbox(ligacao, eventos.bilhete_emitido(bilhete))


def _repeticao(existente, tipo_id: str):
    """RF-23: a mesma chave do mesmo passageiro devolve o bilhete já criado, se o pedido for o
    mesmo (o mesmo tipo); com outro tipo é um pedido diferente (ChaveReutilizada)."""
    if existente["tipo_id"] != tipo_id:
        raise ChaveReutilizada
    return existente, False


def _tipo_a_venda(tipo):
    """RF-22: só se compram tipos que existem e estão ativos."""
    if tipo is None:
        raise TipoNaoEncontrado
    if not tipo["ativo"]:
        raise TipoInativo
    return tipo


def _valores_bilhete(codigo: str, tipo, passageiro_id: str, chave: str, comprado_em):
    """Valores pela ordem de _SQL_EMITIR: o preço pago, as viagens e a validade vêm do tipo
    nesta compra (A-01: nos bilhetes com viagens, a validade começa na compra; nos passes fica
    vazia até à primeira validação, RF-34). Ainda sem nenhuma validação."""
    inicio, fim = bilhetes.validade_na_compra(tipo, comprado_em)
    return (
        codigo,
        tipo["id"],
        passageiro_id,
        bilhetes.ESTADO_INICIAL,
        tipo["viagens"],
        tipo["preco_centimos"],
        chave,
        comprado_em,
        inicio,
        fim,
        None,
    )


def _codigo_repetido() -> None:
    logger.warning("código de bilhete repetido: a gerar outro")


def _inserir(ligacao, tipo, passageiro_id: str, chave: str, comprado_em):
    """Insere o bilhete; devolve None se a chave já existir (outro pedido igual ganhou).

    Cada tentativa corre num savepoint: um código repetido (UNIQUE de codigo) só desfaz essa
    tentativa, e gera-se outro código. Outra violação não se esconde.
    """
    for _ in range(TENTATIVAS_CODIGO):
        codigo = bilhetes.gerar_codigo()
        valores = _valores_bilhete(codigo, tipo, passageiro_id, chave, comprado_em)
        try:
            with ligacao.transaction():
                return ligacao.execute(_SQL_EMITIR, valores).fetchone()
        except errors.UniqueViolation as erro:
            if erro.diag.constraint_name != _RESTRICAO_CODIGO:
                raise
            _codigo_repetido()
    raise CodigoIndisponivel


def _comprar_em_memoria(passageiro_id: str, chave: str, tipo_id: str, simular_falha: bool):
    existente = next(
        (
            b
            for b in dados.BILHETES
            if b["passageiro_id"] == passageiro_id and b["chave_idempotencia"] == chave
        ),
        None,
    )
    if existente is not None:
        return _repeticao(dict(existente), tipo_id)
    tipo = _tipo_a_venda(next((t for t in dados.TIPOS_BILHETE if t["id"] == tipo_id), None))
    pagamento.cobrar(tipo["preco_centimos"], simular_falha)
    usados = {b["codigo"] for b in dados.BILHETES}
    for _ in range(TENTATIVAS_CODIGO):
        codigo = bilhetes.gerar_codigo()
        if codigo not in usados:
            break
        _codigo_repetido()
    else:
        raise CodigoIndisponivel
    colunas = [coluna.strip() for coluna in _COLUNAS_BILHETE.split(",")]
    valores = (
        len(dados.BILHETES) + 1,
        *_valores_bilhete(codigo, tipo, passageiro_id, chave, bilhetes.agora()),
    )
    bilhete = dict(zip(colunas, valores, strict=True))
    _depois_de_emitir(None, bilhete)
    dados.BILHETES = [*dados.BILHETES, bilhete]
    return dict(bilhete), True


def comprar_bilhete(passageiro_id: str, chave: str, tipo_id: str, simular_falha: bool = False):
    """RF-22, RF-23: compra um bilhete do tipo para o passageiro; devolve (bilhete, criado).

    `passageiro_id` é o sub do token. A mesma chave do mesmo passageiro com o mesmo tipo devolve
    o bilhete já criado (criado = False), mesmo que o tipo tenha sido desativado ou o preço
    mudado depois; com outro tipo lança ChaveReutilizada. Chaves de passageiros diferentes não
    colidem. Lança TipoNaoEncontrado, TipoInativo ou pagamento.PagamentoRecusado (nesse caso
    não fica nada escrito e a chave continua livre).
    """
    url = _url_base_dados()
    if not url:
        with _TRINCO_MEMORIA:
            return _comprar_em_memoria(passageiro_id, chave, tipo_id, simular_falha)
    with psycopg.connect(url, row_factory=dict_row) as ligacao, ligacao.transaction():
        existente = ligacao.execute(_SQL_BILHETE_POR_CHAVE, (passageiro_id, chave)).fetchone()
        if existente is not None:
            return _repeticao(existente, tipo_id)
        tipo = _tipo_a_venda(ligacao.execute(_SQL_TIPO_PARA_VENDA, (tipo_id,)).fetchone())
        pagamento.cobrar(tipo["preco_centimos"], simular_falha)
        bilhete = _inserir(ligacao, tipo, passageiro_id, chave, bilhetes.agora())
        if bilhete is None:
            # Um pedido igual em paralelo inseriu primeiro; em READ COMMITTED, esta leitura já
            # vê o commit dele (o ON CONFLICT esperou por ele)
            ganhou = ligacao.execute(_SQL_BILHETE_POR_CHAVE, (passageiro_id, chave)).fetchone()
            return _repeticao(ganhou, tipo_id)
        _depois_de_emitir(ligacao, bilhete)
    return bilhete, True


# Consulta dos bilhetes pelo passageiro (RF-24)
#
# Só leitura: o estado não se guarda, é calculado por bilhetes.calcular_estado na resposta (um
# bilhete que expirou não é escrito). Uma só consulta, com o nome do tipo por JOIN. O filtro é
# sempre o passageiro_id (o sub do token): o bilhete de outro passageiro não é encontrado. O
# passageiro_id e a chave de idempotência nunca são lidos. O índice do UNIQUE (passageiro_id,
# chave_idempotencia) começa pelo passageiro_id e serve este filtro.

_CAMPOS_CONSULTA = (
    "id",
    "codigo",
    "tipo_id",
    "tipo_nome",
    "viagens_restantes",
    "preco_pago_centimos",
    "comprado_em",
    "inicio_validade",
    "fim_validade",
    "primeira_validacao_em",
)
_SQL_BILHETES_DO_PASSAGEIRO = (
    "SELECT b.id, b.codigo, b.tipo_id, t.nome AS tipo_nome, b.viagens_restantes,"
    " b.preco_pago_centimos, b.comprado_em, b.inicio_validade, b.fim_validade,"
    " b.primeira_validacao_em"
    " FROM bilhetes AS b JOIN tipos_bilhete AS t ON t.id = b.tipo_id"
    " WHERE b.passageiro_id = %s"
)
# Do mais recente para o mais antigo; o id desempata as compras no mesmo instante
_SQL_LISTAR_DO_PASSAGEIRO = (
    _SQL_BILHETES_DO_PASSAGEIRO + " ORDER BY b.comprado_em DESC, b.id DESC"
)
_SQL_OBTER_DO_PASSAGEIRO = _SQL_BILHETES_DO_PASSAGEIRO + " AND b.id = %s"


def _do_passageiro_em_memoria(passageiro_id: str):
    """Os bilhetes do passageiro em dados.BILHETES, só com os campos da consulta (cópias)."""
    nomes = {t["id"]: t["nome"] for t in dados.TIPOS_BILHETE}
    return [
        {
            **{campo: b[campo] for campo in _CAMPOS_CONSULTA if campo != "tipo_nome"},
            "tipo_nome": nomes[b["tipo_id"]],
        }
        for b in dados.BILHETES
        if b["passageiro_id"] == passageiro_id
    ]


def listar_bilhetes_do_passageiro(passageiro_id: str):
    """RF-24: os bilhetes do passageiro, do mais recente para o mais antigo (pela compra).

    `passageiro_id` é o sub do token. Cada bilhete traz o nome do tipo (tipo_nome) e os dados
    de que calcular_estado precisa; nunca o passageiro_id nem a chave de idempotência.
    """
    url = _url_base_dados()
    if not url:
        # Compara-se em UTC: com o mesmo fuso, o Python compara horas de relógio
        return sorted(
            _do_passageiro_em_memoria(passageiro_id),
            key=lambda b: (b["comprado_em"].astimezone(UTC), b["id"]),
            reverse=True,
        )
    with psycopg.connect(url, row_factory=dict_row) as ligacao:
        return ligacao.execute(_SQL_LISTAR_DO_PASSAGEIRO, (passageiro_id,)).fetchall()


def obter_bilhete_do_passageiro(passageiro_id: str, bilhete_id: int):
    """RF-24: um bilhete do passageiro, com os campos de listar_bilhetes_do_passageiro.

    Lança BilheteNaoEncontrado se não existir ou for de outro passageiro (sem distinguir).
    """
    url = _url_base_dados()
    if not url:
        bilhete = next(
            (b for b in _do_passageiro_em_memoria(passageiro_id) if b["id"] == bilhete_id), None
        )
    else:
        with psycopg.connect(url, row_factory=dict_row) as ligacao:
            bilhete = ligacao.execute(
                _SQL_OBTER_DO_PASSAGEIRO, (passageiro_id, bilhete_id)
            ).fetchone()
    if bilhete is None:
        raise BilheteNaoEncontrado
    return bilhete


# Validação dos bilhetes (RF-30 a RF-34, A-03, RNF-03, #86)
#
# Uma transação por pedido. A primeira coisa é ler o bilhete pelo código com FOR UPDATE: dois
# pedidos sobre o mesmo bilhete ficam em série (o segundo decide já com a viagem gasta pelo
# primeiro). Só depois do bloqueio se procura a chave do validador e se decide
# (bilhetes.decidir_validacao). A idempotência (RF-33) vem do UNIQUE (validador_id,
# chave_idempotencia) com INSERT ... ON CONFLICT DO NOTHING: a mesma chave em bilhetes
# diferentes, ao mesmo tempo, nunca cria duas validações. O UNIQUE (bilhete_id, viagem_id,
# data_servico) é a segunda barreira. As recusadas e a revalidação (A-03) não escrevem nada. A
# validação insere-se antes de atualizar o bilhete: um conflito na chave não deixa nada escrito.


class ResultadoValidacao(NamedTuple):
    """RF-32: o resultado de validar_bilhete.

    `validacao` é a validação registada (a nova, ou a da repetição); None nas recusadas e na
    revalidação. `bilhete` é o bilhete depois da validação (None se o código não existe; a
    resposta só o mostra nas aceites, validacao.resposta). `instante` é o
    da validação (o da repetição é o da validação registada). `nova` diz se se escreveu agora.
    """

    decisao: bilhetes.Decisao
    validacao: dict | None
    bilhete: dict | None
    instante: datetime
    nova: bool


_COLUNAS_VALIDACAO = (
    "id, bilhete_id, tipo_bilhete_id, validador_id, chave_idempotencia, linha_id, viagem_id,"
    " data_servico, paragem_id, validado_em, consumiu_viagem"
)
_SQL_BILHETE_PARA_VALIDAR = (
    "SELECT " + _COLUNAS_BILHETE + " FROM bilhetes WHERE codigo = %s FOR UPDATE"
)
_SQL_VALIDACAO_POR_CHAVE = (
    "SELECT " + _COLUNAS_VALIDACAO + " FROM validacoes"
    " WHERE validador_id = %s AND chave_idempotencia = %s"
)
_SQL_JA_VALIDADO = (
    "SELECT 1 FROM validacoes WHERE bilhete_id = %s AND viagem_id = %s AND data_servico = %s"
)
_SQL_VALIDADE_DO_TIPO = "SELECT validade_tipo, validade_minutos FROM tipos_bilhete WHERE id = %s"
_SQL_REGISTAR_VALIDACAO = (
    "INSERT INTO validacoes (bilhete_id, tipo_bilhete_id, validador_id, chave_idempotencia,"
    " linha_id, viagem_id, data_servico, paragem_id, validado_em, consumiu_viagem)"
    " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)"
    " ON CONFLICT DO NOTHING RETURNING " + _COLUNAS_VALIDACAO
)
# A coluna estado nunca se toca: o estado é sempre calculado (RF-25)
_SQL_ATUALIZAR_BILHETE = (
    "UPDATE bilhetes SET viagens_restantes = %s, inicio_validade = %s, fim_validade = %s,"
    " primeira_validacao_em = %s WHERE id = %s RETURNING " + _COLUNAS_BILHETE
)
_CAMPOS_PEDIDO = ("linha_id", "viagem_id", "data_servico", "paragem_id")


def _depois_de_validar(ligacao, validacao) -> None:
    """RF-34: ponto único onde se escreve o evento BilheteValidado no outbox (#86).

    É chamado uma vez por validação aceite nova, dentro da transação da validação e antes do
    commit, com a validação e o bilhete já escritos. `ligacao` é a ligação dessa transação
    (None em memória). Nunca é chamado numa recusada, numa repetição (RF-33) nem numa
    revalidação (A-03).
    """
    envelope.escrever_no_outbox(ligacao, eventos.bilhete_validado(validacao))


def _mesmo_pedido(existente, bilhete, pedido) -> bool:
    """RF-33: a validação registada com a chave é deste pedido (o mesmo bilhete, viagem,
    paragem e instante)?"""
    if bilhete is None or existente["bilhete_id"] != bilhete["id"]:
        return False
    if any(existente[campo] != pedido[campo] for campo in _CAMPOS_PEDIDO):
        return False
    # Em UTC: com o mesmo fuso, o Python compara horas de relógio
    return existente["validado_em"].astimezone(UTC) == pedido["instante"].astimezone(UTC)


def _repeticao_validacao(existente, bilhete, pedido) -> ResultadoValidacao:
    """RF-33: a mesma chave com o mesmo pedido devolve a validação já registada, sem escrever;
    com outro pedido é ChaveValidacaoReutilizada."""
    if not _mesmo_pedido(existente, bilhete, pedido):
        raise ChaveValidacaoReutilizada
    decisao = bilhetes.Decisao(bilhetes.ACEITE, None, None, False)
    return ResultadoValidacao(decisao, existente, bilhete, existente["validado_em"], False)


def _valores_validacao(bilhete, validador_id: str, chave: str, pedido, decisao):
    """Valores pela ordem de _SQL_REGISTAR_VALIDACAO."""
    return (
        bilhete["id"],
        bilhete["tipo_id"],
        validador_id,
        chave,
        pedido["linha_id"],
        pedido["viagem_id"],
        pedido["data_servico"],
        pedido["paragem_id"],
        pedido["instante"],
        "viagens_restantes" in decisao.alteracoes,
    )


def _sem_escrita(decisao, bilhete, pedido) -> ResultadoValidacao:
    """Recusada ou revalidação: nada escrito, o bilhete fica como estava."""
    return ResultadoValidacao(decisao, None, bilhete, pedido["instante"], False)


def _validar_em_memoria(validador_id: str, chave: str, pedido) -> ResultadoValidacao:
    codigo = pedido["codigo"]
    bilhete = next((dict(b) for b in dados.BILHETES if codigo and b["codigo"] == codigo), None)
    existente = next(
        (
            dict(v)
            for v in dados.VALIDACOES
            if v["validador_id"] == validador_id and v["chave_idempotencia"] == chave
        ),
        None,
    )
    if existente is not None:
        return _repeticao_validacao(existente, bilhete, pedido)
    ja_validado, tipo = False, None
    if bilhete is not None:
        ja_validado = any(
            v["bilhete_id"] == bilhete["id"]
            and v["viagem_id"] == pedido["viagem_id"]
            and v["data_servico"] == pedido["data_servico"]
            for v in dados.VALIDACOES
        )
        tipo = next(t for t in dados.TIPOS_BILHETE if t["id"] == bilhete["tipo_id"])
    decisao = bilhetes.decidir_validacao(bilhete, tipo, pedido["instante"], ja_validado)
    if decisao.alteracoes is None:
        return _sem_escrita(decisao, bilhete, pedido)
    colunas = [coluna.strip() for coluna in _COLUNAS_VALIDACAO.split(",")]
    valores = (uuid.uuid4(), *_valores_validacao(bilhete, validador_id, chave, pedido, decisao))
    validacao = dict(zip(colunas, valores, strict=True))
    atualizado = {**bilhete, **decisao.alteracoes}
    _depois_de_validar(None, validacao)
    dados.VALIDACOES = [*dados.VALIDACOES, validacao]
    dados.BILHETES = [atualizado if b["id"] == bilhete["id"] else b for b in dados.BILHETES]
    return ResultadoValidacao(decisao, dict(validacao), dict(atualizado), pedido["instante"], True)


def validar_bilhete(validador_id: str, chave: str, pedido) -> ResultadoValidacao:
    """RF-30 a RF-34, A-03: decide e regista a validação pedida pelo validador.

    `validador_id` é o sub do token; `pedido` vem de validacao.ler_pedido (codigo None: fora
    do formato, inexistente). A mesma chave do mesmo validador com o mesmo pedido devolve a
    validação já registada (nova = False), também com pedidos ao mesmo tempo; com outro pedido
    lança ChaveValidacaoReutilizada. Uma aceite nova atualiza o bilhete e escreve o
    BilheteValidado no outbox, na mesma transação.
    """
    url = _url_base_dados()
    if not url:
        with _TRINCO_MEMORIA:
            return _validar_em_memoria(validador_id, chave, pedido)
    with psycopg.connect(url, row_factory=dict_row) as ligacao, ligacao.transaction():
        bilhete = None
        if pedido["codigo"] is not None:
            bilhete = ligacao.execute(_SQL_BILHETE_PARA_VALIDAR, (pedido["codigo"],)).fetchone()
        existente = ligacao.execute(_SQL_VALIDACAO_POR_CHAVE, (validador_id, chave)).fetchone()
        if existente is not None:
            return _repeticao_validacao(existente, bilhete, pedido)
        ja_validado, tipo = False, None
        if bilhete is not None:
            ja_validado = (
                ligacao.execute(
                    _SQL_JA_VALIDADO,
                    (bilhete["id"], pedido["viagem_id"], pedido["data_servico"]),
                ).fetchone()
                is not None
            )
            tipo = ligacao.execute(_SQL_VALIDADE_DO_TIPO, (bilhete["tipo_id"],)).fetchone()
        decisao = bilhetes.decidir_validacao(bilhete, tipo, pedido["instante"], ja_validado)
        if decisao.alteracoes is None:
            return _sem_escrita(decisao, bilhete, pedido)
        validacao = ligacao.execute(
            _SQL_REGISTAR_VALIDACAO,
            _valores_validacao(bilhete, validador_id, chave, pedido, decisao),
        ).fetchone()
        if validacao is None:
            # A mesma chave noutro bilhete, em paralelo, ganhou (o ON CONFLICT esperou pelo
            # commit dela); o mesmo bilhete não chega aqui, porque está bloqueado
            ganhou = ligacao.execute(_SQL_VALIDACAO_POR_CHAVE, (validador_id, chave)).fetchone()
            if ganhou is None:
                raise ChaveValidacaoReutilizada
            return _repeticao_validacao(ganhou, bilhete, pedido)
        novo = {**bilhete, **decisao.alteracoes}
        atualizado = ligacao.execute(
            _SQL_ATUALIZAR_BILHETE,
            (
                novo["viagens_restantes"],
                novo["inicio_validade"],
                novo["fim_validade"],
                novo["primeira_validacao_em"],
                bilhete["id"],
            ),
        ).fetchone()
        _depois_de_validar(ligacao, validacao)
    return ResultadoValidacao(decisao, validacao, atualizado, pedido["instante"], True)


# Consulta da atividade de validação pelo staff (RF-35)
#
# Só leitura, com filtros opcionais por bilhete, linha, viagem e período (validado_em, com o
# fim exclusivo). Do mais recente para o mais antigo; o id desempata. Paginação por limite e
# página: lê-se limite + 1 linhas para saber se há página seguinte, sem COUNT. As colunas são
# uma lista fixa, sem o validador_id nem a chave (e a tabela não tem o código do bilhete).

_COLUNAS_ATIVIDADE = (
    "id, bilhete_id, tipo_bilhete_id, linha_id, viagem_id, data_servico, paragem_id, validado_em"
)
# Cada filtro junta só texto constante; os valores vão sempre em %s
_CONDICOES_ATIVIDADE = {
    "bilhete_id": "bilhete_id = %s",
    "linha_id": "linha_id = %s",
    "viagem_id": "viagem_id = %s",
    "desde": "validado_em >= %s",
    "ate": "validado_em < %s",
}


def _na_atividade(validacao, filtros) -> bool:
    """A mesma regra das _CONDICOES_ATIVIDADE, em memória (instantes comparados em UTC)."""
    for campo in ("bilhete_id", "linha_id", "viagem_id"):
        if filtros[campo] is not None and validacao[campo] != filtros[campo]:
            return False
    instante = validacao["validado_em"].astimezone(UTC)
    if filtros["desde"] is not None and instante < filtros["desde"].astimezone(UTC):
        return False
    return filtros["ate"] is None or instante < filtros["ate"].astimezone(UTC)


def listar_validacoes(filtros):
    """RF-35: as validações que passam nos filtros, numa página; devolve (lista, tem_seguinte).

    `filtros` vem de validacao.ler_filtros. Ordem: validado_em do mais recente para o mais
    antigo, e o id por ordem crescente nos empates.
    """
    limite, inicio = filtros["limite"], (filtros["pagina"] - 1) * filtros["limite"]
    url = _url_base_dados()
    if not url:
        campos = [coluna.strip() for coluna in _COLUNAS_ATIVIDADE.split(",")]
        escolhidas = [
            {campo: v[campo] for campo in campos}
            for v in dados.VALIDACOES
            if _na_atividade(v, filtros)
        ]
        escolhidas.sort(key=lambda v: v["id"])
        escolhidas.sort(key=lambda v: v["validado_em"].astimezone(UTC), reverse=True)
        lidas = escolhidas[inicio : inicio + limite + 1]
    else:
        ativos = [campo for campo in _CONDICOES_ATIVIDADE if filtros[campo] is not None]
        sql = "SELECT " + _COLUNAS_ATIVIDADE + " FROM validacoes"
        if ativos:
            sql += " WHERE " + " AND ".join(_CONDICOES_ATIVIDADE[campo] for campo in ativos)
        sql += " ORDER BY validado_em DESC, id LIMIT %s OFFSET %s"
        valores = (*(filtros[campo] for campo in ativos), limite + 1, inicio)
        with psycopg.connect(url, row_factory=dict_row) as ligacao:
            lidas = ligacao.execute(sql, valores).fetchall()
    return lidas[:limite], len(lidas) > limite
