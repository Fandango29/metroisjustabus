"""Serviço Core: rede, linhas, paragens, horários e perturbações."""

import logging
import os
import re
from contextlib import asynccontextmanager
from datetime import date, datetime
from typing import Annotated

import psycopg
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from app import lotacao, metricas, perturbacoes, pesquisa, rede, relay, repositorio
from app.autenticacao import Utilizador, exigir_papel
from app.metricas import MiddlewareMetricas
from app.observabilidade import MiddlewareCorrelacao, configurar_logs
from app.repositorio import FUSO

configurar_logs("core")
logger = logging.getLogger(__name__)

_FORMATO_DATA = re.compile(r"\d{4}-\d{2}-\d{2}")
_FORMATO_LIMITE = re.compile(r"\d{1,2}", re.ASCII)
_FORMATO_ID_PERTURBACAO = re.compile(r"[1-9]\d{0,9}", re.ASCII)
_MAX_ID_PERTURBACAO = 2**31 - 1  # INTEGER do PostgreSQL
LIMITE_POR_OMISSAO = 5
LIMITE_MAXIMO = 20

@asynccontextmanager
async def _ciclo_de_vida(_app):
    """RF-13: o relay do outbox corre numa thread enquanto o Core está ligado; RF-41: o
    consumidor do BilheteValidado (lotação) corre noutra.

    RNF-12: o /metrics é servido noutra thread, na porta interna METRICAS_PORTA.
    Um broker em baixo, sem configuração ou uma porta de métricas ocupada não impedem o
    arranque (RNF-01).
    """
    instancia = relay.arrancar()
    consumidor = lotacao.arrancar()
    servidor_metricas = metricas.arrancar_servidor(os.getenv("METRICAS_PORTA"))
    yield
    metricas.parar_servidor(servidor_metricas)
    if consumidor is not None:
        consumidor.parar()
    if instancia is not None:
        instancia.parar()


app = FastAPI(title="MetroIsJustABus - Core", version="0.1.1", lifespan=_ciclo_de_vida)
app.add_middleware(MiddlewareCorrelacao)
# Depois do MiddlewareCorrelacao, para ficar por fora dele e contar os 500 que ele devolve
app.add_middleware(MiddlewareMetricas, servico="core")

# RNF-09: rotas do backoffice só para o papel staff do realm
Staff = Annotated[Utilizador, Depends(exigir_papel("staff"))]


@app.exception_handler(repositorio.DadosInvalidos)
async def _dados_invalidos(_pedido, erro: repositorio.DadosInvalidos):
    return JSONResponse(status_code=422, content={"detail": erro.mensagem})


@app.exception_handler(repositorio.PerturbacaoNaoEncontrada)
async def _perturbacao_nao_encontrada(_pedido, _erro):
    return JSONResponse(status_code=404, content={"detail": "Perturbação não encontrada"})


@app.exception_handler(repositorio.PerturbacaoEncerrada)
async def _perturbacao_encerrada(_pedido, _erro):
    return JSONResponse(
        status_code=409,
        content={"detail": "A perturbação está encerrada e já não pode ser alterada"},
    )


@app.exception_handler(repositorio.RecursoNaoEncontrado)
async def _recurso_nao_encontrado(_pedido, erro: repositorio.RecursoNaoEncontrado):
    return JSONResponse(status_code=404, content={"detail": erro.mensagem})


@app.exception_handler(repositorio.Conflito)
async def _conflito(_pedido, erro: repositorio.Conflito):
    return JSONResponse(status_code=409, content={"detail": erro.mensagem})


@app.get("/health")
def health():
    """RNF-12: verificação de saúde do serviço."""
    return {"status": "ok"}


@app.get("/version")
def version():
    """RNF-17: versão em execução, identificada pelo SHA do commit."""
    return {"servico": "core", "commit": os.getenv("APP_COMMIT_SHA", "desconhecido")}


def _ler_pesquisa(q: str | None) -> str | None:
    """RF-07: o texto da pesquisa; vazio ou com mais de 60 caracteres dá 422 sem o repetir."""
    if q is None:
        return None
    texto = pesquisa.ler_q(q)
    if texto is None:
        raise repositorio.DadosInvalidos(pesquisa.MENSAGEM_INVALIDA)
    return texto


