"""RF-10, RF-11: leitura e validação do formato dos pedidos do staff sobre perturbações.

Aqui só se valida o formato de cada campo, sem base de dados. As regras que juntam campos
(âmbito e elemento, fim depois do início, atraso só nos atrasos, paragens só nos desvios) e as
que precisam da rede (o elemento existe, as paragens pertencem ao âmbito) estão no
repositório, porque no PATCH só se aplicam à perturbação já junta com a guardada.

As mensagens de erro nunca repetem o valor recebido (RNF-10).
"""

import re
from datetime import datetime

from app.repositorio import FUSO, DadosInvalidos

TIPOS = ("atraso", "cancelamento", "desvio", "outro")
AMBITOS = ("linha", "paragem", "viagem", "periodo")
OBRIGATORIOS = ("tipo", "ambito", "descricao", "inicio")
OPCIONAIS = ("elemento_id", "fim_previsto", "atraso_minutos", "paragens_nao_servidas")
MAX_DESCRICAO = 1000
MAX_ATRASO_MIN = 1440
MAX_PARAGENS = 50

_FORMATO_INSTANTE = re.compile(
    r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2})?(Z|[+-]\d{2}:\d{2})?", re.ASCII
)
# IDs da rede (L1, P02, L1-U-0700): o tamanho máximo é o das colunas (VARCHAR(20))
_FORMATO_ID = re.compile(r"[A-Za-z0-9_-]{1,20}", re.ASCII)


def ler_instante(texto) -> datetime | None:
    """Lê AAAA-MM-DDTHH:MM[:SS], com fuso opcional; sem fuso é hora de Lisboa (A-17).

    Devolve None se o texto não estiver nesse formato.
    """
    if not isinstance(texto, str) or not _FORMATO_INSTANTE.fullmatch(texto):
        return None
    try:
        instante = datetime.fromisoformat(texto)
    except ValueError:
        return None
    if instante.tzinfo is None:
        return instante.replace(tzinfo=FUSO)
    return instante.astimezone(FUSO)


async def ler_corpo(pedido) -> dict:
    """Corpo do pedido como objeto JSON; outra coisa dá 422 sem repetir o que veio."""
    try:
        corpo = await pedido.json()
    except ValueError:  # JSON mal formado ou texto que não é UTF-8
        corpo = None
    if not isinstance(corpo, dict):
        raise DadosInvalidos("Corpo do pedido inválido: enviar um objeto JSON")
    return corpo


def validar_registo(corpo: dict) -> dict:
    """RF-10: campos de uma perturbação nova, já convertidos (nomes do repositório)."""
    _sem_campos_desconhecidos(corpo)
    faltam = [campo for campo in OBRIGATORIOS if corpo.get(campo) is None]
    if faltam:
        raise DadosInvalidos(f"Faltam campos obrigatórios: {', '.join(faltam)}")
    return {
        "elemento_id": None,
        "fim_previsto": None,
        "atraso_min": None,
        "paragens_nao_servidas": [],
        **_ler_campos(corpo),
    }


def validar_alteracao(corpo: dict) -> dict:
    """RF-11: só os campos enviados, já convertidos; null limpa um campo opcional."""
    _sem_campos_desconhecidos(corpo)
    if not corpo:
        raise DadosInvalidos("Nada para alterar: enviar pelo menos um campo")
    vazios = [campo for campo in OBRIGATORIOS if campo in corpo and corpo[campo] is None]
    if vazios:
        raise DadosInvalidos(f"Estes campos não podem ficar vazios: {', '.join(vazios)}")
    return _ler_campos(corpo)


def _sem_campos_desconhecidos(corpo: dict) -> None:
    # O nome dos campos a mais vem do cliente: não se repete
    if any(campo not in OBRIGATORIOS + OPCIONAIS for campo in corpo):
        raise DadosInvalidos(
            "O pedido tem campos que não são permitidos. Campos aceites: "
            + ", ".join(OBRIGATORIOS + OPCIONAIS)
        )


def _ler_campos(corpo: dict) -> dict:
    lidos = {}
    if "tipo" in corpo:
        if corpo["tipo"] not in TIPOS:
            raise DadosInvalidos(f"Tipo inválido: usar {_lista(TIPOS)}")
        lidos["tipo"] = corpo["tipo"]
    if "ambito" in corpo:
        if corpo["ambito"] not in AMBITOS:
            raise DadosInvalidos(f"Âmbito inválido: usar {_lista(AMBITOS)}")
        lidos["ambito"] = corpo["ambito"]
    if "elemento_id" in corpo:
        lidos["elemento_id"] = _ler_id_opcional(corpo["elemento_id"])
    if "descricao" in corpo:
        lidos["descricao"] = _ler_descricao(corpo["descricao"])
    if "inicio" in corpo:
        lidos["inicio"] = _ler_instante_campo(corpo["inicio"], "Início")
    if "fim_previsto" in corpo:
        fim = corpo["fim_previsto"]
        lidos["fim_previsto"] = None if fim is None else _ler_instante_campo(fim, "Fim previsto")
    if "atraso_minutos" in corpo:
        lidos["atraso_min"] = _ler_atraso(corpo["atraso_minutos"])
    if "paragens_nao_servidas" in corpo:
        lidos["paragens_nao_servidas"] = _ler_paragens(corpo["paragens_nao_servidas"])
    return lidos


