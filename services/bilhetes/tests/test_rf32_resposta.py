"""RF-30 a RF-34, A-03: POST /validacoes em memória, as respostas e o bilhete atualizado.

Em memória (sem DATABASE_URL), com as fixtures autouse do conftest (bilhetes, validações e
outbox vazios). A mesma coisa numa base real está em
tests/integracao/test_integracao_rf30_validacao.py.
"""

import io
import json
import logging
from datetime import timedelta

import pytest

from app import dados
from app.observabilidade import FormatadorJSON
from tests.apoio_validacao import CHAVE, comprar, corpo, validar
from tests.conftest import SUB_PASSAGEIRO, SUB_VALIDADOR

CAMPOS_RESPOSTA = {"resultado", "motivo", "revalidacao", "validacao_id", "bilhete"}


@pytest.fixture(autouse=True)
def sem_base_de_dados(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)


def _bilhete_guardado(bilhete_id):
    return next(b for b in dados.BILHETES if b["id"] == bilhete_id)


# Aceites


def test_rf32_aceite_nova_da_201_com_o_bilhete_depois_da_validacao(validador, relogio):
    bilhete = comprar("DEZ_VIAGENS")
    resposta = validar(validador, corpo(bilhete["codigo"], relogio.agora + timedelta(minutes=5)))
    assert resposta.status_code == 201, resposta.text
    corpo_resposta = resposta.json()
    assert set(corpo_resposta) == CAMPOS_RESPOSTA
    assert corpo_resposta["resultado"] == "aceite"
    assert corpo_resposta["motivo"] is None
    assert corpo_resposta["revalidacao"] is False
    assert corpo_resposta["validacao_id"] == str(dados.VALIDACOES[0]["id"])
    assert corpo_resposta["bilhete"] == {
        "tipo_id": "DEZ_VIAGENS",
        "estado": "ativo",
        "viagens_restantes": 9,
        "fim_validade": "2026-12-31T09:00:00+00:00",
    }


def test_rf34_aceite_atualiza_o_bilhete_guardado(validador, relogio):
    bilhete = comprar("SIMPLES")
    instante = relogio.agora = relogio.agora + timedelta(minutes=10)
    assert validar(validador, corpo(bilhete["codigo"], instante)).status_code == 201
    guardado = _bilhete_guardado(bilhete["id"])
    assert guardado["viagens_restantes"] == 0
    assert guardado["primeira_validacao_em"] == instante
    assert guardado["estado"] == "emitido"  # a coluna estado nunca se toca (RF-25)
    [registada] = dados.VALIDACOES
    assert registada["bilhete_id"] == bilhete["id"]
    assert registada["validador_id"] == SUB_VALIDADOR
    assert registada["consumiu_viagem"] is True


def test_rf34_passe_ativado_pela_primeira_validacao(validador, relogio):
    passe = comprar("DIARIO")
    instante = relogio.agora + timedelta(hours=2)
    relogio.agora = instante
    resposta = validar(validador, corpo(passe["codigo"], instante))
    assert resposta.status_code == 201
    assert resposta.json()["bilhete"] == {
        "tipo_id": "DIARIO",
        "estado": "ativo",
        "viagens_restantes": None,
        "fim_validade": "2026-12-02T11:00:00+00:00",
    }
    guardado = _bilhete_guardado(passe["id"])
    assert guardado["inicio_validade"] == instante
    assert dados.VALIDACOES[0]["consumiu_viagem"] is False


# A-03: revalidação


def test_rf31_a03_revalidar_simples_esgotado_na_mesma_viagem_e_aceite(validador, relogio):
    bilhete = comprar("SIMPLES")
    instante = relogio.agora = relogio.agora + timedelta(minutes=10)
    assert validar(validador, corpo(bilhete["codigo"], instante)).status_code == 201
    outbox_antes = list(dados.OUTBOX)
    resposta = validar(
        validador, corpo(bilhete["codigo"], instante + timedelta(minutes=2)), chave="outra"
    )
    assert resposta.status_code == 200
    assert resposta.json()["resultado"] == "aceite"
    assert resposta.json()["revalidacao"] is True
    assert resposta.json()["validacao_id"] is None
    assert resposta.json()["bilhete"]["viagens_restantes"] == 0
    assert _bilhete_guardado(bilhete["id"])["viagens_restantes"] == 0
    assert len(dados.VALIDACOES) == 1
    assert dados.OUTBOX == outbox_antes