@app.get("/linhas")
def listar_linhas(q: str | None = None):
    """RF-01: lista as linhas da rede. RF-07: com `q`, só as que têm `q` no nome.

    A pesquisa não distingue maiúsculas nem acentos e procura parte do nome; % e _ contam como
    texto. Sem resultados dá uma lista vazia; `q` vazio ou com mais de 60 caracteres, 422.
    """
    return repositorio.obter_linhas(_ler_pesquisa(q))


@app.get("/paragens")
def listar_paragens_publicas(q: str | None = None):
    """RF-07: lista as paragens ativas da rede ({id, nome}, pelo ID), com a pesquisa `q`
    opcional, com as mesmas regras do GET /linhas. Consulta pública, sem conta (A-22).
    """
    return repositorio.obter_paragens_publicas(_ler_pesquisa(q))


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
    instante = perturbacoes.ler_instante(texto)
    if instante is None:
        raise HTTPException(
            status_code=422, detail="Data e hora inválidas: usar o formato AAAA-MM-DDTHH:MM"
        )
    return instante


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
    atraso, e as canceladas e as não servidas (servida: false) continuam na lista. Cada
    passagem traz a data_servico, a data com que se consulta a viagem no RF-06 (A-17).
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


_MENSAGEM_FILTRO = {
    "linha": "Linha inválida: usar o ID de uma linha (até 20 caracteres)",
    "paragem": "Paragem inválida: usar o ID de uma paragem (até 20 caracteres)",
}


def _ler_id_filtro(texto: str, nome: str) -> str:
    """ID de um filtro da query string; fora do formato dá 422 sem repetir o valor."""
    if not perturbacoes.id_valido(texto):
        raise HTTPException(status_code=422, detail=_MENSAGEM_FILTRO[nome])
    return texto


@app.get("/perturbacoes")
def consultar_perturbacoes(linha: str | None = None, paragem: str | None = None):
    """RF-12: perturbações ativas e planeadas, com filtros opcionais por linha e paragem.

    Consulta pública, sem conta (A-22). Ficam as não encerradas cujo fim efetivo ainda não
    passou, com a regra de vigência do RF-08 em hora de Lisboa: "ativa" se início <= agora,
    "planeada" se começa depois. Ordem: início e depois id. `linha` também devolve as
    perturbações das paragens e viagens da linha; `paragem` também as das linhas que a servem
    e das viagens que lá passam; as de âmbito periodo (rede inteira) entram sempre. Os dois
    filtros juntos têm de se cumprir ambos. Sem resultados dá uma lista vazia, e um ID de
    linha ou paragem inexistente também, mesmo com perturbações de âmbito periodo; ID fora do
    formato dá 422.
    """
    linha_id = None if linha is None else _ler_id_filtro(linha, "linha")
    paragem_id = None if paragem is None else _ler_id_filtro(paragem, "paragem")
    encontradas = repositorio.obter_perturbacoes_publicas(_agora(), linha_id, paragem_id)
    logger.info(
        "perturbações consultadas",
        extra={
            "dados": {
                "linha_id": linha_id,
                "paragem_id": paragem_id,
                "perturbacoes": len(encontradas),
            }
        },
    )
    return [perturbacoes.representacao_publica(p, estado) for p, estado in encontradas]


def _ler_id_perturbacao(texto: str) -> int:
    """ID de perturbação do caminho; o que não for um ID possível dá 404 sem o repetir."""
    if _FORMATO_ID_PERTURBACAO.fullmatch(texto) and int(texto) <= _MAX_ID_PERTURBACAO:
        return int(texto)
    raise repositorio.PerturbacaoNaoEncontrada


def _auditoria(utilizador: Utilizador, acao: str, perturbacao_id: int, **outros) -> None:
    """RNF-09: quem fez o quê; o correlation_id entra pelo formatador dos logs (RNF-12).

    Só o sub do Keycloak e IDs: nem o token, nem a descrição (texto livre do staff).
    """
    logger.info(
        f"perturbação {acao}",
        extra={
            "dados": {
                "sub": utilizador.sub,
                "acao": acao,
                "perturbacao_id": perturbacao_id,
                **outros,
            }
        },
    )


