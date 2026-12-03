"""RF-15, RF-16: leitura e validação do formato dos pedidos do staff sobre a rede.

Aqui só se valida o formato de cada campo, sem base de dados. As regras que precisam da rede
(o ID já existe, a paragem está numa linha ativa, as paragens da sequência existem e estão
ativas) estão no repositório, dentro da transação da escrita.

As mensagens de erro nunca repetem o valor recebido (RNF-10).
"""

import re

from app.repositorio import DadosInvalidos

# IDs de linhas e paragens: o tamanho máximo é o das colunas (VARCHAR(10))
_FORMATO_ID = re.compile(r"[A-Za-z0-9_-]{1,10}", re.ASCII)
MAX_NOME = 100  # VARCHAR(100)
# RF-16: uma linha liga pelo menos duas paragens; o máximo só limita o tamanho do pedido
MIN_PARAGENS = 2
MAX_PARAGENS = 100

_MENSAGEM_ID = "id inválido: usar de 1 a 10 letras, algarismos, - ou _"


def id_valido(texto) -> bool:
    """O texto tem o formato de um ID de linha ou de paragem."""
    return isinstance(texto, str) and _FORMATO_ID.fullmatch(texto) is not None


def _so_estes_campos(corpo: dict, campos: tuple) -> None:
    """Todos os campos e só estes; o nome dos campos a mais vem do cliente e não se repete."""
    if any(campo not in campos for campo in corpo):
        raise DadosInvalidos(
            "O pedido tem campos que não são permitidos. Campos aceites: " + ", ".join(campos)
        )
    faltam = [campo for campo in campos if corpo.get(campo) is None]
    if faltam:
        raise DadosInvalidos(f"Faltam campos obrigatórios: {', '.join(faltam)}")


def _ler_id(valor) -> str:
    if not id_valido(valor):
        raise DadosInvalidos(_MENSAGEM_ID)
    return valor


def _ler_nome(valor) -> str:
    texto = valor.strip() if isinstance(valor, str) else ""
    if not texto or len(texto) > MAX_NOME:
        raise DadosInvalidos(f"Nome inválido: usar um texto de 1 a {MAX_NOME} caracteres")
    return texto


def validar_paragem_nova(corpo: dict) -> dict:
    """RF-15: {id, nome} de uma paragem nova."""
    _so_estes_campos(corpo, ("id", "nome"))
    return {"id": _ler_id(corpo["id"]), "nome": _ler_nome(corpo["nome"])}


def validar_nome(corpo: dict) -> dict:
    """RF-15, RF-16: {nome}, o único campo que se altera numa paragem ou numa linha."""
    _so_estes_campos(corpo, ("nome",))
    return {"nome": _ler_nome(corpo["nome"])}


def _ler_sequencia(valor) -> list[str]:
    """RF-16: lista ordenada de IDs de paragens; a ordem de cada uma é a posição (1..n)."""
    if (
        not isinstance(valor, list)
        or not MIN_PARAGENS <= len(valor) <= MAX_PARAGENS
        or not all(id_valido(p) for p in valor)
    ):
        raise DadosInvalidos(
            f"paragens inválido: usar uma lista de {MIN_PARAGENS} a {MAX_PARAGENS} IDs de"
            " paragens, pela ordem do percurso"
        )
    if len(set(valor)) != len(valor):
        raise DadosInvalidos("paragens inválido: a mesma paragem não pode repetir-se")
    return list(valor)


def validar_linha_nova(corpo: dict) -> dict:
    """RF-16: {id, nome, paragens} de uma linha nova, já com a sequência."""
    _so_estes_campos(corpo, ("id", "nome", "paragens"))
    return {
        "id": _ler_id(corpo["id"]),
        "nome": _ler_nome(corpo["nome"]),
        "paragens": _ler_sequencia(corpo["paragens"]),
    }


def validar_sequencia(corpo: dict) -> list[str]:
    """RF-16: {paragens}, a sequência que substitui a da linha."""
    _so_estes_campos(corpo, ("paragens",))
    return _ler_sequencia(corpo["paragens"])


def representacao_paragem(paragem) -> dict:
    """RF-15: a paragem como as escritas do staff a devolvem."""
    return {"id": paragem["id"], "nome": paragem["nome"], "ativa": paragem["ativa"]}


def representacao_linha(linha) -> dict:
    """RF-16: a linha como as escritas do staff a devolvem, com a sequência pela ordem."""
    return {
        "id": linha["id"],
        "nome": linha["nome"],
        "ativa": linha["ativa"],
        "paragens": [
            {"id": p["id"], "nome": p["nome"], "ordem": p["ordem"]} for p in linha["paragens"]
        ],
    }
