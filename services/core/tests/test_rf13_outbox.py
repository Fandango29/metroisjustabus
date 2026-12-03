"""RF-13: cada escrita de uma perturbação deixa o evento PerturbacaoAlterada no outbox.

Em memória (sem DATABASE_URL) e com a ligação falsa de test_rf10_rf11_repositorio.py para o
ramo PostgreSQL. A transação real (commit e rollback numa base) está nos testes de
integração (tests/integracao/test_integracao_outbox.py).
"""

import re
import uuid
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from app import dados, eventos, repositorio
from app.main import app
from app.observabilidade import CABECALHO
from tests.test_rf10_rf11_repositorio import _LINHA_BD, _BaseFalsa

cliente = TestClient(app)

INICIO = datetime(2026, 12, 2, 8, 0, tzinfo=UTC)
_FORMATO_Z = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z")


@pytest.fixture(autouse=True)
def sem_perturbacoes(monkeypatch):
    monkeypatch.setattr(dados, "PERTURBACOES", [])


def _nova(**campos):
    return {
        "tipo": "atraso",
        "ambito": "linha",
        "elemento_id": "L1",
        "descricao": "Atraso de teste",
        "inicio": INICIO,
        "fim_previsto": None,
        "atraso_min": 10,
        "paragens_nao_servidas": [],
        **campos,
    }


def _acoes():
    return [linha["conteudo"]["dados"]["acao"] for linha in dados.OUTBOX]


def test_rf13_registar_escreve_uma_linha_no_outbox():
    perturbacao = repositorio.registar_perturbacao(_nova())
    [linha] = dados.OUTBOX
    assert linha["tipo"] == "PerturbacaoAlterada"
    assert linha["publicado_em"] is None
    assert linha["evento_id"] == linha["conteudo"]["id_evento"]
    assert linha["conteudo"]["dados"]["perturbacao_id"] == perturbacao["id"]
    assert _acoes() == ["registada"]


def test_rf13_alterar_escreve_uma_linha_no_outbox():
    perturbacao = repositorio.registar_perturbacao(_nova())
    repositorio.alterar_perturbacao(perturbacao["id"], {"descricao": "Nova descrição"})
    assert _acoes() == ["registada", "alterada"]
    assert dados.OUTBOX[1]["conteudo"]["dados"]["descricao"] == "Nova descrição"


def test_rf13_encerrar_escreve_uma_linha_no_outbox():
    perturbacao = repositorio.registar_perturbacao(_nova())
    repositorio.encerrar_perturbacao(perturbacao["id"])
    assert _acoes() == ["registada", "encerrada"]
    assert dados.OUTBOX[1]["conteudo"]["dados"]["encerrada_em"] is not None


def test_rf13_encerrar_idempotente_nao_escreve():
    perturbacao = repositorio.registar_perturbacao(_nova())
    repositorio.encerrar_perturbacao(perturbacao["id"])
    _, mudou = repositorio.encerrar_perturbacao(perturbacao["id"])
    assert mudou is False
    assert _acoes() == ["registada", "encerrada"]


def test_rf13_escrita_invalida_nao_escreve():
    with pytest.raises(repositorio.DadosInvalidos):
        repositorio.registar_perturbacao(_nova(elemento_id="NAO-EXISTE"))
    perturbacao = repositorio.registar_perturbacao(_nova())
    repositorio.encerrar_perturbacao(perturbacao["id"])
    with pytest.raises(repositorio.PerturbacaoEncerrada):
        repositorio.alterar_perturbacao(perturbacao["id"], {"descricao": "Outra"})
    assert _acoes() == ["registada", "encerrada"]


def test_rf13_falha_no_outbox_nao_guarda_a_perturbacao(monkeypatch):
    def falhar(_acao, _perturbacao):
        raise RuntimeError("outbox indisponível")

    monkeypatch.setattr(eventos, "perturbacao_alterada", falhar)
    with pytest.raises(RuntimeError):
        repositorio.registar_perturbacao(_nova())
    assert dados.PERTURBACOES == []
    assert dados.OUTBOX == []


def test_rf13_envelope_segue_a_convencao():
    repositorio.registar_perturbacao(
        _nova(tipo="desvio", atraso_min=None, paragens_nao_servidas=["P03", "P02"])
    )
    evento = dados.OUTBOX[0]["conteudo"]
    assert set(evento) == {
        "id_evento",
        "tipo",
        "versao",
        "ocorrido_em",
        "origem",
        "correlation_id",
        "dados",
    }
    assert uuid.UUID(evento["id_evento"]).version == 4
    assert evento["tipo"] == "PerturbacaoAlterada"
    assert evento["versao"] == 1
    assert evento["origem"] == "core"
    assert _FORMATO_Z.fullmatch(evento["ocorrido_em"])
    assert evento["dados"] == {
        "perturbacao_id": 1,
        "acao": "registada",
        "tipo": "desvio",
        "ambito": "linha",
        "elemento_id": "L1",
        "descricao": "Atraso de teste",
        "inicio": "2026-12-02T08:00:00Z",
        "fim_previsto": None,
        "encerrada_em": None,
        "atraso_minutos": None,
        "paragens_nao_servidas": ["P02", "P03"],
    }