@app.post("/perturbacoes", status_code=201)
async def registar_perturbacao(pedido: Request, utilizador: Staff):
    """RF-10: o staff regista uma perturbação (tipo, âmbito, descrição, início e fim previsto).

    Só com o papel staff (RNF-09): sem token 401, sem o papel 403. Devolve 201 com a
    perturbação e o id. Dados inválidos dão 422: tipo ou âmbito fora dos valores permitidos,
    elemento do âmbito inexistente (exceto periodo), fim previsto que não é depois do início,
    atraso_minutos fora dos atrasos (ou em falta num atraso), paragens não servidas fora dos
    desvios ou fora do âmbito. Passa logo a contar nas consultas (RF-04, RF-05, RF-06, RF-08).
    """
    nova = perturbacoes.validar_registo(await perturbacoes.ler_corpo(pedido))
    perturbacao = await run_in_threadpool(repositorio.registar_perturbacao, nova)
    _auditoria(utilizador, "registada", perturbacao["id"])
    return perturbacoes.representacao(perturbacao)


@app.patch("/perturbacoes/{perturbacao_id}")
async def alterar_perturbacao(perturbacao_id: str, pedido: Request, utilizador: Staff):
    """RF-11: o staff altera os campos enviados de uma perturbação.

    Só com o papel staff (RNF-09). As regras do RF-10 aplicam-se à perturbação depois de
    alterada; null limpa um campo opcional (fim_previsto, atraso_minutos, elemento_id,
    paragens_nao_servidas). Inexistente dá 404; encerrada dá 409; dados inválidos 422.
    """
    numero = _ler_id_perturbacao(perturbacao_id)
    alteracoes = perturbacoes.validar_alteracao(await perturbacoes.ler_corpo(pedido))
    perturbacao = await run_in_threadpool(repositorio.alterar_perturbacao, numero, alteracoes)
    _auditoria(utilizador, "alterada", numero)
    return perturbacoes.representacao(perturbacao)


@app.post("/perturbacoes/{perturbacao_id}/encerrar")
async def encerrar_perturbacao(perturbacao_id: str, utilizador: Staff):
    """RF-11: o staff encerra uma perturbação, com a data e hora de agora.

    Só com o papel staff (RNF-09). Encerrar uma já encerrada não dá erro nem muda a data
    (idempotente, RNF-03). Inexistente dá 404. A perturbação nunca se apaga (A-15, RNF-13).
    """
    numero = _ler_id_perturbacao(perturbacao_id)
    perturbacao, mudou = await run_in_threadpool(repositorio.encerrar_perturbacao, numero)
    _auditoria(utilizador, "encerrada", numero, ja_estava_encerrada=not mudou)
    return perturbacoes.representacao(perturbacao)


# Escrita da rede pelo staff (RF-15, RF-16)


def _ler_id_paragem(texto: str) -> str:
    """ID de paragem do caminho; fora do formato dá 404 sem o repetir (como nas perturbações)."""
    if not rede.id_valido(texto):
        raise repositorio.RecursoNaoEncontrado(repositorio.PARAGEM_NAO_ENCONTRADA)
    return texto


def _auditoria_rede(utilizador: Utilizador, acao: str, mudou: bool = True, **ids) -> None:
    """RNF-09: quem mudou a rede; só o sub, a ação e IDs (nunca o token nem os nomes)."""
    logger.info(
        acao.replace("_", " "),
        extra={"dados": {"sub": utilizador.sub, "acao": acao, **ids, "sem_alteracao": not mudou}},
    )