def test_a03_mesmo_bilhete_noutra_viagem_ou_noutro_dia_nao_e_revalidacao(validador, relogio):
    bilhete = comprar("DEZ_VIAGENS")
    instante = relogio.agora = relogio.agora + timedelta(minutes=10)
    assert validar(validador, corpo(bilhete["codigo"], instante)).status_code == 201
    outra_viagem = corpo(bilhete["codigo"], instante, viagem_id="L1-U-0800")
    assert validar(validador, outra_viagem, chave="k2").status_code == 201
    outro_dia = corpo(bilhete["codigo"], instante, data_servico="2026-11-30")
    assert validar(validador, outro_dia, chave="k3").status_code == 201
    assert _bilhete_guardado(bilhete["id"])["viagens_restantes"] == 7
    assert len(dados.VALIDACOES) == 3


# Recusadas


@pytest.mark.parametrize(
    ("minutos", "motivo"), [(-5, "antes_da_compra"), (60, "expirado"), (61, "expirado")]
)
def test_rf32_recusada_da_200_com_o_motivo_e_nao_regista(validador, relogio, minutos, motivo):
    bilhete = comprar("SIMPLES")
    relogio.agora += timedelta(minutes=max(minutos, 0))
    instante = bilhete["comprado_em"] + timedelta(minutes=minutos)
    resposta = validar(validador, corpo(bilhete["codigo"], instante))
    assert resposta.status_code == 200
    assert resposta.json() == {
        "resultado": "recusada",
        "motivo": motivo,
        "revalidacao": False,
        "validacao_id": None,
        "bilhete": None,
    }
    assert dados.VALIDACOES == []
    assert dados.OUTBOX[1:] == []  # só o BilheteEmitido da compra
    assert _bilhete_guardado(bilhete["id"])["viagens_restantes"] == 1


def test_rf32_esgotado_noutra_viagem(validador, relogio):
    bilhete = comprar("SIMPLES")
    assert validar(validador, corpo(bilhete["codigo"], relogio.agora)).status_code == 201
    resposta = validar(
        validador, corpo(bilhete["codigo"], relogio.agora, viagem_id="L1-U-0800"), chave="k2"
    )
    assert resposta.status_code == 200
    assert (resposta.json()["resultado"], resposta.json()["motivo"]) == ("recusada", "esgotado")
    assert len(dados.VALIDACOES) == 1


@pytest.mark.parametrize("codigo", ["nao-existe-este-codigo", "fora do formato!"])
def test_rf32_codigo_inexistente(validador, relogio, codigo):
    resposta = validar(validador, corpo(codigo, relogio.agora))
    assert resposta.status_code == 200
    assert resposta.json()["motivo"] == "inexistente"
    assert resposta.json()["bilhete"] is None
    assert dados.VALIDACOES == []


def test_rf32_resposta_nunca_tem_codigo_passageiro_nem_validador(validador, relogio):
    bilhete = comprar("SIMPLES")
    for chave in ("k1", "k1", "k2"):
        texto = validar(validador, corpo(bilhete["codigo"], relogio.agora), chave=chave).text
        for proibido in (bilhete["codigo"], SUB_PASSAGEIRO, SUB_VALIDADOR, "codigo", "passageiro"):
            assert proibido not in texto


# Logs (RNF-10, RNF-11)


def test_rnf11_logs_da_validacao_sem_codigo_nem_chave(validador, relogio, caplog):
    bilhete = comprar("SIMPLES")
    chave = "chave-que-nao-pode-aparecer"
    with caplog.at_level(logging.DEBUG):
        validar(validador, corpo(bilhete["codigo"], relogio.agora), chave=chave)
        validar(validador, corpo(bilhete["codigo"], relogio.agora), chave=chave)
        validar(validador, corpo(bilhete["codigo"], relogio.agora, viagem_id="V2"), chave="k2")
        validar(validador, corpo("codigo-inventado", relogio.agora), chave="k3")
    saida = io.StringIO()
    formatador = FormatadorJSON("bilhetes")
    for registo in caplog.records:
        saida.write(formatador.format(registo) + "\n")
    texto = saida.getvalue()
    assert bilhete["codigo"] not in texto
    assert "codigo-inventado" not in texto
    assert chave not in texto
    auditoria = [
        json.loads(linha)
        for linha in texto.splitlines()
        if json.loads(linha)["mensagem"] in ("bilhete validado", "validação recusada")
    ]
    assert [(a["acao"], a["motivo"], a["bilhete_id"]) for a in auditoria] == [
        ("aceite", None, bilhete["id"]),
        ("validacao_repetida", None, bilhete["id"]),
        ("recusada", "esgotado", bilhete["id"]),
        ("recusada", "inexistente", None),
    ]
    assert all(a["sub"] == SUB_VALIDADOR for a in auditoria)


def test_rnf11_chave_e_a_do_cabecalho(validador, relogio):
    bilhete = comprar("SIMPLES")
    assert validar(validador, corpo(bilhete["codigo"], relogio.agora)).status_code == 201
    assert dados.VALIDACOES[0]["chave_idempotencia"] == CHAVE
