"""RF-30, RF-32, RF-35: formato do pedido de validação, da resposta e dos filtros da consulta.

Aqui só se valida o formato, sem base de dados (como o app/compra.py). A decisão é do
bilhetes.decidir_validacao e a escrita do repositório. O validador nunca vem do pedido: é o sub
do token. A chave de idempotência é a da compra (compra.ler_chave, cabeçalho Idempotency-Key).

Os IDs da rede (linha, viagem, paragem) guardam-se tal como chegam, só com o formato validado
(o dos IDs do Core): o Bilhetes não chama o Core (RNF-01).

As mensagens de erro nunca repetem o valor recebido, e o código do bilhete nunca vai para as
respostas da consulta nem para os logs (RNF-10, RNF-11).
"""

import re
from datetime import UTC, date, datetime, timedelta

from app import bilhetes
from app.repositorio import DadosInvalidos

CAMPOS = ("codigo", "linha_id", "viagem_id", "data_servico", "paragem_id", "instante")

# RF-30: o instante da utilização pode chegar atrasado (validador sem rede) até 24 h, e adiantado
# (relógio do validador) até 5 min, em relação à chegada do pedido. Os limites são aceites.
MAX_ATRASO_INSTANTE = timedelta(hours=24)
MAX_AVANCO_INSTANTE = timedelta(minutes=5)
MENSAGEM_JANELA = (
    "instante fora do intervalo aceite: no máximo 24 horas antes e 5 minutos depois da "
    "receção do pedido"
)

# RF-35: paginação da consulta
LIMITE_POR_OMISSAO = 50
MAX_LIMITE = 100
MAX_PAGINA = 10000
FILTROS = ("bilhete_id", "linha_id", "viagem_id", "desde", "ate", "limite", "pagina")

# RF-26: o código tem o formato do secrets.token_urlsafe e cabe no VARCHAR(64)
_FORMATO_CODIGO = re.compile(r"[A-Za-z0-9_-]{1,64}", re.ASCII)
# IDs da rede do Core: linhas e paragens VARCHAR(10), viagens VARCHAR(20)
_FORMATO_ID_10 = re.compile(r"[A-Za-z0-9_-]{1,10}", re.ASCII)
_FORMATO_ID_20 = re.compile(r"[A-Za-z0-9_-]{1,20}", re.ASCII)
_FORMATO_DATA = re.compile(r"\d{4}-\d{2}-\d{2}", re.ASCII)
# ISO 8601 com segundos e com o fuso obrigatório (Z ou ±HH:MM)
_FORMATO_INSTANTE = re.compile(
    r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{1,6})?(Z|[+-]\d{2}:\d{2})", re.ASCII
)
_FORMATO_INTEIRO = re.compile(r"\d{1,10}", re.ASCII)


def id_bilhete(texto) -> int | None:
    """RF-24, RF-35: o ID de bilhete do texto, ou None se não for um ID possível."""
    if isinstance(texto, str) and _FORMATO_INTEIRO.fullmatch(texto):
        valor = int(texto)
        if 1 <= valor <= bilhetes.MAX_ID_BILHETE:
            return valor
    return None


def _id_da_rede(corpo_ou_filtros, campo: str, formato) -> str:
    valor = corpo_ou_filtros.get(campo)
    if not isinstance(valor, str) or formato.fullmatch(valor) is None:
        raise DadosInvalidos(
            f"{campo} inválido: usar o ID da rede (letras, algarismos, - ou _)"
        )
    return valor


def ler_instante(texto) -> datetime | None:
    """Instante ISO 8601 com segundos e fuso (Z ou ±HH:MM), em hora de Lisboa; senão None."""
    if not isinstance(texto, str) or _FORMATO_INSTANTE.fullmatch(texto) is None:
        return None
    try:
        return datetime.fromisoformat(texto).astimezone(bilhetes.FUSO)
    except ValueError:
        return None


def _ler_data(texto) -> date:
    if isinstance(texto, str) and _FORMATO_DATA.fullmatch(texto):
        try:
            return date.fromisoformat(texto)
        except ValueError:
            pass
    raise DadosInvalidos("data_servico inválida: usar AAAA-MM-DD (a data da viagem no Core)")


def ler_pedido(corpo: dict, chegada: datetime) -> dict:
    """RF-30: os campos do pedido de validação, já convertidos.

    Todos obrigatórios; campos desconhecidos (o validador incluído) dão 422. `instante` tem de
    estar em [chegada − MAX_ATRASO_INSTANTE, chegada + MAX_AVANCO_INSTANTE]. Um código que
    não é texto dá 422; um texto fora do formato dos códigos não pode existir, e fica None (o
    pedido é recusado como `inexistente`, sem ir à base).
    """
    if any(campo not in CAMPOS for campo in corpo):
        raise DadosInvalidos(
            "O pedido tem campos que não são permitidos. Campos aceites: " + ", ".join(CAMPOS)
        )
    faltam = [campo for campo in CAMPOS if corpo.get(campo) is None]
    if faltam:
        raise DadosInvalidos(f"Faltam campos obrigatórios: {', '.join(faltam)}")
    codigo = corpo["codigo"]
    if not isinstance(codigo, str):
        raise DadosInvalidos("codigo inválido: enviar o código do bilhete como texto")
    instante = ler_instante(corpo["instante"])
    if instante is None:
        raise DadosInvalidos(
            "instante inválido: usar ISO 8601 com segundos e fuso, p. ex. "
            "2026-12-01T08:15:00+00:00"
        )
    # Em UTC: com o mesmo fuso, o Python compara horas de relógio
    instante_utc, chegada_utc = instante.astimezone(UTC), chegada.astimezone(UTC)
    if not (
        chegada_utc - MAX_ATRASO_INSTANTE <= instante_utc <= chegada_utc + MAX_AVANCO_INSTANTE
    ):
        raise DadosInvalidos(MENSAGEM_JANELA)
    return {
        "codigo": codigo if _FORMATO_CODIGO.fullmatch(codigo) else None,
        "linha_id": _id_da_rede(corpo, "linha_id", _FORMATO_ID_10),
        "viagem_id": _id_da_rede(corpo, "viagem_id", _FORMATO_ID_20),
        "data_servico": _ler_data(corpo["data_servico"]),
        "paragem_id": _id_da_rede(corpo, "paragem_id", _FORMATO_ID_10),
        "instante": instante,
    }


