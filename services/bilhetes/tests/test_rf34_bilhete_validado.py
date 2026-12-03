"""RF-34, RNF-04: cada validação aceite nova deixa o evento BilheteValidado no outbox (#86).

Em memória, com o outbox em dados.OUTBOX. A transação real está em
tests/integracao/test_integracao_rf30_validacao.py.
"""

import json
import re
import uuid
from datetime import UTC, date, datetime, timedelta

import pytest

from app import dados, eventos, repositorio
from app.observabilidade import CABECALHO
from tests.apoio_validacao import comprar, corpo, pedido_lido, validar
from tests.conftest import SUB_PASSAGEIRO, SUB_VALIDADOR

_FORMATO_Z = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z")
DADOS_DO_EVENTO = {
    "validacao_id",
    "tipo_bilhete_id",
    "linha_id",
    "viagem_id",
    "data_servico",
    "paragem_id",
    "validado_em",
}


@pytest.fixture(autouse=True)
def sem_base_de_dados(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)


def _validados():
    return [linha for linha in dados.OUTBOX if linha["tipo"] == "BilheteValidado"]


def test_rf34_routing_key_bilhetes_bilhete_validado():
    assert eventos.ROUTING_KEYS["BilheteValidado"] == "bilhetes.bilhete.validado"


def test_rf34_aceite_nova_escreve_exatamente_um_bilhete_validado(validador, relogio):
    bilhete = comprar("DEZ_VIAGENS")
    instante = relogio.agora + timedelta(minutes=7)
    relogio.agora = instante
    resposta = validar(validador, corpo(bilhete["codigo"], instante))
    assert resposta.status_code == 201
    [linha] = _validados()
    evento = linha["conteudo"]
    assert linha["evento_id"] == evento["id_evento"]
    assert linha["publicado_em"] is None
    assert uuid.UUID(evento["id_evento"]).version == 4
    assert evento["tipo"] == "BilheteValidado"
    assert (evento["versao"], evento["origem"]) == (1, "bilhetes")
    assert evento["ocorrido_em"] == "2026-12-01T09:07:00Z"
    assert set(evento["dados"]) == DADOS_DO_EVENTO
    assert evento["dados"] == {
        "validacao_id": resposta.json()["validacao_id"],
        "tipo_bilhete_id": "DEZ_VIAGENS",
        "linha_id": "L1",
        "viagem_id": "L1-U-0700",
        "data_servico": "2026-12-01",
        "paragem_id": "P01",
        "validado_em": "2026-12-01T09:07:00Z",
    }
    assert _FORMATO_Z.fullmatch(evento["dados"]["validado_em"])


def test_rnf11_evento_sem_codigo_sub_validador_nem_bilhete_id(validador, relogio):
    bilhete = comprar("SIMPLES")
    chave = "chave-da-validacao-x"
    validar(validador, corpo(bilhete["codigo"], relogio.agora), chave=chave)
    [linha] = _validados()
    texto = json.dumps(linha["conteudo"], ensure_ascii=False)
    for proibido in (
        bilhete["codigo"],
        chave,
        SUB_PASSAGEIRO,
        SUB_VALIDADOR,
        '"bilhete_id"',
        "codigo",
        "passageiro",
        "validador_id",
        "chave",
    ):
        assert proibido not in texto


def test_rf34_correlation_id_do_pedido_passa_para_o_evento(validador, relogio):
    bilhete = comprar("SIMPLES")
    cabecalhos = {**validador, CABECALHO: "validacao-rf34"}
    assert validar(cabecalhos, corpo(bilhete["codigo"], relogio.agora)).status_code == 201
    assert _validados()[0]["conteudo"]["correlation_id"] == "validacao-rf34"


def test_rf34_sem_evento_na_repeticao_revalidacao_e_recusadas(validador, relogio):
    bilhete = comprar("SIMPLES")
    pedido = corpo(bilhete["codigo"], relogio.agora)
    assert validar(validador, pedido).status_code == 201
    assert validar(validador, pedido).status_code == 200  # repetição (RF-33)
    assert validar(validador, pedido, chave="k2").json()["revalidacao"] is True  # A-03
    esgotado = corpo(bilhete["codigo"], relogio.agora, viagem_id="V2")
    assert validar(validador, esgotado, chave="k3").json()["motivo"] == "esgotado"
    assert validar(validador, corpo("nao-existe", relogio.agora), chave="k4").status_code == 200
    assert len(_validados()) == 1


def test_rf34_falha_ao_escrever_o_evento_nao_deixa_validacao(relogio, monkeypatch):
    def falhar(_validacao):
        raise RuntimeError("outbox indisponível")

    bilhete = comprar("SIMPLES")
    monkeypatch.setattr(eventos, "bilhete_validado", falhar)
    pedido = pedido_lido(bilhete["codigo"], relogio.agora)
    with pytest.raises(RuntimeError):
        repositorio.validar_bilhete(SUB_VALIDADOR, "k", pedido)
    assert dados.VALIDACOES == []
    assert dados.BILHETES[0]["viagens_restantes"] == 1
    assert _validados() == []


class _LigacaoFalsa:
    def __init__(self):
        self.comandos = []

    def execute(self, sql, parametros):
        self.comandos.append((sql, parametros))


def test_rf34_na_base_o_evento_vai_para_a_tabela_outbox():
    ligacao = _LigacaoFalsa()
    validacao = {
        "id": uuid.UUID("8d3c2b1a-0000-4000-8000-000000000001"),
        "bilhete_id": 7,
        "tipo_bilhete_id": "SIMPLES",
        "validador_id": "nunca-no-evento",
        "chave_idempotencia": "nunca-no-evento",
        "linha_id": "L1",
        "viagem_id": "L1-U-0700",
        "data_servico": date(2026, 12, 1),
        "paragem_id": "P01",
        "validado_em": datetime(2026, 12, 1, 9, 5, tzinfo=UTC),
        "consumiu_viagem": True,
    }
    repositorio._depois_de_validar(ligacao, validacao)
    [(sql, (evento_id, tipo, conteudo))] = ligacao.comandos
    assert sql == "INSERT INTO outbox (evento_id, tipo, conteudo) VALUES (%s, %s, %s)"
    assert tipo == "BilheteValidado"
    assert conteudo.obj["id_evento"] == evento_id
    assert conteudo.obj["dados"]["validacao_id"] == "8d3c2b1a-0000-4000-8000-000000000001"
    assert "nunca-no-evento" not in json.dumps(conteudo.obj)
    assert "bilhete_id" not in conteudo.obj["dados"]
    assert dados.OUTBOX == []
