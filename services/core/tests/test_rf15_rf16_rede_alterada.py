"""RF-15, RF-16: o evento RedeAlterada e o ponto único que o escreve no outbox.

Aqui só o construtor do evento e o _depois_de_alterar_rede. Que cada escrita da rede deixa
exatamente um evento está nos testes de cada escrita (test_rf15_paragens.py e
test_rf16_linhas.py) e na integração (tests/integracao/test_integracao_rf15_rf16.py).
"""

import re
import uuid
from datetime import UTC, datetime

import pytest

from app import dados, eventos, repositorio

INSTANTE = datetime(2026, 12, 3, 9, 30, tzinfo=UTC)
_FORMATO_Z = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z")


def test_rf15_rf16_routing_keys_do_core():
    """O relay (cópia partilhada) publica com eventos.ROUTING_KEYS: os valores do Core."""
    assert eventos.ROUTING_KEYS == {
        "PerturbacaoAlterada": "core.perturbacao.alterada",
        "RedeAlterada": "core.rede.alterada",
        "HorarioAlterado": "core.horario.alterado",
    }


def test_rf15_evento_de_paragem_segue_a_convencao():
    evento = eventos.rede_alterada("paragem_criada", INSTANTE, paragem_id="P10", campos=["nome"])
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
    assert evento["tipo"] == "RedeAlterada"
    assert evento["versao"] == 1
    assert evento["origem"] == "core"
    assert evento["ocorrido_em"] == "2026-12-03T09:30:00Z"
    assert evento["dados"] == {
        "acao": "paragem_criada",
        "paragem_id": "P10",
        "linha_id": None,
        "campos": ["nome"],
    }


def test_rf16_evento_de_linha_leva_a_linha_e_os_campos_ordenados():
    evento = eventos.rede_alterada(
        "linha_criada", INSTANTE, linha_id="L9", campos=("paragens", "nome")
    )
    assert evento["dados"] == {
        "acao": "linha_criada",
        "paragem_id": None,
        "linha_id": "L9",
        "campos": ["nome", "paragens"],
    }


@pytest.mark.parametrize("acao", eventos.ACOES_PARAGEM)
def test_rf15_acoes_de_paragem_so_com_a_paragem(acao):
    assert eventos.rede_alterada(acao, INSTANTE, paragem_id="P01")["dados"]["acao"] == acao
    with pytest.raises(ValueError):
        eventos.rede_alterada(acao, INSTANTE, linha_id="L1")
    with pytest.raises(ValueError):
        eventos.rede_alterada(acao, INSTANTE, paragem_id="P01", linha_id="L1")


@pytest.mark.parametrize("acao", eventos.ACOES_LINHA)
def test_rf16_acoes_de_linha_so_com_a_linha(acao):
    assert eventos.rede_alterada(acao, INSTANTE, linha_id="L1")["dados"]["acao"] == acao
    with pytest.raises(ValueError):
        eventos.rede_alterada(acao, INSTANTE, paragem_id="P01")
    with pytest.raises(ValueError):
        eventos.rede_alterada(acao, INSTANTE)


def test_rf15_rf16_acao_desconhecida_e_recusada():
    with pytest.raises(ValueError):
        eventos.rede_alterada("paragem_apagada", INSTANTE, paragem_id="P01")


def test_rf15_rf16_ponto_unico_escreve_uma_linha_no_outbox_em_memoria():
    repositorio._depois_de_alterar_rede(None, "linha_desativada", linha_id="L2", campos=["ativa"])
    [linha] = dados.OUTBOX
    assert linha["tipo"] == "RedeAlterada"
    assert linha["publicado_em"] is None
    assert linha["evento_id"] == linha["conteudo"]["id_evento"]
    assert _FORMATO_Z.fullmatch(linha["conteudo"]["ocorrido_em"])
    assert linha["conteudo"]["dados"] == {
        "acao": "linha_desativada",
        "paragem_id": None,
        "linha_id": "L2",
        "campos": ["ativa"],
    }


def test_rf15_rf16_ponto_unico_na_base_escreve_na_ligacao_da_transacao():
    class Ligacao:
        def __init__(self):
            self.consultas = []

        def execute(self, sql, parametros):
            self.consultas.append((sql, parametros))

    ligacao = Ligacao()
    repositorio._depois_de_alterar_rede(
        ligacao, "paragem_alterada", paragem_id="P02", campos=["nome"]
    )
    [(sql, (evento_id, tipo, conteudo))] = ligacao.consultas
    assert sql.startswith("INSERT INTO outbox ")
    assert tipo == "RedeAlterada"
    assert conteudo.obj["id_evento"] == evento_id
    assert conteudo.obj["dados"]["paragem_id"] == "P02"
    assert dados.OUTBOX == []
