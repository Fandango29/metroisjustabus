"""Serviço Core: rede, linhas, paragens e horários."""

import logging
import os
import re
from datetime import date, datetime

from fastapi import FastAPI, HTTPException

from app import repositorio
from app.observabilidade import MiddlewareCorrelacao, configurar_logs
from app.repositorio import FUSO

configurar_logs("core")
logger = logging.getLogger(__name__)

_FORMATO_DATA = re.compile(r"\d{4}-\d{2}-\d{2}")
_FORMATO_INSTANTE = re.compile(
    r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2})?(Z|[+-]\d{2}:\d{2})?", re.ASCII
)
_FORMATO_LIMITE = re.compile(r"\d{1,2}", re.ASCII)
LIMITE_POR_OMISSAO = 5
LIMITE_MAXIMO = 20

app = FastAPI(title="MetroIsJustABus - Core", version="0.1.1")
app.add_middleware(MiddlewareCorrelacao)


@app.get("/health")
def health():
    """RNF-12: verificação de saúde do serviço."""
    return {"status": "ok"}


@app.get("/version")
def version():
    """RNF-17: versão em execução, identificada pelo SHA do commit."""
    return {"servico": "core", "commit": os.getenv("APP_COMMIT_SHA", "desconhecido")}


@app.get("/linhas")
def listar_linhas():
    """RF-01: lista as linhas da rede."""
    return repositorio.obter_linhas()


@app.get("/linhas/{linha_id}/paragens")
def listar_paragens(linha_id: str):
    """RF-02: lista as paragens de uma linha, pela ordem do percurso."""
    paragens = repositorio.obter_paragens(linha_id)
    if paragens is None:
        raise HTTPException(status_code=404, detail="Linha não encontrada")
    return paragens


def _hoje() -> date:
    """Data de hoje no fuso da rede (A-17)."""
    return datetime.now(FUSO).date()


def _ler_data(texto: str) -> date:
    """Lê uma data AAAA-MM-DD; qualquer outra forma dá 422 sem repetir o valor recebido."""
    try:
        if not _FORMATO_DATA.fullmatch(texto):
            raise ValueError
        return date.fromisoformat(texto)
    except ValueError:
        raise HTTPException(
            status_code=422, detail="Data inválida: usar o formato AAAA-MM-DD"
        ) from None


@app.get("/linhas/{linha_id}/horario")
def consultar_horario(linha_id: str, data: str | None = None):
    """RF-04: horário de uma linha para uma data, de acordo com o tipo de dia dessa data.

    Consulta pública, sem conta (A-22). Sem data, usa o dia de hoje em Europe/Lisbon (A-17).
    O tipo de dia vem do calendário de exceções ou, se a data não estiver lá, do dia da
    semana (A-07). As viagens depois da meia-noite pertencem ao dia de serviço anterior e
    aparecem como 24:30 (A-17). Só aparecem viagens ativas; linha inativa dá 404 (A-15).
    Cada viagem traz o estado segundo as perturbações em vigor na partida (RF-08): as
    canceladas continuam no horário, as atrasadas trazem atraso_minutos e as horas ajustadas,
    e as paragens não servidas de um desvio vêm com servida: false.
    """
    dia = _hoje() if data is None else _ler_data(data)
    horario = repositorio.obter_horario(linha_id, dia)
    if horario is None:
        raise HTTPException(status_code=404, detail="Linha não encontrada")
    logger.info(
        "horário consultado",
        extra={
            "dados": {
                "linha_id": linha_id,
                "data": dia.isoformat(),
                "tipo_dia": horario["tipo_dia"]["id"],
                "viagens": len(horario["viagens"]),
            }
        },
    )
    return {"linha_id": linha_id, "data": dia.isoformat(), **horario}