@app.post("/paragens", status_code=201)
async def criar_paragem(pedido: Request, utilizador: Staff):
    """RF-15: o staff cria uma paragem com o ID e o nome dados.

    Só com o papel staff (RNF-09): sem token 401, sem o papel 403. Corpo {id, nome}, sem outros
    campos; o ID tem de 1 a 10 letras, algarismos, - ou _. Devolve 201 com a paragem, ativa.
    Formato inválido dá 422; um ID que já existe dá 409. Gera um RedeAlterada (paragem_criada).
    """
    nova = rede.validar_paragem_nova(await perturbacoes.ler_corpo(pedido))
    paragem = await run_in_threadpool(repositorio.criar_paragem, nova)
    _auditoria_rede(utilizador, "paragem_criada", paragem_id=paragem["id"])
    return rede.representacao_paragem(paragem)


@app.patch("/paragens/{paragem_id}")
async def alterar_paragem(paragem_id: str, pedido: Request, utilizador: Staff):
    """RF-15: o staff muda o nome de uma paragem (corpo {nome}).

    Só com o papel staff (RNF-09). Inexistente dá 404; formato inválido 422. O mesmo nome não
    muda nada nem gera evento; um nome novo gera um RedeAlterada (paragem_alterada). Também se
    muda o nome de uma paragem inativa, sem a reativar.
    """
    paragem_id = _ler_id_paragem(paragem_id)
    alteracoes = rede.validar_nome(await perturbacoes.ler_corpo(pedido))
    paragem, mudou = await run_in_threadpool(repositorio.alterar_paragem, paragem_id, alteracoes)
    _auditoria_rede(utilizador, "paragem_alterada", mudou, paragem_id=paragem_id)
    return rede.representacao_paragem(paragem)


@app.post("/paragens/{paragem_id}/desativar")
async def desativar_paragem(paragem_id: str, utilizador: Staff):
    """RF-15: o staff desativa uma paragem; nunca se apaga (A-15).

    Só com o papel staff (RNF-09). Inexistente dá 404. Uma paragem na sequência de uma linha
    ativa dá 409: desativar é tirá-la da rede de vez, e um fecho temporário regista-se como
    perturbação (pressuposto novo da #91). Desativar de novo não dá erro nem gera evento
    (idempotente, RNF-03). A paragem continua no GET /paragens/{id}, e as perturbações novas
    deixam de a poder referir.
    """
    paragem_id = _ler_id_paragem(paragem_id)
    paragem, mudou = await run_in_threadpool(repositorio.desativar_paragem, paragem_id)
    _auditoria_rede(utilizador, "paragem_desativada", mudou, paragem_id=paragem_id)
    return rede.representacao_paragem(paragem)


def _ler_id_linha(texto: str) -> str:
    """ID de linha do caminho; fora do formato dá 404 sem o repetir."""
    if not rede.id_valido(texto):
        raise repositorio.RecursoNaoEncontrado(repositorio.LINHA_NAO_ENCONTRADA)
    return texto


@app.post("/linhas", status_code=201)
async def criar_linha(pedido: Request, utilizador: Staff):
    """RF-16: o staff cria uma linha com o ID, o nome e a sequência das paragens.

    Só com o papel staff (RNF-09). Corpo {id, nome, paragens}: paragens é a lista ordenada dos
    IDs (a ordem é a posição), com pelo menos 2 paragens, sem repetições, todas existentes e
    ativas. Devolve 201 com a linha, ativa, e a sequência. Dados inválidos dão 422; um ID que
    já existe dá 409. Gera um RedeAlterada (linha_criada).
    """
    nova = rede.validar_linha_nova(await perturbacoes.ler_corpo(pedido))
    linha = await run_in_threadpool(repositorio.criar_linha, nova)
    _auditoria_rede(utilizador, "linha_criada", linha_id=linha["id"])
    return rede.representacao_linha(linha)


@app.patch("/linhas/{linha_id}")
async def alterar_linha(linha_id: str, pedido: Request, utilizador: Staff):
    """RF-16: o staff muda o nome de uma linha (corpo {nome}).

    Só com o papel staff (RNF-09). Inexistente dá 404; formato inválido 422. O mesmo nome não
    muda nada nem gera evento; um nome novo gera um RedeAlterada (linha_alterada). Também se
    muda o nome de uma linha inativa, sem a reativar.
    """
    linha_id = _ler_id_linha(linha_id)
    alteracoes = rede.validar_nome(await perturbacoes.ler_corpo(pedido))
    linha, mudou = await run_in_threadpool(repositorio.alterar_linha, linha_id, alteracoes)
    _auditoria_rede(utilizador, "linha_alterada", mudou, linha_id=linha_id)
    return rede.representacao_linha(linha)


