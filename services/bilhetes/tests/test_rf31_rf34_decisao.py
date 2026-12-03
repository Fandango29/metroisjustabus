"""RF-31, RF-34, A-03: a decisão da validação (bilhetes.decidir_validacao), sem base de dados.

Os bilhetes são montados à mão, como a compra os deixa: SIMPLES (1 viagem, 60 min desde a
compra), DEZ_VIAGENS (10 viagens, 30 dias), DIARIO (passe de 24 h desde a 1.ª validação) e
MENSAL (passe do mês civil da 1.ª validação). Compra às 09:00 de 1 de dezembro em Lisboa.
"""

from datetime import datetime, timedelta

import pytest

from app import bilhetes, dados
from app.bilhetes import ACEITE, ANTES_DA_COMPRA, INEXISTENTE, RECUSADA, decidir_validacao

COMPRA = datetime(2026, 12, 1, 9, 0, tzinfo=bilhetes.FUSO)
TIPOS = {tipo["id"]: tipo for tipo in dados.TIPOS_BILHETE}


def _bilhete(tipo_id, **campos):
    tipo = TIPOS[tipo_id]
    inicio, fim = bilhetes.validade_na_compra(tipo, COMPRA)
    return {
        "id": 1,
        "tipo_id": tipo_id,
        "viagens_restantes": tipo["viagens"],
        "comprado_em": COMPRA,
        "inicio_validade": inicio,
        "fim_validade": fim,
        "primeira_validacao_em": None,
        **campos,
    }


def _depois(bilhete, decisao):
    """O bilhete como fica depois de uma validação aceite."""
    return {**bilhete, **decisao.alteracoes}


def _decidir(bilhete, minutos, ja_validado=False, tipo=None):
    tipo = tipo or (TIPOS[bilhete["tipo_id"]] if bilhete else None)
    return decidir_validacao(bilhete, tipo, COMPRA + timedelta(minutes=minutos), ja_validado)


# Simples


def test_rf34_simples_primeira_validacao_gasta_a_viagem():
    decisao = _decidir(_bilhete("SIMPLES"), 10)
    assert decisao.resultado == ACEITE
    assert decisao.motivo is None
    assert decisao.revalidacao is False
    instante = COMPRA + timedelta(minutes=10)
    assert decisao.alteracoes == {"primeira_validacao_em": instante, "viagens_restantes": 0}


def test_rf31_simples_noutra_viagem_depois_de_validado_e_esgotado():
    bilhete = _bilhete("SIMPLES")
    usado = _depois(bilhete, _decidir(bilhete, 10))
    decisao = _decidir(usado, 20)
    assert (decisao.resultado, decisao.motivo, decisao.alteracoes) == (RECUSADA, "esgotado", None)


def test_rf31_a03_revalidar_simples_esgotado_na_mesma_viagem_e_aceite():
    """A-03: a revalidação (b) vem antes do esgotado (d). Aceite, sem alterações."""
    bilhete = _bilhete("SIMPLES")
    usado = _depois(bilhete, _decidir(bilhete, 10))
    assert bilhetes.calcular_estado(usado, COMPRA + timedelta(minutes=12)) == bilhetes.ESGOTADO
    decisao = _decidir(usado, 12, ja_validado=True)
    assert decisao.resultado == ACEITE
    assert decisao.revalidacao is True
    assert decisao.motivo is None
    assert decisao.alteracoes is None


def test_rf31_a03_revalidar_depois_do_fim_da_validade_e_aceite():
    """A-03: a revalidação vem também antes do expirado (validado às 09:50, revalidado às
    10:05 na mesma viagem, já depois do fim às 10:00)."""
    bilhete = _bilhete("DEZ_VIAGENS", fim_validade=COMPRA + timedelta(minutes=60))
    usado = _depois(bilhete, _decidir(bilhete, 50))
    decisao = _decidir(usado, 65, ja_validado=True)
    assert (decisao.resultado, decisao.revalidacao) == (ACEITE, True)


def test_rf31_simples_expirado_no_fim_exato():
    # O fim da validade (10:00) é exclusivo; um segundo antes ainda vale
    bilhete = _bilhete("SIMPLES")
    assert _decidir(bilhete, 60).motivo == "expirado"
    instante = COMPRA + timedelta(minutes=60) - timedelta(seconds=1)
    assert decidir_validacao(bilhete, TIPOS["SIMPLES"], instante, False).resultado == ACEITE