@app.get("/viagens/{viagem_id}")
def consultar_viagem(viagem_id: str, data: str | None = None):
    """RF-06: detalhe de uma viagem numa data: linha, partida, passagens pela ordem e estado.

    Consulta pública, sem conta (A-22). Sem data, usa o dia de hoje em Europe/Lisbon (A-17).
    A data é a do dia de serviço: a viagem das 24:30 consulta-se com a data do dia anterior
    (A-17). Viagem inexistente, inativa ou de linha inativa dá 404 (A-15); data cujo tipo de
    dia não é o da viagem também dá 404, com o tipo de dia em que ela circula (A-07). O estado
    é "normal" sem perturbações, ou atrasada, cancelada ou desviada segundo as perturbações em
    vigor na partida (RF-08), com atraso_minutos e servida: false como no horário.
    """
    dia = _hoje() if data is None else _ler_data(data)
    try:
        viagem = repositorio.obter_viagem(viagem_id, dia)
    except repositorio.ViagemNaoCircula as erro:
        nome = erro.tipo_dia["nome"]  # "Dia útil" passa a "dia útil" a meio da frase
        raise HTTPException(
            status_code=404,
            detail=f"A viagem não se realiza nesta data: circula em {nome[:1].lower()}{nome[1:]}",
        ) from None
    if viagem is None:
        raise HTTPException(status_code=404, detail="Viagem não encontrada")
    logger.info(
        "viagem consultada",
        extra={
            "dados": {
                "viagem_id": viagem_id,
                "data": dia.isoformat(),
                "estado": viagem["estado"],
                "passagens": len(viagem["passagens"]),
            }
        },
    )
    return {**viagem, "data": dia.isoformat()}


@app.get("/paragens/{paragem_id}")
def consultar_paragem(paragem_id: str):
    """RF-03: devolve uma paragem e as linhas ativas que a servem, ordenadas pelo ID.

    Consulta pública, sem conta (A-22); as linhas inativas não aparecem (A-15).
    """
    paragem = repositorio.obter_paragem(paragem_id)
    if paragem is None:
        raise HTTPException(status_code=404, detail="Paragem não encontrada")
    return paragem


def _agora() -> datetime:
    """Data e hora atuais no fuso da rede (A-17)."""
    return datetime.now(FUSO)


def _ler_instante(texto: str) -> datetime:
    """Lê AAAA-MM-DDTHH:MM[:SS], com fuso opcional; sem fuso é hora de Lisboa.

    Qualquer outra forma dá 422 sem repetir o valor recebido.
    """
    try:
        if not _FORMATO_INSTANTE.fullmatch(texto):
            raise ValueError
        instante = datetime.fromisoformat(texto)
    except ValueError:
        raise HTTPException(
            status_code=422, detail="Data e hora inválidas: usar o formato AAAA-MM-DDTHH:MM"
        ) from None
    if instante.tzinfo is None:
        return instante.replace(tzinfo=FUSO)
    return instante.astimezone(FUSO)


def _ler_limite(texto: str) -> int:
    """Lê um inteiro de 1 a LIMITE_MAXIMO; qualquer outro valor dá 422 sem o repetir."""
    if _FORMATO_LIMITE.fullmatch(texto) and 1 <= int(texto) <= LIMITE_MAXIMO:
        return int(texto)
    raise HTTPException(
        status_code=422,
        detail=f"Limite inválido: usar um número inteiro de 1 a {LIMITE_MAXIMO}",
    )


@app.get("/paragens/{paragem_id}/proximas-passagens")
def proximas_passagens(paragem_id: str, limite: str | None = None, a_partir_de: str | None = None):
    """RF-05: próximas passagens numa paragem, de todas as linhas que a servem.

    Consulta pública, sem conta (A-22). Devolve até `limite` passagens (5 por omissão, 20 no
    máximo) a partir de agora em Europe/Lisbon, ou de `a_partir_de`, ordenadas pela hora.
    Junta o fim do dia de serviço anterior (horas acima de 24:00) com o dia atual (A-17).
    Sem mais passagens nesse dia devolve uma lista vazia; paragem inexistente dá 404.
    O estado é "prevista" ou o da viagem segundo as perturbações (RF-08); a hora já vem com o
    atraso, e as canceladas e as não servidas (servida: false) continuam na lista.
    """
    instante = _agora() if a_partir_de is None else _ler_instante(a_partir_de)
    maximo = LIMITE_POR_OMISSAO if limite is None else _ler_limite(limite)
    passagens = repositorio.obter_proximas_passagens(paragem_id, instante, maximo)
    if passagens is None:
        raise HTTPException(status_code=404, detail="Paragem não encontrada")
    logger.info(
        "próximas passagens consultadas",
        extra={
            "dados": {
                "paragem_id": paragem_id,
                "a_partir_de": instante.isoformat(),
                "limite": maximo,
                "passagens": len(passagens),
            }
        },
    )
    return passagens
