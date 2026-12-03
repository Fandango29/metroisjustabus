"""Serviço Bilhetes e Validação: tipos de bilhete, emissão e validação."""

import logging
import os
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from app import (
    bilhetes,
    compra,
    metricas,
    pagamento,
    relay,
    repositorio,
    tipos_bilhete,
    validacao,
)
from app.autenticacao import Utilizador, exigir_papel
from app.metricas import MiddlewareMetricas
from app.observabilidade import MiddlewareCorrelacao, configurar_logs

configurar_logs("bilhetes")
logger = logging.getLogger(__name__)


@asynccontextmanager
async def _ciclo_de_vida(_app):
    """RF-22: o relay do outbox corre numa thread enquanto o Bilhetes está ligado (#59).

    RNF-12: o /metrics é servido noutra thread, na porta interna METRICAS_PORTA.
    Um broker em baixo, sem configuração ou uma porta de métricas ocupada não impedem o
    arranque nem as compras (RNF-01).
    """
    instancia = relay.arrancar()
    servidor_metricas = metricas.arrancar_servidor(os.getenv("METRICAS_PORTA"))
    yield
    metricas.parar_servidor(servidor_metricas)
    if instancia is not None:
        instancia.parar()


app = FastAPI(title="MetroIsJustABus - Bilhetes", version="0.1.0", lifespan=_ciclo_de_vida)
app.add_middleware(MiddlewareCorrelacao)
# Depois do MiddlewareCorrelacao, para ficar por fora dele e contar os 500 que ele devolve
app.add_middleware(MiddlewareMetricas, servico="bilhetes")

# RNF-09: rotas do backoffice só para o papel staff do realm
Staff = Annotated[Utilizador, Depends(exigir_papel("staff"))]
# RNF-09: a compra só para o papel passageiro; o passageiro_id é o sub do token
Passageiro = Annotated[Utilizador, Depends(exigir_papel("passageiro"))]
# RNF-09, #86: a validação só para o papel validador, que só vale em tokens do cliente validador
Validador = Annotated[Utilizador, Depends(exigir_papel("validador"))]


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


@app.exception_handler(compra.ChaveInvalida)
async def _chave_invalida(_pedido, _erro):
    return JSONResponse(status_code=400, content={"detail": compra.ChaveInvalida.mensagem})


@app.exception_handler(repositorio.TipoInativo)
async def _tipo_inativo(_pedido, _erro):
    return JSONResponse(
        status_code=409, content={"detail": "Este tipo de bilhete já não está à venda"}
    )


@app.exception_handler(repositorio.ChaveReutilizada)
async def _chave_reutilizada(_pedido, _erro):
    return JSONResponse(
        status_code=409,
        content={
            "detail": "Esta chave de idempotência já foi usada num pedido de compra diferente: "
            "usar uma chave nova para cada compra"
        },
    )


@app.exception_handler(repositorio.ChaveValidacaoReutilizada)
async def _chave_validacao_reutilizada(_pedido, _erro):
    return JSONResponse(
        status_code=409,
        content={
            "detail": "Esta chave de idempotência já foi usada num pedido de validação "
            "diferente: usar uma chave nova para cada validação"
        },
    )


@app.exception_handler(repositorio.BilheteNaoEncontrado)
async def _bilhete_nao_encontrado(_pedido, _erro):
    return JSONResponse(status_code=404, content={"detail": "Bilhete não encontrado"})


