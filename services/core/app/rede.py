"""RF-15, RF-16: leitura e validação do formato dos pedidos do staff sobre a rede.

Aqui só se valida o formato de cada campo, sem base de dados. As regras que precisam da rede
(o ID já existe, a paragem está numa linha ativa, as paragens da sequência existem e estão
ativas) estão no repositório, dentro da transação da escrita.

As mensagens de erro nunca repetem o valor recebido (RNF-10).
"""

import re
from datetime import date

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


# RF-17: tipos de dia e viagens têm IDs até 20 caracteres (VARCHAR(20)); as exceções do
# calendário são identificadas pela data
_FORMATO_ID_HORARIO = re.compile(r"[A-Za-z0-9_-]{1,20}", re.ASCII)
_FORMATO_DATA = re.compile(r"\d{4}-\d{2}-\d{2}", re.ASCII)
_FORMATO_HORA = re.compile(r"\d{2}:\d{2}", re.ASCII)
MAX_DESCRICAO = 200  # VARCHAR(200)
MAX_MINUTOS = 48 * 60 - 1  # 47:59 (A-17)
MAX_CAPACIDADE = 2000  # RF-40

_MENSAGEM_ID_HORARIO = "id inválido: usar de 1 a 20 letras, algarismos, - ou _"


def id_horario_valido(texto) -> bool:
    """O texto tem o formato de um ID de viagem ou de tipo de dia."""
    return isinstance(texto, str) and _FORMATO_ID_HORARIO.fullmatch(texto) is not None


def data_valida(texto) -> date | None:
    """A data AAAA-MM-DD do caminho, ou None se não for uma data real."""
    if not isinstance(texto, str) or _FORMATO_DATA.fullmatch(texto) is None:
        return None
    try:
        return date.fromisoformat(texto)
    except ValueError:
        return None


def _ler_id_horario(valor) -> str:
    if not id_horario_valido(valor):
        raise DadosInvalidos(_MENSAGEM_ID_HORARIO)
    return valor


def validar_tipo_dia_novo(corpo: dict) -> dict:
    """RF-17: {id, nome} de um tipo de dia novo."""
    _so_estes_campos(corpo, ("id", "nome"))
    return {"id": _ler_id_horario(corpo["id"]), "nome": _ler_nome(corpo["nome"])}


def validar_excecao(corpo: dict) -> dict:
    """RF-17, A-07: {tipo_dia_id, descricao} de uma exceção do calendário."""
    _so_estes_campos(corpo, ("tipo_dia_id", "descricao"))
    descricao = corpo["descricao"].strip() if isinstance(corpo["descricao"], str) else ""
    if not descricao or len(descricao) > MAX_DESCRICAO:
        raise DadosInvalidos(
            f"descricao inválido: usar um texto de 1 a {MAX_DESCRICAO} caracteres"
        )
    return {"tipo_dia_id": _ler_id_horario(corpo["tipo_dia_id"]), "descricao": descricao}


def _ler_horas(valor) -> list[int]:
    """RF-17: lista de horas "HH:MM" de 00:00 a 47:59 (A-17), sem diminuir, em minutos."""
    mensagem = (
        "horas inválido: usar uma lista de horas HH:MM entre 00:00 e 47:59, uma por paragem,"
        " sem diminuir"
    )
    if not isinstance(valor, list) or not 1 <= len(valor) <= MAX_PARAGENS:
        raise DadosInvalidos(mensagem)
    minutos = []
    for hora in valor:
        if not isinstance(hora, str) or _FORMATO_HORA.fullmatch(hora) is None:
            raise DadosInvalidos(mensagem)
        total = int(hora[:2]) * 60 + int(hora[3:])
        if int(hora[3:]) > 59 or total > MAX_MINUTOS:
            raise DadosInvalidos(mensagem)
        minutos.append(total)
    if minutos != sorted(minutos):
        raise DadosInvalidos(mensagem)
    return minutos


def _ler_capacidade(valor) -> int:
    """RF-40: inteiro de 1 a 2000 (um booleano, um decimal ou um texto não são inteiros)."""
    if type(valor) is not int or not 1 <= valor <= MAX_CAPACIDADE:
        raise DadosInvalidos(
            f"capacidade inválida: usar um número inteiro de 1 a {MAX_CAPACIDADE}"
        )
    return valor


def validar_viagem_nova(corpo: dict) -> dict:
    """RF-17, RF-40: {id, linha_id, tipo_dia_id, horas, capacidade?}; as horas vêm em minutos
    desde o início do dia de serviço. Sem capacidade, fica a por omissão (80)."""
    capacidade = corpo.get("capacidade")
    obrigatorios = ("id", "linha_id", "tipo_dia_id", "horas")
    _so_estes_campos({c: v for c, v in corpo.items() if c != "capacidade"}, obrigatorios)
    nova = {
        "id": _ler_id_horario(corpo["id"]),
        "linha_id": _ler_id(corpo["linha_id"]),
        "tipo_dia_id": _ler_id_horario(corpo["tipo_dia_id"]),
        "horas": _ler_horas(corpo["horas"]),
    }
    if "capacidade" in corpo:
        nova["capacidade"] = _ler_capacidade(capacidade)
    return nova


def validar_viagem_alteracoes(corpo: dict) -> dict:
    """RF-17, RF-40: {tipo_dia_id?, horas?, capacidade?}, pelo menos um; a linha não muda."""
    if not corpo or any(campo not in ("tipo_dia_id", "horas", "capacidade") for campo in corpo):
        raise DadosInvalidos(
            "O pedido tem de ter pelo menos um dos campos tipo_dia_id, horas e capacidade,"
            " e mais nenhum"
        )
    if any(valor is None for valor in corpo.values()):
        raise DadosInvalidos("Os campos do pedido não podem ser nulos")
    alteracoes = {}
    if "tipo_dia_id" in corpo:
        alteracoes["tipo_dia_id"] = _ler_id_horario(corpo["tipo_dia_id"])
    if "horas" in corpo:
        alteracoes["horas"] = _ler_horas(corpo["horas"])
    if "capacidade" in corpo:
        alteracoes["capacidade"] = _ler_capacidade(corpo["capacidade"])
    return alteracoes


def representacao_tipo_dia(tipo) -> dict:
    """RF-17: o tipo de dia como as escritas do staff o devolvem."""
    return {"id": tipo["id"], "nome": tipo["nome"]}


def representacao_excecao(data: date, excecao) -> dict:
    """RF-17: a exceção do calendário como as escritas do staff a devolvem."""
    return {
        "data": data.isoformat(),
        "tipo_dia_id": excecao["tipo_dia_id"],
        "descricao": excecao["descricao"],
    }


def representacao_viagem(viagem) -> dict:
    """RF-17: a viagem como as escritas do staff a devolvem, com as horas HH:MM pela ordem."""
    return {
        "id": viagem["id"],
        "linha_id": viagem["linha_id"],
        "tipo_dia_id": viagem["tipo_dia_id"],
        "capacidade": viagem["capacidade"],
        "ativa": viagem["ativa"],
        "horas": [f"{m // 60:02d}:{m % 60:02d}" for m in viagem["horas"]],
    }