def _lista(valores) -> str:
    return ", ".join(valores[:-1]) + " ou " + valores[-1]


def _ler_id_opcional(valor):
    if valor is None:
        return None
    if not isinstance(valor, str) or not _FORMATO_ID.fullmatch(valor):
        raise DadosInvalidos(
            "elemento_id inválido: usar o ID da linha, paragem ou viagem (até 20 caracteres)"
        )
    return valor


def _ler_descricao(valor) -> str:
    texto = valor.strip() if isinstance(valor, str) else ""
    if not texto or len(texto) > MAX_DESCRICAO:
        raise DadosInvalidos(f"Descrição inválida: usar um texto de 1 a {MAX_DESCRICAO} caracteres")
    return texto


def _ler_instante_campo(valor, nome: str) -> datetime:
    instante = ler_instante(valor)
    if instante is None:
        raise DadosInvalidos(f"{nome} inválido: usar o formato AAAA-MM-DDTHH:MM")
    return instante


def _ler_atraso(valor):
    if valor is None:
        return None
    # bool é um int em Python: true não é um número de minutos
    if isinstance(valor, bool) or not isinstance(valor, int) or not 1 <= valor <= MAX_ATRASO_MIN:
        raise DadosInvalidos(
            f"atraso_minutos inválido: usar um número inteiro de minutos de 1 a {MAX_ATRASO_MIN}"
        )
    return valor


def _ler_paragens(valor) -> list[str]:
    if valor is None:
        return []
    if (
        not isinstance(valor, list)
        or len(valor) > MAX_PARAGENS
        or not all(isinstance(p, str) and _FORMATO_ID.fullmatch(p) for p in valor)
    ):
        raise DadosInvalidos(
            f"paragens_nao_servidas inválido: usar uma lista de até {MAX_PARAGENS} IDs de paragens"
        )
    return sorted(set(valor))


def id_valido(texto) -> bool:
    """RF-12: o texto tem o formato de um ID da rede (o mesmo do elemento_id)."""
    return isinstance(texto, str) and _FORMATO_ID.fullmatch(texto) is not None


def _instante(valor):
    """Instante em hora de Lisboa no formato ISO, ou None."""
    return None if valor is None else valor.astimezone(FUSO).isoformat()


def representacao_publica(perturbacao, estado: str) -> dict:
    """RF-12: a perturbação para o visitante, com o estado "ativa" ou "planeada".

    Sem os dados internos do backoffice (criada_em, alterada_em, encerrada_em).
    """
    return {
        "id": perturbacao["id"],
        "tipo": perturbacao["tipo"],
        "ambito": perturbacao["ambito"],
        "elemento_id": perturbacao["elemento_id"],
        "descricao": perturbacao["descricao"],
        "estado": estado,
        "inicio": _instante(perturbacao["inicio"]),
        "fim_previsto": _instante(perturbacao["fim_previsto"]),
        "atraso_minutos": perturbacao["atraso_min"],
        "paragens_nao_servidas": sorted(perturbacao["paragens_nao_servidas"]),
    }


def representacao_historico(perturbacao) -> dict:
    """RF-14: uma perturbação passada para o staff: os campos públicos, sem o estado, e o
    encerramento (null se terminou pelo fim previsto sem ser encerrada)."""
    campos = representacao_publica(perturbacao, "")
    del campos["estado"]
    return {**campos, "encerrada_em": _instante(perturbacao["encerrada_em"])}


def representacao(perturbacao) -> dict:
    """RF-10, RF-11: a perturbação como a API a devolve (instantes em hora de Lisboa)."""
    return {
        "id": perturbacao["id"],
        "tipo": perturbacao["tipo"],
        "ambito": perturbacao["ambito"],
        "elemento_id": perturbacao["elemento_id"],
        "descricao": perturbacao["descricao"],
        "inicio": _instante(perturbacao["inicio"]),
        "fim_previsto": _instante(perturbacao["fim_previsto"]),
        "encerrada_em": _instante(perturbacao["encerrada_em"]),
        "atraso_minutos": perturbacao["atraso_min"],
        "paragens_nao_servidas": sorted(perturbacao["paragens_nao_servidas"]),
        "criada_em": _instante(perturbacao["criada_em"]),
        "alterada_em": _instante(perturbacao["alterada_em"]),
    }
