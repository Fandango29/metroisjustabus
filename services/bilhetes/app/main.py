"""Serviço Bilhetes e Validação: tipos de bilhete, emissão e validação."""

import logging
import os
from typing import Annotated

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from app import repositorio, tipos_bilhete
from app.autenticacao import Utilizador, exigir_papel
from app.observabilidade import MiddlewareCorrelacao, configurar_logs

configurar_logs("bilhetes")
logger = logging.getLogger(__name__)

app = FastAPI(title="MetroIsJustABus - Bilhetes", version="0.1.0")
app.add_middleware(MiddlewareCorrelacao)

# RNF-09: rotas do backoffice só para o papel staff do realm
Staff = Annotated[Utilizador, Depends(exigir_papel("staff"))]


@app.exception_handler(repositorio.DadosInvalidos)
async def _dados_invalidos(_pedido, erro: repositorio.DadosInvalidos):
    return JSONResponse(status_code=422, content={"detail": erro.mensagem})


@app.exception_handler(repositorio.TipoNaoEncontrado)
async def _tipo_nao_encontrado(_pedido, _erro):
    return JSONResponse(status_code=404, content={"detail": "Tipo de bilhete não encontrado"})


@app.exception_handler(repositorio.TipoJaExiste)
async def _tipo_ja_existe(_pedido, _erro):
    return JSONResponse(
        status_code=409, content={"detail": "Já existe um tipo de bilhete com esse ID"}
    )


@app.get("/health")
def health():
    """RNF-12: verificação de saúde do serviço."""
    return {"status": "ok"}


@app.get("/version")
def version():
    """RNF-17: versão em execução, identificada pelo SHA do commit."""
    return {"servico": "bilhetes", "commit": os.getenv("APP_COMMIT_SHA", "desconhecido")}


@app.get("/tipos-bilhete")
def listar_tipos_bilhete():
    """RF-20: lista os tipos de bilhete ativos com preço, validade, condições e n.º de viagens."""
    return repositorio.obter_tipos_bilhete_ativos()


def _ler_id_tipo(texto: str) -> str:
    """ID de tipo do caminho; o que não for um ID possível dá 404 sem o repetir."""
    if tipos_bilhete.id_valido(texto):
        return texto
    raise repositorio.TipoNaoEncontrado


def _auditoria(utilizador: Utilizador, acao: str, tipo_id: str, **outros) -> None:
    """RNF-09: quem fez o quê; o correlation_id entra pelo formatador dos logs (RNF-12).

    Só o sub do Keycloak e IDs: nem o token, nem o nome ou as condições (texto do staff).
    """
    logger.info(
        f"tipo de bilhete {acao}",
        extra={
            "dados": {"sub": utilizador.sub, "acao": acao, "tipo_bilhete_id": tipo_id, **outros}
        },
    )


@app.post("/tipos-bilhete", status_code=201)
async def criar_tipo_bilhete(pedido: Request, utilizador: Staff):
    """RF-21: o staff cria um tipo de bilhete, ativo para venda.

    Só com o papel staff (RNF-09): sem token 401, sem o papel 403. Devolve 201 com o tipo.
    Dados inválidos dão 422: preço que não é um inteiro positivo de cêntimos, validade_tipo
    fora de minutos e mes_civil, validade_minutos em falta (minutos) ou a mais (mes_civil),
    viagens que não são um inteiro positivo, viagens ilimitadas fora dos passes (mes_civil ou
    pelo menos 1440 minutos), nome ou condições vazios, id fora do formato, campos
    desconhecidos. Um id que já existe dá 409.
    """
    novo = tipos_bilhete.validar_criacao(await tipos_bilhete.ler_corpo(pedido))
    tipo = await run_in_threadpool(repositorio.criar_tipo_bilhete, novo)
    _auditoria(utilizador, "criado", tipo["id"])
    return tipos_bilhete.representacao(tipo)


@app.patch("/tipos-bilhete/{tipo_id}")
async def alterar_tipo_bilhete(tipo_id: str, pedido: Request, utilizador: Staff):
    """RF-21: o staff altera os campos enviados de um tipo de bilhete.

    Só com o papel staff (RNF-09). As regras do POST aplicam-se ao tipo depois de alterado;
    null limpa validade_minutos ou viagens. O id e o ativo não se alteram. Os bilhetes já
    comprados guardam o preço pago e não mudam. Inexistente dá 404; dados inválidos 422.
    """
    tipo_id = _ler_id_tipo(tipo_id)
    alteracoes = tipos_bilhete.validar_alteracao(await tipos_bilhete.ler_corpo(pedido))
    tipo = await run_in_threadpool(repositorio.alterar_tipo_bilhete, tipo_id, alteracoes)
    _auditoria(utilizador, "alterado", tipo_id)
    return tipos_bilhete.representacao(tipo)


@app.post("/tipos-bilhete/{tipo_id}/desativar")
async def desativar_tipo_bilhete(tipo_id: str, utilizador: Staff):
    """RF-21: o staff desativa um tipo de bilhete para novas vendas.

    Só com o papel staff (RNF-09). Deixa de aparecer em GET /tipos-bilhete; os bilhetes já
    emitidos desse tipo não mudam. Desativar um já desativado não dá erro (idempotente).
    Inexistente dá 404. O tipo nunca se apaga (A-15).
    """
    tipo_id = _ler_id_tipo(tipo_id)
    tipo, mudou = await run_in_threadpool(repositorio.desativar_tipo_bilhete, tipo_id)
    _auditoria(utilizador, "desativado", tipo_id, ja_estava_desativado=not mudou)
    return tipos_bilhete.representacao(tipo)
