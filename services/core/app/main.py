"""Serviço Core: rede, linhas, paragens e horários."""

import logging
import os
import re
from datetime import date, datetime
from zoneinfo import ZoneInfo

from fastapi import FastAPI, HTTPException

from app import repositorio
from app.observabilidade import MiddlewareCorrelacao, configurar_logs

configurar_logs("core")
logger = logging.getLogger(__name__)

FUSO = ZoneInfo("Europe/Lisbon")
_FORMATO_DATA = re.compile(r"\d{4}-\d{2}-\d{2}")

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


@app.get("/paragens/{paragem_id}")
def consultar_paragem(paragem_id: str):
    """RF-03: devolve uma paragem e as linhas ativas que a servem, ordenadas pelo ID.

    Consulta pública, sem conta (A-22); as linhas inativas não aparecem (A-15).
    """
    paragem = repositorio.obter_paragem(paragem_id)
    if paragem is None:
        raise HTTPException(status_code=404, detail="Paragem não encontrada")
    return paragem