@app.post("/linhas/{linha_id}/desativar")
async def desativar_linha(linha_id: str, utilizador: Staff):
    """RF-16: o staff desativa uma linha; nunca se apaga (A-15).

    Só com o papel staff (RNF-09). Inexistente dá 404. A linha e as suas viagens deixam de
    aparecer no horário, nas viagens, nas próximas passagens e nas linhas de uma paragem.
    Desativar de novo não dá erro nem gera evento (idempotente, RNF-03).
    """
    linha_id = _ler_id_linha(linha_id)
    linha, mudou = await run_in_threadpool(repositorio.desativar_linha, linha_id)
    _auditoria_rede(utilizador, "linha_desativada", mudou, linha_id=linha_id)
    return rede.representacao_linha(linha)


@app.put("/linhas/{linha_id}/paragens")
async def substituir_sequencia(linha_id: str, pedido: Request, utilizador: Staff):
    """RF-16: o staff substitui a sequência das paragens de uma linha, numa só transação.

    Só com o papel staff (RNF-09). Corpo {paragens}, com as regras da criação. Só numa linha
    sem viagens (ativas ou inativas): com viagens dá 409, porque as horas estão guardadas pela
    ordem das paragens, e um percurso novo é uma linha nova (pressuposto novo da #91). A mesma
    sequência não muda nada nem gera evento; uma nova gera um RedeAlterada
    (sequencia_alterada). Inexistente dá 404; dados inválidos 422.
    """
    linha_id = _ler_id_linha(linha_id)
    paragens = rede.validar_sequencia(await perturbacoes.ler_corpo(pedido))
    linha, mudou = await run_in_threadpool(repositorio.substituir_sequencia, linha_id, paragens)
    _auditoria_rede(utilizador, "sequencia_alterada", mudou, linha_id=linha_id)
    return rede.representacao_linha(linha)


# Escrita dos horários pelo staff (RF-17, RF-18)


def _auditoria_horario(utilizador: Utilizador, acao: str, mudou: bool = True, **ids) -> None:
    """RNF-09: quem mudou os horários; só o sub, a ação e IDs (nunca o token nem os nomes)."""
    logger.info(
        acao.replace("_", " "),
        extra={"dados": {"sub": utilizador.sub, "acao": acao, **ids, "sem_alteracao": not mudou}},
    )


def _ler_id_tipo_dia(texto: str) -> str:
    """ID de tipo de dia do caminho; fora do formato dá 404 sem o repetir."""
    if not rede.id_horario_valido(texto):
        raise repositorio.RecursoNaoEncontrado(repositorio.TIPO_DIA_NAO_ENCONTRADO)
    return texto


@app.post("/tipos-dia", status_code=201)
async def criar_tipo_dia(pedido: Request, utilizador: Staff):
    """RF-17: o staff cria um tipo de dia com o ID e o nome dados (A-07).

    Só com o papel staff (RNF-09). Corpo {id, nome}, sem outros campos; o ID tem de 1 a 20
    letras, algarismos, - ou _. Devolve 201 com o tipo de dia. Formato inválido dá 422; um ID que
    já existe dá 409. Gera um HorarioAlterado (tipo_dia_criado).
    """
    novo = rede.validar_tipo_dia_novo(await perturbacoes.ler_corpo(pedido))
    tipo = await run_in_threadpool(repositorio.criar_tipo_dia, novo)
    _auditoria_horario(utilizador, "tipo_dia_criado", tipo_dia_id=tipo["id"])
    return rede.representacao_tipo_dia(tipo)


