"""RF-21: leitura e validação do formato dos pedidos do staff sobre tipos de bilhete.

Aqui só se valida o formato de cada campo, sem base de dados. As regras que juntam campos
(validade_minutos só com validade_tipo minutos, viagens ilimitadas só nos passes) estão no
repositório, porque no PATCH só se aplicam ao tipo já junto com o guardado.

As mensagens de erro nunca repetem o valor recebido (RNF-10).
"""

import re

from app.repositorio import DadosInvalidos

VALIDADES = ("minutos", "mes_civil")
OBRIGATORIOS = ("id", "nome", "preco_centimos", "validade_tipo", "condicoes")
OPCIONAIS = ("validade_minutos", "viagens")
ALTERAVEIS = tuple(campo for campo in OBRIGATORIOS + OPCIONAIS if campo != "id")
MAX_NOME = 100  # VARCHAR(100)
MAX_CONDICOES = 1000
# Limites para um valor enorme dar 422 e não estourar o INTEGER do PostgreSQL
MAX_PRECO_CENTIMOS = 1_000_000
MAX_VALIDADE_MINUTOS = 366 * 24 * 60
MAX_VIAGENS = 1000

# IDs dos tipos (SIMPLES, DEZ_VIAGENS): maiúsculas, algarismos e _, até 20 (VARCHAR(20))
_FORMATO_ID = re.compile(r"[A-Z][A-Z0-9_]{0,19}", re.ASCII)


async def ler_corpo(pedido) -> dict:
    """Corpo do pedido como objeto JSON; outra coisa dá 422 sem repetir o que veio."""
    try:
        corpo = await pedido.json()
    except ValueError:  # JSON mal formado ou texto que não é UTF-8
        corpo = None
    if not isinstance(corpo, dict):
        raise DadosInvalidos("Corpo do pedido inválido: enviar um objeto JSON")
    return corpo


def validar_criacao(corpo: dict) -> dict:
    """RF-21: campos de um tipo novo, já validados; viagens e validade_minutos vazios = None."""
    _sem_campos_desconhecidos(corpo, OBRIGATORIOS + OPCIONAIS)
    faltam = [campo for campo in OBRIGATORIOS if corpo.get(campo) is None]
    if faltam:
        raise DadosInvalidos(f"Faltam campos obrigatórios: {', '.join(faltam)}")
    if not id_valido(corpo["id"]):
        raise DadosInvalidos(
            "id inválido: usar letras maiúsculas, algarismos e _, a começar por uma letra "
            "(até 20 caracteres)"
        )
    return {"id": corpo["id"], "validade_minutos": None, "viagens": None, **_ler_campos(corpo)}


def validar_alteracao(corpo: dict) -> dict:
    """RF-21: só os campos enviados, já validados; null limpa validade_minutos ou viagens.

    O id e o ativo não se alteram aqui (o tipo desativa-se pela rota própria).
    """
    _sem_campos_desconhecidos(corpo, ALTERAVEIS)
    if not corpo:
        raise DadosInvalidos("Nada para alterar: enviar pelo menos um campo")
    vazios = [campo for campo in OBRIGATORIOS if campo in corpo and corpo[campo] is None]
    if vazios:
        raise DadosInvalidos(f"Estes campos não podem ficar vazios: {', '.join(vazios)}")
    return _ler_campos(corpo)


def _sem_campos_desconhecidos(corpo: dict, aceites) -> None:
    # O nome dos campos a mais vem do cliente: não se repete
    if any(campo not in aceites for campo in corpo):
        raise DadosInvalidos(
            "O pedido tem campos que não são permitidos. Campos aceites: " + ", ".join(aceites)
        )


def _ler_campos(corpo: dict) -> dict:
    lidos = {}
    if "nome" in corpo:
        lidos["nome"] = _ler_texto(corpo["nome"], "Nome", MAX_NOME)
    if "preco_centimos" in corpo:
        lidos["preco_centimos"] = _ler_inteiro(
            corpo["preco_centimos"],
            MAX_PRECO_CENTIMOS,
            "preco_centimos inválido: usar um número inteiro de cêntimos "
            f"de 1 a {MAX_PRECO_CENTIMOS}",
        )
    if "validade_tipo" in corpo:
        if corpo["validade_tipo"] not in VALIDADES:
            raise DadosInvalidos("validade_tipo inválido: usar minutos ou mes_civil")
        lidos["validade_tipo"] = corpo["validade_tipo"]
    if "validade_minutos" in corpo:
        lidos["validade_minutos"] = _ler_opcional(
            corpo["validade_minutos"],
            MAX_VALIDADE_MINUTOS,
            "validade_minutos inválido: usar um número inteiro de minutos "
            f"de 1 a {MAX_VALIDADE_MINUTOS}",
        )
    if "viagens" in corpo:
        lidos["viagens"] = _ler_opcional(
            corpo["viagens"],
            MAX_VIAGENS,
            f"viagens inválido: usar um número inteiro de 1 a {MAX_VIAGENS}, "
            "ou null para viagens ilimitadas",
        )
    if "condicoes" in corpo:
        lidos["condicoes"] = _ler_texto(corpo["condicoes"], "Condições", MAX_CONDICOES)
    return lidos


def _ler_texto(valor, nome: str, maximo: int) -> str:
    texto = valor.strip() if isinstance(valor, str) else ""
    if not texto or len(texto) > maximo:
        raise DadosInvalidos(f"{nome} inválido: usar um texto de 1 a {maximo} caracteres")
    return texto


def _ler_inteiro(valor, maximo: int, mensagem: str) -> int:
    # bool é um int em Python: true não é um preço nem um número de viagens
    if isinstance(valor, bool) or not isinstance(valor, int) or not 1 <= valor <= maximo:
        raise DadosInvalidos(mensagem)
    return valor


def _ler_opcional(valor, maximo: int, mensagem: str):
    return None if valor is None else _ler_inteiro(valor, maximo, mensagem)


def id_valido(texto) -> bool:
    """RF-21: o texto tem o formato de um ID de tipo de bilhete."""
    return isinstance(texto, str) and _FORMATO_ID.fullmatch(texto) is not None


def representacao(tipo) -> dict:
    """RF-21: o tipo como a API o devolve ao staff (os campos do RF-20, com o ativo)."""
    return {
        "id": tipo["id"],
        "nome": tipo["nome"],
        "preco_centimos": tipo["preco_centimos"],
        "validade_tipo": tipo["validade_tipo"],
        "validade_minutos": tipo["validade_minutos"],
        "viagens": tipo["viagens"],
        "condicoes": tipo["condicoes"],
        "ativo": tipo["ativo"],
    }
