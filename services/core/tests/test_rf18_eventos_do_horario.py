"""RF-18: cada escrita da rede e dos horários pelo staff gera exatamente um evento (RedeAlterada
ou HorarioAlterado), no mesmo instante da escrita, e as repetições não geram nenhum (RNF-03).
"""

import pytest
from fastapi.testclient import TestClient

from app import dados
from app.main import app

cliente = TestClient(app)

# (método, caminho, corpo, tipo do evento, ação); cada escrita corre depois das anteriores
ESCRITAS = [
    ("POST", "/paragens", {"id": "P10", "nome": "Mercado"}, "RedeAlterada", "paragem_criada"),
    ("PATCH", "/paragens/P10", {"nome": "Mercado novo"}, "RedeAlterada", "paragem_alterada"),
    (
        "POST",
        "/linhas",
        {"id": "L9", "nome": "Circular", "paragens": ["P01", "P10"]},
        "RedeAlterada",
        "linha_criada",
    ),
    ("PATCH", "/linhas/L9", {"nome": "Circular nova"}, "RedeAlterada", "linha_alterada"),
    (
        "PUT",
        "/linhas/L9/paragens",
        {"paragens": ["P10", "P01"]},
        "RedeAlterada",
        "sequencia_alterada",
    ),
    ("POST", "/tipos-dia", {"id": "verao", "nome": "Verão"}, "HorarioAlterado", "tipo_dia_criado"),
    ("PATCH", "/tipos-dia/verao", {"nome": "Verão novo"}, "HorarioAlterado", "tipo_dia_alterado"),
    (
        "PUT",
        "/calendario-excecoes/2099-07-15",
        {"tipo_dia_id": "verao", "descricao": "Festa"},
        "HorarioAlterado",
        "excecao_definida",
    ),
    (
        "POST",
        "/viagens",
        {"id": "V9", "linha_id": "L9", "tipo_dia_id": "verao", "horas": ["08:00", "08:10"]},
        "HorarioAlterado",
        "viagem_criada",
    ),
    ("PATCH", "/viagens/V9", {"horas": ["09:00", "09:10"]}, "HorarioAlterado", "viagem_alterada"),
    ("POST", "/viagens/V9/desativar", None, "HorarioAlterado", "viagem_desativada"),
    ("POST", "/linhas/L9/desativar", None, "RedeAlterada", "linha_desativada"),
    ("POST", "/paragens/P10/desativar", None, "RedeAlterada", "paragem_desativada"),
]


def _escrever(staff, metodo, caminho, corpo):
    return cliente.request(metodo, caminho, json=corpo, headers=staff)


def test_rf18_cada_escrita_gera_exatamente_um_evento_do_tipo_certo(staff):
    for metodo, caminho, corpo, tipo, acao in ESCRITAS:
        antes = len(dados.OUTBOX)
        resposta = _escrever(staff, metodo, caminho, corpo)
        assert resposta.status_code in (200, 201), (caminho, resposta.text)
        novos = dados.OUTBOX[antes:]
        assert len(novos) == 1, caminho
        assert novos[0]["tipo"] == tipo
        assert novos[0]["conteudo"]["dados"]["acao"] == acao


def test_rf18_repetir_a_escrita_logo_a_seguir_nao_gera_evento(staff):
    for metodo, caminho, corpo, *_ in ESCRITAS:
        assert _escrever(staff, metodo, caminho, corpo).status_code in (200, 201)
        antes = len(dados.OUTBOX)
        repetida = _escrever(staff, metodo, caminho, corpo)
        # As criações repetidas dão 409; as outras são idempotentes e dão 200 (RNF-03)
        assert repetida.status_code in (200, 409), (caminho, repetida.text)
        assert len(dados.OUTBOX) == antes, caminho


@pytest.mark.parametrize(
    "metodo, caminho, corpo",
    [
        ("POST", "/paragens", {"id": "P01", "nome": "Repetida"}),
        ("POST", "/linhas", {"id": "L1", "nome": "x", "paragens": ["P01", "P02"]}),
        ("POST", "/tipos-dia", {"id": "util", "nome": "Repetido"}),
        ("POST", "/viagens", {"id": "L1-U-0700", "linha_id": "L1", "tipo_dia_id": "util",
                              "horas": ["07:00", "07:10", "07:20"]}),
        ("POST", "/paragens", {"id": "P11"}),
        ("PUT", "/calendario-excecoes/2099-07-15", {"tipo_dia_id": "nao_existe", "descricao": "d"}),
    ],
)
def test_rf18_escrita_recusada_nao_gera_evento(metodo, caminho, corpo, staff):
    assert _escrever(staff, metodo, caminho, corpo).status_code in (409, 422)
    assert dados.OUTBOX == []
