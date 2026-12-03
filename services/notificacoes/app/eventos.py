"""Leitura dos eventos do Core que geram notificações (RF-60, #96).

Lê o envelope de docs/convencao-eventos.md e devolve um `Evento`: o tipo de notificação
(perturbacao, horario ou rede), o texto curto (só IDs da rede, sem dados pessoais), os alvos
diretos das subscrições e o que falta resolver com o Core (subscrições indiretas). A mensagem
de um EventoInvalido é um motivo fixo: nunca repete o que veio no corpo.
"""

import json
import re
import uuid
from dataclasses import dataclass

from app.subscricoes import alvo_valido

VERSAO_SUPORTADA = 1
_FORMATO_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")

# Tipo do evento -> tipo de notificação (os tipos_evento das preferências, RF-54)
TIPOS = {
    "PerturbacaoAlterada": "perturbacao",
    "HorarioAlterado": "horario",
    "RedeAlterada": "rede",
}
ROUTING_KEYS = ("core.perturbacao.alterada", "core.horario.alterado", "core.rede.alterada")

_ACOES_PERTURBACAO = {
    "registada": "Perturbação",
    "alterada": "Perturbação alterada",
    "encerrada": "Perturbação encerrada",
}
_ACOES_HORARIO = (
    "viagem_criada",
    "viagem_alterada",
    "viagem_desativada",
    "tipo_dia_criado",
    "tipo_dia_alterado",
    "excecao_definida",
)
_ACOES_REDE = {
    "paragem_criada": ("paragem", "Paragem {} criada"),
    "paragem_alterada": ("paragem", "Paragem {} alterada"),
    "paragem_desativada": ("paragem", "Paragem {} desativada"),
    "linha_criada": ("linha", "Linha {} criada"),
    "linha_alterada": ("linha", "Linha {} alterada"),
    "linha_desativada": ("linha", "Linha {} desativada"),
    "sequencia_alterada": ("linha", "Percurso da linha {} alterado"),
}
_ACOES_QUE_DESATIVAM = ("paragem_desativada", "linha_desativada")


class EventoInvalido(Exception):
    """A mensagem não é um evento que este consumidor saiba tratar."""


@dataclass(frozen=True)
class Evento:
    id_evento: str
    tipo_evento: str  # perturbacao | horario | rede
    texto: str
    correlation_id: str | None
    # Alvos diretos: pares (tipo, alvo_id) de subscrições
    alvos: tuple = ()
    # Perturbação numa paragem: subscreve também quem subscreve uma linha que passa nela
    paragem_com_linhas: str | None = None
    # Perturbação numa linha: subscreve também quem subscreve uma viagem dessa linha
    linha_com_viagens: str | None = None
    # Perturbação de âmbito periodo: a rede inteira (A-23), todos com uma subscrição ativa
    toda_a_rede: bool = False
    # Rede: o alvo (tipo, alvo_id) cujas subscrições passam a inativas depois de notificadas
    desativar: tuple | None = None


def correlation_id_de(corpo: bytes) -> str | None:
    """O correlation_id do evento, para os logs (None se não houver um com o formato certo)."""
    try:
        valor = json.loads(corpo).get("correlation_id")
    except (ValueError, UnicodeDecodeError, AttributeError):
        return None
    return valor if isinstance(valor, str) and 0 < len(valor) <= 128 else None


def _id_opcional(dados: dict, campo: str, tipo: str) -> str | None:
    """O ID do campo, ou None se for null; um valor com formato errado invalida o evento."""
    valor = dados.get(campo)
    if valor is None:
        return None
    if not alvo_valido(tipo, valor):
        raise EventoInvalido(f"{campo} inválido")
    return valor


def _perturbacao(dados: dict, base: dict) -> Evento:
    verbo = _ACOES_PERTURBACAO.get(dados.get("acao"))
    if verbo is None:
        raise EventoInvalido("ação da perturbação desconhecida")
    ambito, elemento = dados.get("ambito"), dados.get("elemento_id")
    # Âmbito periodo é a rede inteira (A-23): afeta todos os que têm uma subscrição ativa
    if ambito == "periodo":
        return Evento(texto=f"{verbo} na rede", toda_a_rede=True, **base)
    if ambito not in ("linha", "paragem", "viagem") or elemento is None:
        return Evento(texto=verbo, **base)
    if not alvo_valido(ambito, elemento):
        raise EventoInvalido("elemento_id inválido")
    return Evento(
        texto=f"{verbo} na {ambito} {elemento}",
        alvos=((ambito, elemento),),
        paragem_com_linhas=elemento if ambito == "paragem" else None,
        linha_com_viagens=elemento if ambito == "linha" else None,
        **base,
    )


def _horario(dados: dict, base: dict) -> Evento:
    if dados.get("acao") not in _ACOES_HORARIO:
        raise EventoInvalido("ação do horário desconhecida")
    viagem = _id_opcional(dados, "viagem_id", "viagem")
    linha = _id_opcional(dados, "linha_id", "linha")
    alvos = tuple(par for par in (("viagem", viagem), ("linha", linha)) if par[1] is not None)
    if viagem and linha:
        texto = f"Horário alterado na viagem {viagem} (linha {linha})"
    elif viagem:
        texto = f"Horário alterado na viagem {viagem}"
    elif linha:
        texto = f"Horário alterado na linha {linha}"
    else:
        texto = "Horário alterado"
    return Evento(texto=texto, alvos=alvos, **base)


def _rede(dados: dict, base: dict) -> Evento:
    acao = dados.get("acao")
    if acao not in _ACOES_REDE:
        raise EventoInvalido("ação da rede desconhecida")
    tipo, modelo = _ACOES_REDE[acao]
    alvo = _id_opcional(dados, "paragem_id" if tipo == "paragem" else "linha_id", tipo)
    if alvo is None:
        raise EventoInvalido("ID da rede em falta")
    return Evento(
        texto=modelo.format(alvo),
        alvos=((tipo, alvo),),
        desativar=(tipo, alvo) if acao in _ACOES_QUE_DESATIVAM else None,
        **base,
    )


def ler_evento(corpo: bytes) -> Evento:
    """Lê uma mensagem do Core; qualquer outra coisa é EventoInvalido."""
    try:
        evento = json.loads(corpo)
    except (ValueError, UnicodeDecodeError):
        raise EventoInvalido("corpo que não é JSON") from None
    if not isinstance(evento, dict):
        raise EventoInvalido("corpo que não é um objeto")
    tipo_evento = TIPOS.get(evento.get("tipo"))
    if tipo_evento is None:
        raise EventoInvalido("tipo de evento desconhecido")
    versao = evento.get("versao")
    if versao != VERSAO_SUPORTADA or isinstance(versao, bool):
        raise EventoInvalido("versão do evento desconhecida")
    id_evento = evento.get("id_evento")
    if not isinstance(id_evento, str) or _FORMATO_UUID.fullmatch(id_evento.lower()) is None:
        raise EventoInvalido("id_evento inválido")
    dados = evento.get("dados")
    if not isinstance(dados, dict):
        raise EventoInvalido("dados em falta")
    base = {
        "id_evento": str(uuid.UUID(id_evento)),
        "tipo_evento": tipo_evento,
        "correlation_id": correlation_id_de(corpo),
    }
    return {"perturbacao": _perturbacao, "horario": _horario, "rede": _rede}[tipo_evento](
        dados, base
    )
