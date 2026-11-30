"""Outbox do Core no PostgreSQL, sem broker (RF-13, RNF-04).

A linha do outbox entra na mesma transação da perturbação (e sai com o rollback), o envelope
é igual em memória e na base, e o relay reserva as linhas com FOR UPDATE SKIP LOCKED: o que
uma instância tem reservado, a outra não vê. A publicação no RabbitMQ real está em
test_integracao_rabbitmq.py.
"""

import threading
from datetime import UTC, datetime

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.rows import dict_row

from app import dados, eventos, repositorio
from app.main import app
from app.observabilidade import CABECALHO
from app.relay import OutboxPostgres, publicar_lote

cliente = TestClient(app)

# Tempo máximo de cada espera nos testes de concorrência: passado este tempo o teste falha
LIMITE_S = 15


def _nova(**campos):
    return {
        "tipo": "atraso",
        "ambito": "linha",
        "elemento_id": "L1",
        "descricao": "Atraso de teste do outbox",
        "inicio": datetime(2026, 12, 2, 8, 0, tzinfo=UTC),
        "fim_previsto": None,
        "atraso_min": 10,
        "paragens_nao_servidas": [],
        **campos,
    }


def _outbox(base):
    with psycopg.connect(base.url, row_factory=dict_row) as ligacao:
        return ligacao.execute(
            "SELECT evento_id, tipo, conteudo, publicado_em FROM outbox"
            " ORDER BY criado_em, evento_id"
        ).fetchall()


def _acoes(base):
    return [linha["conteudo"]["dados"]["acao"] for linha in _outbox(base)]


def _contagens(base):
    return (
        base.valor("SELECT count(*) FROM perturbacoes"),
        base.valor("SELECT count(*) FROM outbox"),
    )


def test_rf13_cada_escrita_deixa_uma_linha_no_outbox(base):
    perturbacao = repositorio.registar_perturbacao(_nova())
    repositorio.alterar_perturbacao(perturbacao["id"], {"descricao": "Outra descrição"})
    encerrada, _ = repositorio.encerrar_perturbacao(perturbacao["id"])
    _, mudou = repositorio.encerrar_perturbacao(perturbacao["id"])  # idempotente
    assert mudou is False
    linhas = _outbox(base)
    assert _acoes(base) == ["registada", "alterada", "encerrada"]
    for linha in linhas:
        assert str(linha["evento_id"]) == linha["conteudo"]["id_evento"]
        assert linha["tipo"] == "PerturbacaoAlterada"
        assert linha["publicado_em"] is None
        assert linha["conteudo"]["dados"]["perturbacao_id"] == perturbacao["id"]
    assert linhas[1]["conteudo"]["dados"]["descricao"] == "Outra descrição"
    assert linhas[2]["conteudo"]["dados"]["encerrada_em"] == eventos.instante_utc(
        encerrada["encerrada_em"]
    )
    assert linhas[2]["conteudo"]["ocorrido_em"] == eventos.instante_utc(encerrada["alterada_em"])


def test_rf13_envelope_igual_em_memoria_e_na_base(base, dois_modos):
    nova = _nova(tipo="desvio", atraso_min=None, paragens_nao_servidas=["P03", "P02"])
    dois_modos(repositorio.registar_perturbacao, nova)
    [na_memoria] = [linha["conteudo"] for linha in dados.OUTBOX]
    [na_base] = [linha["conteudo"] for linha in _outbox(base)]
    # Só mudam os valores gerados em cada escrita
    for evento in (na_memoria, na_base):
        for campo in ("id_evento", "ocorrido_em", "correlation_id"):
            del evento[campo]
    assert na_base == na_memoria
    assert na_base["dados"]["paragens_nao_servidas"] == ["P02", "P03"]


def test_rf13_correlation_id_do_pedido_fica_na_linha_do_outbox(base, staff):
    corpo = {
        "tipo": "cancelamento",
        "ambito": "viagem",
        "elemento_id": "L1-U-0700",
        "descricao": "Cancelada pela API",
        "inicio": "2026-12-02T06:00",
    }
    resposta = cliente.post(
        "/perturbacoes", json=corpo, headers={**staff, CABECALHO: "pedido-outbox-1"}
    )
    assert resposta.status_code == 201, resposta.text
    [linha] = _outbox(base)
    assert linha["conteudo"]["correlation_id"] == "pedido-outbox-1"