def test_rf31_antes_da_compra_e_recusado():
    decisao = _decidir(_bilhete("SIMPLES"), -1)
    assert (decisao.resultado, decisao.motivo) == (RECUSADA, ANTES_DA_COMPRA)
    # No instante exato da compra já vale
    assert _decidir(_bilhete("SIMPLES"), 0).resultado == ACEITE


def test_rf31_codigo_inexistente_e_recusado():
    decisao = decidir_validacao(None, None, COMPRA, False)
    assert (decisao.resultado, decisao.motivo, decisao.revalidacao) == (
        RECUSADA,
        INEXISTENTE,
        False,
    )


# Dez viagens


def test_rf34_dez_viagens_gasta_uma_de_cada_vez():
    bilhete = _bilhete("DEZ_VIAGENS")
    primeira = _decidir(bilhete, 5)
    assert primeira.alteracoes["viagens_restantes"] == 9
    bilhete = _depois(bilhete, primeira)
    segunda = _decidir(bilhete, 50)
    # A primeira validação fica a da primeira vez; a validade não muda (começou na compra)
    assert segunda.alteracoes == {"viagens_restantes": 8}


def test_rf31_dez_viagens_com_a_ultima_viagem_gasta_e_esgotado():
    bilhete = _bilhete(
        "DEZ_VIAGENS", viagens_restantes=1, primeira_validacao_em=COMPRA + timedelta(minutes=1)
    )
    ultima = _depois(bilhete, _decidir(bilhete, 30))
    assert ultima["viagens_restantes"] == 0
    assert _decidir(ultima, 40).motivo == "esgotado"


def test_rf31_dez_viagens_esgotado_tem_prioridade_sobre_expirado():
    bilhete = _bilhete("DEZ_VIAGENS", viagens_restantes=0)
    assert _decidir(bilhete, 60 * 24 * 31).motivo == "esgotado"


# Passes


def test_rf34_passe_diario_ativado_na_primeira_validacao():
    passe = _bilhete("DIARIO")
    assert passe["fim_validade"] is None
    decisao = _decidir(passe, 120)
    instante = COMPRA + timedelta(minutes=120)
    assert decisao.alteracoes == {
        "primeira_validacao_em": instante,
        "inicio_validade": instante,
        "fim_validade": instante + timedelta(hours=24),
    }
    assert "viagens_restantes" not in decisao.alteracoes


def test_rf34_passe_ja_ativo_aceita_sem_alteracoes_e_depois_expira():
    passe = _bilhete("DIARIO")
    ativo = _depois(passe, _decidir(passe, 120))
    seguinte = _decidir(ativo, 600)
    assert (seguinte.resultado, seguinte.alteracoes, seguinte.revalidacao) == (ACEITE, {}, False)
    assert _decidir(ativo, 120 + 24 * 60).motivo == "expirado"


def test_rf34_passe_nunca_validado_nao_expira():
    # Comprado há 3 meses e ainda emitido: a validade só começa agora
    assert _decidir(_bilhete("DIARIO"), 60 * 24 * 90).resultado == ACEITE


def test_rf34_passe_mensal_vale_ate_ao_fim_do_mes_da_primeira_validacao():
    passe = _bilhete("MENSAL")
    decisao = _decidir(passe, 60 * 24 * 14)  # 15 de dezembro
    assert decisao.alteracoes["fim_validade"] == datetime(2027, 1, 1, tzinfo=bilhetes.FUSO)


def test_rf34_passe_usa_a_validade_do_tipo_atual():
    """Um PATCH ao tipo antes da primeira validação muda a duração do passe (#27)."""
    passe = _bilhete("DIARIO")
    tipo = {**TIPOS["DIARIO"], "validade_minutos": 2880}
    decisao = _decidir(passe, 0, tipo=tipo)
    assert decisao.alteracoes["fim_validade"] == COMPRA + timedelta(hours=48)


def test_rf31_estado_nunca_entra_nas_alteracoes():
    for tipo_id in TIPOS:
        decisao = _decidir(_bilhete(tipo_id), 1)
        assert "estado" not in decisao.alteracoes


def test_rf31_instante_sem_fuso_da_erro():
    with pytest.raises(ValueError):
        decidir_validacao(_bilhete("SIMPLES"), TIPOS["SIMPLES"], datetime(2026, 12, 1, 9), False)


def test_rf31_compara_instantes_em_utc_noutro_fuso():
    # 08:59:59 em Lisboa escrito como 09:59:59+01:00 continua antes da compra
    instante = datetime.fromisoformat("2026-12-01T09:59:59+01:00")
    decisao = decidir_validacao(_bilhete("SIMPLES"), TIPOS["SIMPLES"], instante, False)
    assert decisao.motivo == ANTES_DA_COMPRA