@app.patch("/tipos-dia/{tipo_dia_id}")
async def alterar_tipo_dia(tipo_dia_id: str, pedido: Request, utilizador: Staff):
    """RF-17: o staff muda o nome de um tipo de dia (corpo {nome}).

    Só com o papel staff (RNF-09). Inexistente dá 404; formato inválido 422. O mesmo nome não
    muda nada nem gera evento; um nome novo gera um HorarioAlterado (tipo_dia_alterado).
    """
    tipo_dia_id = _ler_id_tipo_dia(tipo_dia_id)
    alteracoes = rede.validar_nome(await perturbacoes.ler_corpo(pedido))
    tipo, mudou = await run_in_threadpool(repositorio.alterar_tipo_dia, tipo_dia_id, alteracoes)
    _auditoria_horario(utilizador, "tipo_dia_alterado", mudou, tipo_dia_id=tipo_dia_id)
    return rede.representacao_tipo_dia(tipo)


@app.put("/calendario-excecoes/{data}")
async def definir_excecao(data: str, pedido: Request, utilizador: Staff):
    """RF-17: o staff cria ou substitui a exceção do calendário de uma data (A-07).

    Só com o papel staff (RNF-09). A data é AAAA-MM-DD; corpo {tipo_dia_id, descricao}. Nessa data
    passa a aplicar-se o tipo de dia dado, em vez do do dia da semana. Uma data inválida ou um
    tipo de dia que não existe dá 422. A mesma exceção não muda nada nem gera evento; uma nova ou
    diferente gera um HorarioAlterado (excecao_definida). Nada se apaga: corrige-se com outro PUT.
    """
    dia = rede.data_valida(data)
    if dia is None:
        raise repositorio.DadosInvalidos("data inválida: usar AAAA-MM-DD")
    nova = rede.validar_excecao(await perturbacoes.ler_corpo(pedido))
    excecao, mudou = await run_in_threadpool(repositorio.definir_excecao, dia, nova)
    _auditoria_horario(
        utilizador, "excecao_definida", mudou, tipo_dia_id=nova["tipo_dia_id"], data=data
    )
    return rede.representacao_excecao(dia, excecao)


def _ler_id_viagem(texto: str) -> str:
    """ID de viagem do caminho; fora do formato dá 404 sem o repetir."""
    if not rede.id_horario_valido(texto):
        raise repositorio.RecursoNaoEncontrado(repositorio.VIAGEM_NAO_ENCONTRADA)
    return texto


@app.post("/viagens", status_code=201)
async def criar_viagem(pedido: Request, utilizador: Staff):
    """RF-17: o staff cria uma viagem numa linha, com uma hora por paragem.

    Só com o papel staff (RNF-09). Corpo {id, linha_id, tipo_dia_id, horas}: as horas são
    "HH:MM" de 00:00 a 47:59 (24:30 é do dia de serviço anterior, A-17), uma por paragem da
    sequência da linha e sem diminuir. A linha ou o tipo de dia inexistentes, ou as horas
    inválidas ou em número diferente das paragens, dão 422; um ID que já existe, ou uma linha
    desativada, 409. Gera um HorarioAlterado (viagem_criada).
    """
    nova = rede.validar_viagem_nova(await perturbacoes.ler_corpo(pedido))
    viagem = await run_in_threadpool(repositorio.criar_viagem, nova)
    _auditoria_horario(
        utilizador, "viagem_criada", viagem_id=viagem["id"], linha_id=viagem["linha_id"]
    )
    return rede.representacao_viagem(viagem)


@app.patch("/viagens/{viagem_id}")
async def alterar_viagem(viagem_id: str, pedido: Request, utilizador: Staff):
    """RF-17: o staff muda o tipo de dia e/ou as horas de uma viagem (a linha não muda).

    Só com o papel staff (RNF-09). Corpo com pelo menos um de {tipo_dia_id, horas}; as horas
    substituem-se todas, com as regras da criação. Inexistente dá 404; dados inválidos 422; uma
    viagem desativada, ou horas novas numa linha desativada, 409. Sem diferenças não muda nada
    nem gera evento; com diferenças gera um HorarioAlterado (viagem_alterada).
    """
    viagem_id = _ler_id_viagem(viagem_id)
    alteracoes = rede.validar_viagem_alteracoes(await perturbacoes.ler_corpo(pedido))
    viagem, mudou = await run_in_threadpool(repositorio.alterar_viagem, viagem_id, alteracoes)
    _auditoria_horario(
        utilizador, "viagem_alterada", mudou, viagem_id=viagem_id, linha_id=viagem["linha_id"]
    )
    return rede.representacao_viagem(viagem)


