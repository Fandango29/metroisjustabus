"""Formato dos pedidos e das respostas das subscrições e preferências (RF-52 a RF-54).

Só valida o formato: o alvo não é confirmado no Core (RNF-01). As mensagens de erro nunca
repetem o valor recebido.
"""

import re

TIPOS_SUBSCRICAO = ("linha", "paragem", "viagem")
# Os mesmos formatos do Core: linhas e paragens até 10 caracteres, viagens até 20
_FORMATO_ALVO = {
    "linha": re.compile(r"[A-Za-z0-9_-]{1,10}"),
    "paragem": re.compile(r"[A-Za-z0-9_-]{1,10}"),
    "viagem": re.compile(r"[A-Za-z0-9_-]{1,20}"),
}
MAX_SUBSCRICOES = 100
MAX_ID = 2147483647  # INTEGER do PostgreSQL

CANAIS = ("app", "email")
TIPOS_EVENTO = ("perturbacao", "horario", "rede")
CANAIS_POR_OMISSAO = ["app"]
TIPOS_EVENTO_POR_OMISSAO = list(TIPOS_EVENTO)


class DadosInvalidos(Exception):
    """Pedido com dados inválidos (422); a mensagem não repete os valores."""

    def __init__(self, mensagem: str):
        super().__init__(mensagem)
        self.mensagem = mensagem


async def ler_corpo(pedido) -> dict:
    """Corpo do pedido como objeto JSON; outra coisa dá 422 sem repetir o que veio."""
    try:
        corpo = await pedido.json()
    except ValueError:
        corpo = None
    if not isinstance(corpo, dict):
        raise DadosInvalidos("Corpo do pedido inválido: enviar um objeto JSON")
    return corpo


def _sem_campos_desconhecidos(corpo: dict, permitidos: tuple[str, ...]) -> None:
    if set(corpo) - set(permitidos):
        raise DadosInvalidos(f"Campos não permitidos: só {', '.join(permitidos)}")


def ler_subscricao(corpo: dict) -> tuple[str, str]:
    """RF-52: (tipo, alvo_id) de um pedido de subscrição."""
    _sem_campos_desconhecidos(corpo, ("tipo", "alvo_id"))
    tipo = corpo.get("tipo")
    if not isinstance(tipo, str) or tipo not in TIPOS_SUBSCRICAO:
        raise DadosInvalidos(f"tipo inválido: um de {', '.join(TIPOS_SUBSCRICAO)}")
    alvo_id = corpo.get("alvo_id")
    if not isinstance(alvo_id, str) or not _FORMATO_ALVO[tipo].fullmatch(alvo_id):
        raise DadosInvalidos("alvo_id inválido para este tipo")
    return tipo, alvo_id


def alvo_valido(tipo: str, valor) -> bool:
    """RF-60: o valor tem o formato de um ID do tipo dado (linha, paragem ou viagem)."""
    return isinstance(valor, str) and _FORMATO_ALVO[tipo].fullmatch(valor) is not None


def ler_id(texto: str) -> int | None:
    """RF-53: ID de subscrição do caminho; o que não for um ID possível é None (404)."""
    if not (texto.isascii() and texto.isdigit()) or len(texto) > 10:
        return None
    valor = int(texto)
    return valor if 1 <= valor <= MAX_ID else None


def _ler_lista(corpo: dict, campo: str, validos: tuple[str, ...]) -> list[str]:
    valor = corpo.get(campo)
    if not isinstance(valor, list) or not valor:
        raise DadosInvalidos(f"{campo} inválido: lista não vazia de {', '.join(validos)}")
    if not all(isinstance(item, str) and item in validos for item in valor):
        raise DadosInvalidos(f"{campo} inválido: lista não vazia de {', '.join(validos)}")
    # Sem repetições e sempre na mesma ordem
    return [item for item in validos if item in valor]


def ler_preferencias(corpo: dict) -> tuple[list[str], list[str]]:
    """RF-54: (canais, tipos_evento) de um pedido de preferências; os dois são obrigatórios."""
    _sem_campos_desconhecidos(corpo, ("canais", "tipos_evento"))
    return _ler_lista(corpo, "canais", CANAIS), _ler_lista(corpo, "tipos_evento", TIPOS_EVENTO)


def representacao(subscricao: dict) -> dict:
    """RF-52, RF-53: a subscrição como a API a devolve (nunca o passageiro_id)."""
    return {
        "id": subscricao["id"],
        "tipo": subscricao["tipo"],
        "alvo_id": subscricao["alvo_id"],
        "ativa": subscricao["ativa"],
        "criada_em": subscricao["criada_em"].isoformat(),
    }


LIMITE_POR_OMISSAO = 50
MAX_LIMITE = 100
MAX_PAGINA = 100000


def ler_paginacao(itens) -> tuple[int, int]:
    """RF-61: (limite, pagina) da query string; só estes dois, sem repetir, inteiros no intervalo.
    Outra coisa dá 422 sem repetir o valor."""
    lidos = {}
    for nome, valor in itens:
        if nome not in ("limite", "pagina"):
            raise DadosInvalidos("Parâmetro desconhecido. Aceites: limite, pagina")
        if nome in lidos:
            raise DadosInvalidos(f"O parâmetro {nome} só pode aparecer uma vez")
        lidos[nome] = valor
    resultado = []
    for nome, maximo, omissao in (
        ("limite", MAX_LIMITE, LIMITE_POR_OMISSAO),
        ("pagina", MAX_PAGINA, 1),
    ):
        texto = lidos.get(nome)
        if texto is None:
            resultado.append(omissao)
        elif texto.isascii() and texto.isdigit() and len(texto) <= 6 and 1 <= int(texto) <= maximo:
            resultado.append(int(texto))
        else:
            raise DadosInvalidos(f"{nome} inválido: usar um inteiro de 1 a {maximo}")
    return resultado[0], resultado[1]


def representacao_notificacao(notificacao: dict) -> dict:
    """RF-61: a notificação como a API a devolve (nunca o passageiro_id)."""
    return {
        "id": notificacao["id"],
        "tipo_evento": notificacao["tipo_evento"],
        "texto": notificacao["texto"],
        "criada_em": notificacao["criada_em"].isoformat(),
    }