@app.exception_handler(pagamento.PagamentoRecusado)
async def _pagamento_recusado(_pedido, _erro):
    return JSONResponse(
        status_code=402,
        content={"detail": "Pagamento recusado: o bilhete não foi emitido"},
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


def _auditoria_compra(utilizador: Utilizador, acao: str, bilhete) -> None:
    """RNF-09: quem comprou o quê; o correlation_id entra pelo formatador (RNF-12).

    Só o sub do Keycloak e IDs: nem o token, nem a chave de idempotência, nem o código.
    """
    logger.info(
        "bilhete emitido" if acao == "emitido" else "compra repetida",
        extra={
            "dados": {
                "sub": utilizador.sub,
                "acao": acao,
                "bilhete_id": bilhete["id"],
                "tipo_bilhete_id": bilhete["tipo_id"],
            }
        },
    )


@app.post("/bilhetes", status_code=201)
async def comprar_bilhete(pedido: Request, utilizador: Passageiro):
    """RF-22, RF-23: o passageiro compra um bilhete, com pagamento simulado (A-10).

    Só com o papel passageiro (RNF-09): sem token 401, sem o papel 403. O bilhete fica com o
    sub do token, nunca com um valor do pedido (RNF-11). Corpo {"tipo_id": "..."} e cabeçalho
    Idempotency-Key (1 a 100 letras, algarismos, - ou _), sem ele ou inválido 400. Devolve 201
    com o bilhete (id, código, tipo, estado emitido, viagens restantes e preço pago, que é o
    preço do tipo nesta compra). O estado é sempre calculado no momento da resposta (RF-25). A
    mesma chave do mesmo passageiro com o mesmo tipo devolve 200 com o mesmo bilhete, sem criar
    outro, também com pedidos ao mesmo tempo (RNF-03), já com o estado desse momento; com outro
    tipo 409. Tipo inexistente 404, desativado 409, corpo inválido 422. Nos ambientes de teste,
    "simular_falha_pagamento": true força a falha do pagamento: 402 e nenhum bilhete.
    """
    chave = compra.ler_chave(pedido.headers.get(compra.CABECALHO_CHAVE))
    lido = compra.ler_pedido(await tipos_bilhete.ler_corpo(pedido))
    bilhete, criado = await run_in_threadpool(
        repositorio.comprar_bilhete, utilizador.sub, chave, lido["tipo_id"], lido["simular_falha"]
    )
    _auditoria_compra(utilizador, "emitido" if criado else "compra_repetida", bilhete)
    corpo = bilhetes.representacao(bilhete, bilhetes.agora())
    return corpo if criado else JSONResponse(status_code=200, content=corpo)


def _ler_id_bilhete(texto: str) -> int:
    """ID de bilhete do caminho; o que não for um ID possível dá 404 sem o repetir."""
    valor = validacao.id_bilhete(texto)
    if valor is None:
        raise repositorio.BilheteNaoEncontrado
    return valor


def _consultado(bilhete, instante) -> dict:
    """RF-24: a representação do bilhete (estado calculado no instante) com o nome do tipo."""
    return {**bilhetes.representacao(bilhete, instante), "tipo_nome": bilhete["tipo_nome"]}


def _registar_consulta(utilizador: Utilizador, contagem: int) -> None:
    """RF-24: só o sub e quantos bilhetes foram devolvidos; nunca os códigos (RNF-10)."""
    logger.info(
        "bilhetes consultados", extra={"dados": {"sub": utilizador.sub, "contagem": contagem}}
    )


# /bilhetes/meus antes de /bilhetes/{bilhete_id}: as rotas são comparadas por ordem
@app.get("/bilhetes/meus")
async def listar_os_meus_bilhetes(utilizador: Passageiro):
    """RF-24: os bilhetes do passageiro do token, do mais recente para o mais antigo.

    Só com o papel passageiro (RNF-09): sem token 401, sem o papel 403. Só os bilhetes do sub
    do token, nunca de um parâmetro. Cada um com o código (para o QR), o tipo, o estado
    calculado neste momento (RF-25), as viagens restantes, o início e o fim da validade em hora
    de Lisboa (vazios num passe ainda não validado) e o preço pago. Sem bilhetes, lista vazia.
    """
    lidos = await run_in_threadpool(repositorio.listar_bilhetes_do_passageiro, utilizador.sub)
    instante = bilhetes.agora()
    _registar_consulta(utilizador, len(lidos))
    return [_consultado(bilhete, instante) for bilhete in lidos]


@app.get("/bilhetes/{bilhete_id}")
async def obter_o_meu_bilhete(bilhete_id: str, utilizador: Passageiro):
    """RF-24: um bilhete do passageiro do token, com os campos de GET /bilhetes/meus.

    Só com o papel passageiro (RNF-09). O bilhete de outro passageiro dá 404, como o
    inexistente ou um ID inválido: a resposta não revela que existe.
    """
    bilhete_id = _ler_id_bilhete(bilhete_id)
    bilhete = await run_in_threadpool(
        repositorio.obter_bilhete_do_passageiro, utilizador.sub, bilhete_id
    )
    _registar_consulta(utilizador, 1)
    return _consultado(bilhete, bilhetes.agora())


def _auditoria_validacao(utilizador: Utilizador, resultado) -> None:
    """RNF-09: quem validou e o que se decidiu; o correlation_id entra pelo formatador.

    Só o sub do validador, o resultado, o motivo e o bilhete_id (None se o código não existe):
    nunca o código do bilhete, a chave de idempotência nem o token (RNF-10, RNF-11).
    """
    decisao = resultado.decisao
    if resultado.validacao is not None and not resultado.nova:
        acao = "validacao_repetida"
    elif decisao.revalidacao:
        acao = "revalidacao"
    else:
        acao = decisao.resultado
    bilhete_id = None
    if resultado.validacao is not None:
        bilhete_id = resultado.validacao["bilhete_id"]
    elif resultado.bilhete is not None:
        bilhete_id = resultado.bilhete["id"]
    logger.info(
        "bilhete validado" if decisao.resultado == bilhetes.ACEITE else "validação recusada",
        extra={
            "dados": {
                "sub": utilizador.sub,
                "acao": acao,
                "resultado": decisao.resultado,
                "motivo": decisao.motivo,
                "bilhete_id": bilhete_id,
            }
        },
    )


@app.post("/validacoes", status_code=201)
async def validar_bilhete(pedido: Request, utilizador: Validador):
    """RF-30 a RF-34, A-03: o validador pede a validação de um bilhete numa viagem.

    Só com o papel validador, num token do cliente validador (RNF-09): sem token 401, sem o
    papel 403 (um token da Web App nunca valida). Cabeçalho Idempotency-Key (como na compra;
    sem ele ou inválido 400). Corpo {codigo, linha_id, viagem_id, data_servico, paragem_id,
    instante}, todos obrigatórios: data_servico AAAA-MM-DD (a data da viagem no Core, A-17) e
    instante ISO 8601 com segundos e fuso, no máximo 24 h antes e 5 min depois da receção do
    pedido (senão 422, com a mesma mensagem dos dois lados). Os IDs da rede guardam-se como
    chegam, sem perguntar ao Core (RNF-01).

    A regra é a de bilhetes.decidir_validacao, no instante do pedido: código desconhecido,
    recusada inexistente; já validado nesta viagem e data, aceite como revalidação (A-03, antes
    do esgotado e do expirado: não gasta viagem nem regista nada); antes da compra, recusada
    antes_da_compra; esgotado ou expirado, recusada com esse motivo; senão aceite, e o bilhete
    é atualizado (uma viagem a menos, ou o passe ativado na primeira validação, RF-34).

    Respostas (RF-32): 201 numa aceite nova (registada e com o evento BilheteValidado); 200 na
    repetição do mesmo pedido com a mesma chave (a mesma validação, sem outra, RF-33), na
    revalidação e nas recusadas (que nunca se registam). A mesma chave noutro pedido dá 409.
    """
    chegada = bilhetes.agora()
    chave = compra.ler_chave(pedido.headers.get(compra.CABECALHO_CHAVE))
    lido = validacao.ler_pedido(await tipos_bilhete.ler_corpo(pedido), chegada)
    resultado = await run_in_threadpool(
        repositorio.validar_bilhete, utilizador.sub, chave, lido
    )
    _auditoria_validacao(utilizador, resultado)
    corpo = validacao.resposta(resultado)
    return corpo if resultado.nova else JSONResponse(status_code=200, content=corpo)


@app.get("/validacoes")
async def listar_validacoes(pedido: Request, utilizador: Staff):
    """RF-35: o staff consulta a atividade de validação por bilhete, linha, viagem e período.

    Só com o papel staff (RNF-09). Filtros opcionais na query: bilhete_id, linha_id, viagem_id,
    desde e ate (ISO 8601 com segundos e fuso; ate exclusivo). Paginação com limite (1 a 100,
    50 por omissão) e pagina (a partir de 1); tem_seguinte diz se há mais. Ordem: da validação
    mais recente para a mais antiga. Cada validação tem o bilhete_id, o tipo, a linha, a
    viagem, a data de serviço, a paragem e o instante; nunca o código do bilhete, o
    passageiro_id nem o validador_id. Filtros desconhecidos, repetidos ou inválidos dão 422.
    """
    filtros = validacao.ler_filtros(pedido.query_params.multi_items())
    lidas, tem_seguinte = await run_in_threadpool(repositorio.listar_validacoes, filtros)
    logger.info(
        "validações consultadas",
        extra={"dados": {"sub": utilizador.sub, "contagem": len(lidas)}},
    )
    return {
        "validacoes": [validacao.item_da_atividade(v) for v in lidas],
        "pagina": filtros["pagina"],
        "limite": filtros["limite"],
        "tem_seguinte": tem_seguinte,
    }