@app.post("/viagens/{viagem_id}/desativar")
async def desativar_viagem(viagem_id: str, utilizador: Staff):
    """RF-17: o staff desativa uma viagem; nunca se apaga (A-15).

    Só com o papel staff (RNF-09). Inexistente dá 404. A viagem deixa de aparecer no horário, nas
    próximas passagens e no GET /viagens/{id}, mas fica na base (o ID está nas validações, na
    lotação e nas subscrições). Desativar de novo não dá erro nem gera evento (idempotente,
    RNF-03). Gera um HorarioAlterado (viagem_desativada).
    """
    viagem_id = _ler_id_viagem(viagem_id)
    viagem, mudou = await run_in_threadpool(repositorio.desativar_viagem, viagem_id)
    _auditoria_horario(
        utilizador, "viagem_desativada", mudou, viagem_id=viagem_id, linha_id=viagem["linha_id"]
    )
    return rede.representacao_viagem(viagem)


# Leituras do staff para a gestão da rede e dos horários (RF-15 a RF-17)


@app.get("/gestao/paragens")
async def gestao_paragens(utilizador: Staff):
    """RF-15: o staff lê todas as paragens, ativas e inativas, como {id, nome, ativa}.

    Só com o papel staff (RNF-09): sem token 401, sem o papel 403. Pelo ID.
    """
    return await run_in_threadpool(repositorio.listar_paragens_gestao)


_FORMATO_INTEIRO = re.compile(r"[1-9]\d{0,5}", re.ASCII)
HISTORICO_LIMITE_OMISSAO = 50
HISTORICO_LIMITE_MAXIMO = 100


def _ler_inteiro(texto: str | None, omissao: int, maximo: int, mensagem: str) -> int:
    """Inteiro positivo da query string até ao máximo; fora disso 422 sem repetir o valor."""
    if texto is None:
        return omissao
    if _FORMATO_INTEIRO.fullmatch(texto) and int(texto) <= maximo:
        return int(texto)
    raise repositorio.DadosInvalidos(mensagem)


@app.get("/gestao/perturbacoes/historico")
async def historico_perturbacoes(
    utilizador: Staff,
    linha_id: str | None = None,
    limite: str | None = None,
    pagina: str | None = None,
):
    """RF-14: o staff consulta as perturbações passadas, das mais recentes para as mais antigas.

    Só com o papel staff (RNF-09). Passadas = encerradas ou, sem encerramento, com o fim
    previsto já passado (o complemento do RF-12). Ordem: fim efetivo e depois ID, do mais
    recente. `linha_id` opcional, com a regra do filtro do RF-12 (a linha, as suas paragens e
    viagens e as de toda a rede); `limite` de 1 a 100 (50 por omissão) e `pagina` a partir de
    1; `tem_seguinte` diz se há mais. Valores fora do formato dão 422.
    """
    linha = None if linha_id is None else _ler_id_filtro(linha_id, "linha")
    maximo = _ler_inteiro(
        limite,
        HISTORICO_LIMITE_OMISSAO,
        HISTORICO_LIMITE_MAXIMO,
        f"limite inválido: usar um inteiro de 1 a {HISTORICO_LIMITE_MAXIMO}",
    )
    numero = _ler_inteiro(pagina, 1, 999999, "pagina inválida: usar um inteiro a partir de 1")
    lidas, tem_seguinte = await run_in_threadpool(
        repositorio.listar_historico_perturbacoes, _agora(), linha, maximo, numero
    )
    logger.info(
        "histórico de perturbações consultado",
        extra={"dados": {"sub": utilizador.sub, "linha_id": linha, "perturbacoes": len(lidas)}},
    )
    return {
        "itens": [perturbacoes.representacao_historico(p) for p in lidas],
        "pagina": numero,
        "limite": maximo,
        "tem_seguinte": tem_seguinte,
    }


