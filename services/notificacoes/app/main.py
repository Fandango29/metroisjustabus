"""Serviço Notificações: subscrições, preferências e envio de notificações."""

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import metricas
from app.metricas import MiddlewareMetricas
from app.observabilidade import MiddlewareCorrelacao, configurar_logs

configurar_logs("notificacoes")


@asynccontextmanager
async def _ciclo_de_vida(_app):
    """RNF-12: o /metrics é servido numa thread, na porta interna METRICAS_PORTA.

    Uma porta de métricas ocupada ou inválida não impede o arranque (RNF-01).
    """
    servidor_metricas = metricas.arrancar_servidor(os.getenv("METRICAS_PORTA"))
    yield
    metricas.parar_servidor(servidor_metricas)


app = FastAPI(title="MetroIsJustABus - Notificações", version="0.1.0", lifespan=_ciclo_de_vida)
app.add_middleware(MiddlewareCorrelacao)
# Depois do MiddlewareCorrelacao, para ficar por fora dele e contar os 500 que ele devolve
app.add_middleware(MiddlewareMetricas, servico="notificacoes")


@app.get("/health")
def health():
    """RNF-12: verificação de saúde do serviço."""
    return {"status": "ok"}


@app.get("/version")
def version():
    """RNF-17: versão em execução, identificada pelo SHA do commit."""
    return {"servico": "notificacoes", "commit": os.getenv("APP_COMMIT_SHA", "desconhecido")}
