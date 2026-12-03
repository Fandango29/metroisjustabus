"""Serviço Notificações: subscrições, preferências e envio de notificações."""

import logging
import os
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, Request, Response
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from app import consumidor, metricas, repositorio, subscricoes
from app.autenticacao import Utilizador, exigir_papel
from app.metricas import MiddlewareMetricas
from app.observabilidade import MiddlewareCorrelacao, configurar_logs

configurar_logs("notificacoes")
logger = logging.getLogger(__name__)

Passageiro = Annotated[Utilizador, Depends(exigir_papel("passageiro"))]


@asynccontextmanager
async def _ciclo_de_vida(_app):
    """RNF-12: o /metrics é servido numa thread, na porta interna METRICAS_PORTA.

    Uma porta de métricas ocupada ou inválida não impede o arranque (RNF-01).
    """
    servidor_metricas = metricas.arrancar_servidor(os.getenv("METRICAS_PORTA"))
    # RF-60: consome os eventos do Core; sem base ou broker configurados não arranca (RNF-01)
    consumo = consumidor.arrancar()
    yield
    if consumo is not None:
        consumo.parar()
    metricas.parar_servidor(servidor_metricas)


app = FastAPI(title="MetroIsJustABus - Notificações", version="0.1.0", lifespan=_ciclo_de_vida)
app.add_middleware(MiddlewareCorrelacao)
# Depois do MiddlewareCorrelacao, para ficar por fora dele e contar os 500 que ele devolve
app.add_middleware(MiddlewareMetricas, servico="notificacoes")


@app.exception_handler(subscricoes.DadosInvalidos)
async def _dados_invalidos(_pedido, erro: subscricoes.DadosInvalidos):
    return JSONResponse(status_code=422, content={"detail": erro.mensagem})


@app.exception_handler(repositorio.LimiteDeSubscricoes)
async def _limite(_pedido, _erro):
    return JSONResponse(
        status_code=422,
        content={
            "detail": f"Limite de {subscricoes.MAX_SUBSCRICOES} subscrições atingido: "
            "remover alguma antes de subscrever"
        },
    )


@app.exception_handler(repositorio.SubscricaoNaoEncontrada)
async def _subscricao_nao_encontrada(_pedido, _erro):
    return JSONResponse(status_code=404, content={"detail": "Subscrição não encontrada"})


def _auditoria(utilizador: Utilizador, acao: str, **campos) -> None:
    """Só o sub, a ação e IDs: nunca o token nem dados do pedido."""
    logger.info(
        "subscrições",
        extra={"dados": {"sub": utilizador.sub, "acao": acao, **campos}},
    )


@app.get("/health")
def health():
    """RNF-12: verificação de saúde do serviço."""
    return {"status": "ok"}


@app.get("/version")
def version():
    """RNF-17: versão em execução, identificada pelo SHA do commit."""
    return {"servico": "notificacoes", "commit": os.getenv("APP_COMMIT_SHA", "desconhecido")}


@app.post("/subscricoes", status_code=201)
async def subscrever(pedido: Request, utilizador: Passageiro):
    """RF-52: o passageiro subscreve uma linha, uma paragem ou uma viagem.

    Corpo {"tipo": "linha"|"paragem"|"viagem", "alvo_id": "..."}. A subscrição fica com o sub
    do token. 201 se for nova; a mesma subscrição outra vez devolve 200 com a existente, sem
    duplicar. O alvo não é confirmado no Core (RNF-01): só o formato. Corpo inválido ou mais de
    100 subscrições: 422.
    """
    tipo, alvo_id = subscricoes.ler_subscricao(await subscricoes.ler_corpo(pedido))
    subscricao, nova = await run_in_threadpool(
        repositorio.criar_subscricao, utilizador.sub, tipo, alvo_id
    )
    _auditoria(
        utilizador,
        "subscricao_criada" if nova else "subscricao_repetida",
        subscricao_id=subscricao["id"],
        tipo=tipo,
    )
    corpo = subscricoes.representacao(subscricao)
    return corpo if nova else JSONResponse(status_code=200, content=corpo)


@app.get("/subscricoes")
async def listar_subscricoes(utilizador: Passageiro):
    """RF-53: as subscrições do próprio passageiro, da mais recente para a mais antiga."""
    proprias = await run_in_threadpool(repositorio.listar_subscricoes, utilizador.sub)
    return [subscricoes.representacao(s) for s in proprias]


@app.delete("/subscricoes/{subscricao_id}", status_code=204)
async def remover_subscricao(subscricao_id: str, utilizador: Passageiro):
    """RF-53: o passageiro remove uma subscrição sua.

    A de outro passageiro, a inexistente e um ID inválido dão o mesmo 404, para não revelar
    que existe.
    """
    identificador = subscricoes.ler_id(subscricao_id)
    if identificador is None:
        raise repositorio.SubscricaoNaoEncontrada
    await run_in_threadpool(repositorio.remover_subscricao, utilizador.sub, identificador)
    _auditoria(utilizador, "subscricao_removida", subscricao_id=identificador)
    return Response(status_code=204)


@app.get("/notificacoes")
async def listar_notificacoes(pedido: Request, utilizador: Passageiro):
    """RF-61: a caixa de entrada do próprio passageiro (canal app), das mais recentes para as
    mais antigas.

    Paginação com limite (1 a 100, 50 por omissão) e pagina (a partir de 1); tem_seguinte diz
    se há mais. Parâmetros desconhecidos, repetidos ou inválidos dão 422. Cada item tem só o
    id, o tipo de evento, o texto e a data; nunca o passageiro_id.
    """
    limite, pagina = subscricoes.ler_paginacao(pedido.query_params.multi_items())
    lidas, tem_seguinte = await run_in_threadpool(
        repositorio.listar_notificacoes, utilizador.sub, limite, pagina
    )
    return {
        "notificacoes": [subscricoes.representacao_notificacao(n) for n in lidas],
        "pagina": pagina,
        "limite": limite,
        "tem_seguinte": tem_seguinte,
    }


@app.get("/preferencias")
async def obter_preferencias(utilizador: Passageiro):
    """RF-54: as preferências do passageiro; sem registo, canal app e todos os tipos de evento."""
    return await run_in_threadpool(repositorio.obter_preferencias, utilizador.sub)


@app.put("/preferencias")
async def definir_preferencias(pedido: Request, utilizador: Passageiro):
    """RF-54: o passageiro define os canais (app, email) e os tipos de evento (perturbacao,
    horario, rede) que quer receber. Listas vazias ou valores desconhecidos: 422."""
    canais, tipos_evento = subscricoes.ler_preferencias(await subscricoes.ler_corpo(pedido))
    guardadas = await run_in_threadpool(
        repositorio.guardar_preferencias, utilizador.sub, canais, tipos_evento
    )
    _auditoria(utilizador, "preferencias_definidas")
    return guardadas