# ---- Atomicidade: o evento e a perturbação ficam ou saem juntos ----


@pytest.fixture
def falha_depois_do_outbox(monkeypatch):
    """O INSERT no outbox corre e a transação falha logo a seguir, antes do commit."""
    original = repositorio._depois_de_escrever

    def escrever_e_falhar(ligacao, acao, perturbacao):
        original(ligacao, acao, perturbacao)
        assert ligacao.execute("SELECT count(*) FROM outbox").fetchone()["count"] >= 1
        raise RuntimeError("falha simulada depois do outbox")

    monkeypatch.setattr(repositorio, "_depois_de_escrever", escrever_e_falhar)


def test_rf13_rollback_do_registar_tira_a_linha_do_outbox(base, falha_depois_do_outbox):
    antes = _contagens(base)
    with pytest.raises(RuntimeError):
        repositorio.registar_perturbacao(_nova())
    assert _contagens(base) == antes == (5, 0)


def test_rf13_rollback_do_alterar_e_do_encerrar_tira_a_linha_do_outbox(
    base, falha_depois_do_outbox
):
    with pytest.raises(RuntimeError):
        repositorio.alterar_perturbacao(1, {"descricao": "Não fica"})
    with pytest.raises(RuntimeError):
        repositorio.encerrar_perturbacao(1)
    assert _outbox(base) == []
    assert base.valor("SELECT encerrada_em FROM perturbacoes WHERE id = 1") is None


def test_rf13_escrita_invalida_nao_deixa_linha_no_outbox(base):
    with pytest.raises(repositorio.DadosInvalidos):
        repositorio.registar_perturbacao(_nova(elemento_id="L9"))
    assert _outbox(base) == []


# ---- Relay contra a base: marca só o que foi confirmado, e SKIP LOCKED ----


class PublicadorRegisto:
    """Publicador sem broker: guarda os IDs; `falhar_em` dá erro nessa publicação."""

    def __init__(self, falhar_em=None):
        self.publicadas = []
        self.falhar_em = falhar_em

    def publicar(self, linha):
        if len(self.publicadas) == self.falhar_em:
            raise ConnectionError("broker em baixo")
        self.publicadas.append(str(linha["evento_id"]))


def _registar_varias(quantas):
    for numero in range(quantas):
        repositorio.registar_perturbacao(_nova(descricao=f"Perturbação {numero}"))


def test_rf13_relay_marca_na_base_por_ordem_e_so_as_confirmadas(base):
    _registar_varias(3)
    publicador = PublicadorRegisto(falhar_em=2)
    with pytest.raises(ConnectionError):
        publicar_lote(OutboxPostgres(base.url), publicador)
    linhas = _outbox(base)
    assert publicador.publicadas == [str(linha["evento_id"]) for linha in linhas[:2]]
    assert [linha["publicado_em"] is not None for linha in linhas] == [True, True, False]
    # A seguinte só leva a que falta
    publicador = PublicadorRegisto()
    assert publicar_lote(OutboxPostgres(base.url), publicador) == 1
    assert publicador.publicadas == [str(linhas[2]["evento_id"])]
    assert all(linha["publicado_em"] is not None for linha in _outbox(base))


def test_rf13_relay_com_skip_locked_nao_ve_as_linhas_reservadas_por_outro(base):
    _registar_varias(4)
    outbox = OutboxPostgres(base.url)
    reservou = threading.Event()
    libertar = threading.Event()
    primeira = {}

    def primeira_instancia():
        with outbox.reservar(2) as lote:
            primeira["ids"] = [str(linha["evento_id"]) for linha in lote.linhas]
            reservou.set()
            libertar.wait(LIMITE_S)

    fio = threading.Thread(target=primeira_instancia)
    fio.start()
    try:
        assert reservou.wait(LIMITE_S)
        publicador = PublicadorRegisto()
        assert publicar_lote(outbox, publicador) == 2
    finally:
        libertar.set()
        fio.join(LIMITE_S)
    assert not fio.is_alive()
    assert set(publicador.publicadas).isdisjoint(primeira["ids"])
    todas = {str(linha["evento_id"]) for linha in _outbox(base)}
    assert set(publicador.publicadas) | set(primeira["ids"]) == todas