def _inteiro(filtros, campo: str, minimo: int, maximo: int, omissao: int) -> int:
    texto = filtros.get(campo)
    if texto is None:
        return omissao
    if _FORMATO_INTEIRO.fullmatch(texto) and minimo <= int(texto) <= maximo:
        return int(texto)
    raise DadosInvalidos(f"{campo} inválido: usar um inteiro de {minimo} a {maximo}")


def ler_filtros(itens) -> dict:
    """RF-35: os filtros da consulta, a partir dos pares (nome, valor) da query string.

    Todos opcionais: bilhete_id, linha_id, viagem_id, desde e ate (instantes ISO 8601 com fuso;
    ate exclusivo), limite (1 a 100, 50 por omissão) e pagina (a partir de 1). Um nome
    desconhecido ou repetido, ou um valor inválido, dão 422.
    """
    filtros = {}
    for nome, valor in itens:
        if nome not in FILTROS:
            raise DadosInvalidos("Filtro desconhecido. Filtros aceites: " + ", ".join(FILTROS))
        if nome in filtros:
            raise DadosInvalidos(f"O filtro {nome} só pode aparecer uma vez")
        filtros[nome] = valor
    lidos = {"bilhete_id": None, "linha_id": None, "viagem_id": None, "desde": None, "ate": None}
    if "bilhete_id" in filtros:
        lidos["bilhete_id"] = id_bilhete(filtros["bilhete_id"])
        if lidos["bilhete_id"] is None:
            raise DadosInvalidos("bilhete_id inválido: usar o ID numérico do bilhete")
    if "linha_id" in filtros:
        lidos["linha_id"] = _id_da_rede(filtros, "linha_id", _FORMATO_ID_10)
    if "viagem_id" in filtros:
        lidos["viagem_id"] = _id_da_rede(filtros, "viagem_id", _FORMATO_ID_20)
    for campo in ("desde", "ate"):
        if campo in filtros:
            lidos[campo] = ler_instante(filtros[campo])
            if lidos[campo] is None:
                raise DadosInvalidos(
                    f"{campo} inválido: usar ISO 8601 com segundos e fuso, p. ex. "
                    "2026-12-01T08:00:00Z"
                )
    desde, ate = lidos["desde"], lidos["ate"]
    # Em UTC: com o mesmo fuso, o Python compara horas de relógio
    if desde and ate and desde.astimezone(UTC) >= ate.astimezone(UTC):
        raise DadosInvalidos("desde tem de ser anterior a ate")
    lidos["limite"] = _inteiro(filtros, "limite", 1, MAX_LIMITE, LIMITE_POR_OMISSAO)
    lidos["pagina"] = _inteiro(filtros, "pagina", 1, MAX_PAGINA, 1)
    return lidos


def _em_lisboa(instante: datetime) -> str:
    return instante.astimezone(bilhetes.FUSO).isoformat()


def item_da_atividade(validacao) -> dict:
    """RF-35: uma validação como o staff a vê: os campos do evento mais o bilhete_id. Nunca o
    código do bilhete, o passageiro_id nem o validador_id (lista fixa)."""
    return {
        "validacao_id": str(validacao["id"]),
        "bilhete_id": validacao["bilhete_id"],
        "tipo_bilhete_id": validacao["tipo_bilhete_id"],
        "linha_id": validacao["linha_id"],
        "viagem_id": validacao["viagem_id"],
        "data_servico": validacao["data_servico"].isoformat(),
        "paragem_id": validacao["paragem_id"],
        "validado_em": _em_lisboa(validacao["validado_em"]),
    }


def resposta(resultado) -> dict:
    """RF-32: a resposta ao validador.

    `resultado` (aceite ou recusada), `motivo` (só nas recusadas: inexistente,
    antes_da_compra, esgotado, expirado), `revalidacao` (A-03) e, só nas aceites, `bilhete`:
    o tipo, o estado depois da validação, as viagens restantes e o fim da validade. Nunca o
    código, o passageiro_id nem o validador_id. `validacao_id` só nas aceites registadas (a
    revalidação não regista nada).
    """
    corpo = {
        "resultado": resultado.decisao.resultado,
        "motivo": resultado.decisao.motivo,
        "revalidacao": resultado.decisao.revalidacao,
        "validacao_id": None,
        "bilhete": None,
    }
    if resultado.validacao is not None:
        corpo["validacao_id"] = str(resultado.validacao["id"])
    if resultado.decisao.resultado == bilhetes.ACEITE:
        bilhete = resultado.bilhete
        fim = bilhete["fim_validade"]
        corpo["bilhete"] = {
            "tipo_id": bilhete["tipo_id"],
            "estado": bilhetes.calcular_estado(bilhete, resultado.instante),
            "viagens_restantes": bilhete["viagens_restantes"],
            "fim_validade": None if fim is None else _em_lisboa(fim),
        }
    return corpo
