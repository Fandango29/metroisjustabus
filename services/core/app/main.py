"""Serviço Core: rede, linhas, paragens e horários."""

import os

from fastapi import FastAPI, HTTPException

from app import repositorio
from app.observabilidade import MiddlewareCorrelacao, configurar_logs

configurar_logs("core")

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


@app.get("/paragens/{paragem_id}")
def consultar_paragem(paragem_id: str):
    """RF-03: devolve uma paragem e as linhas ativas que a servem, ordenadas pelo ID.

    Consulta pública, sem conta (A-22); as linhas inativas não aparecem (A-15).
    """
    paragem = repositorio.obter_paragem(paragem_id)
    if paragem is None:
        raise HTTPException(status_code=404, detail="Paragem não encontrada")
    return paragem