@app.get("/gestao/tipos-dia")
async def gestao_tipos_dia(utilizador: Staff):
    """RF-17: o staff lê todos os tipos de dia e todas as exceções do calendário.

    Só com o papel staff (RNF-09). Devolve {tipos_dia: [{id, nome}], excecoes: [{data,
    tipo_dia_id, descricao}]}, os tipos pelo ID e as exceções pela data.
    """
    lidos = await run_in_threadpool(repositorio.listar_tipos_dia_gestao)
    return {
        "tipos_dia": [rede.representacao_tipo_dia(t) for t in lidos["tipos_dia"]],
        "excecoes": [rede.representacao_excecao(e["data"], e) for e in lidos["excecoes"]],
    }


@app.get("/gestao/viagens")
async def gestao_viagens(utilizador: Staff, linha_id: str | None = None):
    """RF-17, RF-40: o staff lê todas as viagens de uma linha (ativas e inativas, de todos os
    tipos de dia), com o tipo de dia, a capacidade e as horas HH:MM pela ordem das paragens.

    Só com o papel staff (RNF-09). `linha_id` é obrigatório (sem ele ou fora do formato, 422);
    uma linha inexistente dá 404. Pela partida e pelo ID.
    """
    if linha_id is None or not rede.id_valido(linha_id):
        raise repositorio.DadosInvalidos(
            "linha_id é obrigatório: de 1 a 10 letras, algarismos, - ou _"
        )
    viagens = await run_in_threadpool(repositorio.listar_viagens_gestao, linha_id)
    return [rede.representacao_viagem(v) for v in viagens]


@app.get("/viagens/{viagem_id}/ocupacao")
async def consultar_ocupacao(viagem_id: str, utilizador: Staff, data: str | None = None):
    """RF-42: o staff consulta a capacidade, a ocupação e os lugares disponíveis de uma viagem.

    Só com o papel staff (RNF-09). `data` é o dia de serviço AAAA-MM-DD (A-17); sem ela, o dia
    de hoje em Europe/Lisbon, como no RF-06. Devolve capacidade, ocupacao (validações aceites
    contadas, RF-41), disponivel (nunca negativo) e percentagem. Viagem inexistente, ou com o
    ID fora do formato, dá 404; data inválida 422. Uma viagem sem validações tem ocupação 0.
    """
    viagem_id = _ler_id_viagem(viagem_id)
    dia = _hoje() if data is None else _ler_data(data)
    ocupacao = await run_in_threadpool(repositorio.obter_ocupacao, viagem_id, dia)
    logger.info(
        "ocupação consultada", extra={"dados": {"sub": utilizador.sub, "viagem_id": viagem_id}}
    )
    return ocupacao


@app.get("/viagens/{viagem_id}/lotacao")
async def consultar_lotacao(viagem_id: str, data: str | None = None):
    """RF-43: o passageiro vê o nível de lotação estimado de uma viagem (baixa, media ou alta).

    Público, sem login. `data` é o dia de serviço AAAA-MM-DD (A-17); sem ela, o dia de hoje em
    Europe/Lisbon, como no RF-06. Usa a mesma leitura do RF-42 e devolve só o nível (A-35): nunca
    a ocupação, a capacidade nem a percentagem. Viagem inexistente, ou com o ID fora do formato,
    dá 404; data inválida 422; com a base em baixo 503.
    """
    viagem_id = _ler_id_viagem(viagem_id)
    dia = _hoje() if data is None else _ler_data(data)
    try:
        ocupacao = await run_in_threadpool(repositorio.obter_ocupacao, viagem_id, dia)
    except psycopg.Error as erro:
        logger.warning("lotação indisponível", extra={"dados": {"erro": type(erro).__name__}})
        raise HTTPException(status_code=503, detail="Lotação indisponível") from None
    nivel = lotacao.nivel_de_lotacao(ocupacao["ocupacao"], ocupacao["capacidade"])
    return {"viagem": viagem_id, "data": ocupacao["data"], "nivel": nivel}