def test_rf13_ids_dos_eventos_sao_unicos():
    perturbacao = repositorio.registar_perturbacao(_nova())
    for numero in range(5):
        repositorio.alterar_perturbacao(perturbacao["id"], {"descricao": f"Versão {numero}"})
    ids = [linha["evento_id"] for linha in dados.OUTBOX]
    assert len(set(ids)) == len(ids) == 6


def test_rf13_ocorrido_em_e_o_instante_da_escrita_em_utc():
    perturbacao = repositorio.registar_perturbacao(_nova())
    evento = dados.OUTBOX[0]["conteudo"]
    assert evento["ocorrido_em"] == eventos.instante_utc(perturbacao["alterada_em"])


def test_rf13_routing_key_do_perturbacao_alterada():
    """O relay (cópia partilhada) publica com eventos.ROUTING_KEYS: este é o valor do Core.

    A lista completa das routing keys do Core está em test_rf15_rf16_rede_alterada.py.
    """
    assert eventos.ROUTING_KEYS["PerturbacaoAlterada"] == "core.perturbacao.alterada"
    # O primeiro tipo é o que o test_relay.py (cópia partilhada) usa
    assert next(iter(eventos.ROUTING_KEYS)) == "PerturbacaoAlterada"


def test_rf13_acao_desconhecida_e_recusada():
    with pytest.raises(ValueError):
        eventos.perturbacao_alterada("apagada", {})


def test_rf13_sem_pedido_o_evento_leva_um_correlation_id_novo():
    repositorio.registar_perturbacao(_nova())
    repositorio.registar_perturbacao(_nova())
    ids = [linha["conteudo"]["correlation_id"] for linha in dados.OUTBOX]
    assert all(uuid.UUID(valor) for valor in ids)
    assert ids[0] != ids[1]


def test_rf13_correlation_id_do_pedido_passa_para_o_evento(staff):
    corpo = {
        "tipo": "atraso",
        "ambito": "linha",
        "elemento_id": "L1",
        "descricao": "Atraso pedido pela API",
        "inicio": "2026-12-02T08:00",
        "atraso_minutos": 5,
    }
    resposta = cliente.post(
        "/perturbacoes", json=corpo, headers={**staff, CABECALHO: "pedido-rf13-123"}
    )
    assert resposta.status_code == 201, resposta.text
    resposta = cliente.post(
        f"/perturbacoes/{resposta.json()['id']}/encerrar",
        headers={**staff, CABECALHO: "pedido-rf13-456"},
    )
    assert resposta.status_code == 200, resposta.text
    assert [linha["conteudo"]["correlation_id"] for linha in dados.OUTBOX] == [
        "pedido-rf13-123",
        "pedido-rf13-456",
    ]


# Ramo PostgreSQL com a ligação falsa: o INSERT no outbox corre dentro da transação


def test_rf13_na_base_o_outbox_e_escrito_na_transacao_da_perturbacao(monkeypatch):
    bd = _BaseFalsa({"FROM linhas": [{"existe": 1}], "INSERT INTO perturbacoes": [_LINHA_BD]})
    monkeypatch.setattr(repositorio, "_url_base_dados", lambda: "postgresql://falso")
    monkeypatch.setattr(repositorio.psycopg, "connect", lambda url, **_: bd)
    repositorio.registar_perturbacao(_nova())
    assert bd.eventos == ["BEGIN", "SELECT", "INSERT", "INSERT", "COMMIT"]
    sql, (evento_id, tipo, conteudo) = bd.consultas[-1]
    assert sql.startswith("INSERT INTO outbox ")
    assert sql.count("%s") == 3
    assert tipo == "PerturbacaoAlterada"
    assert conteudo.obj["id_evento"] == evento_id
    assert conteudo.obj["dados"]["perturbacao_id"] == 42
    assert dados.OUTBOX == []


def test_rf13_na_base_um_erro_depois_do_outbox_faz_rollback(monkeypatch):
    bd = _BaseFalsa({"FROM linhas": [{"existe": 1}], "INSERT INTO perturbacoes": [_LINHA_BD]})
    monkeypatch.setattr(repositorio, "_url_base_dados", lambda: "postgresql://falso")
    monkeypatch.setattr(repositorio.psycopg, "connect", lambda url, **_: bd)
    original = repositorio._depois_de_escrever

    def escrever_e_falhar(ligacao, acao, perturbacao):
        original(ligacao, acao, perturbacao)
        raise RuntimeError("falha antes do commit")

    monkeypatch.setattr(repositorio, "_depois_de_escrever", escrever_e_falhar)
    with pytest.raises(RuntimeError):
        repositorio.registar_perturbacao(_nova())
    assert bd.eventos[-2:] == ["INSERT", "ROLLBACK"]
