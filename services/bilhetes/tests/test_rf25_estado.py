"""RF-25, A-01, A-17: estado e validade do bilhete, com dados preparados e o instante fixo.

A validação (RF-34) é da onda 2: aqui prepara-se o bilhete como ela o deixará (ver o docstring de
app/bilhetes.py) e confirma-se o estado calculado em cada caso.
"""

from datetime import UTC, datetime, timedelta

import pytest

from app import bilhetes, dados
from app.bilhetes import ATIVO, EMITIDO, ESGOTADO, EXPIRADO, FUSO

UM_US = timedelta(microseconds=1)


def _tipo(tipo_id):
    return next(t for t in dados.TIPOS_BILHETE if t["id"] == tipo_id)


def _comprado(tipo_id, comprado_em):
    """O bilhete tal como a compra o escreve."""
    tipo = _tipo(tipo_id)
    inicio, fim = bilhetes.validade_na_compra(tipo, comprado_em)
    return {
        "tipo_id": tipo_id,
        "viagens_restantes": tipo["viagens"],
        "comprado_em": comprado_em,
        "inicio_validade": inicio,
        "fim_validade": fim,
        "primeira_validacao_em": None,
    }


def _validado(bilhete, instante, viagens_usadas=1):
    """O bilhete como a validação (RF-34) o deixará depois de `viagens_usadas` validações, a
    primeira no instante dado."""
    tipo = _tipo(bilhete["tipo_id"])
    novo = {**bilhete, "primeira_validacao_em": instante}
    if bilhete["viagens_restantes"] is None:
        novo["inicio_validade"] = instante
        novo["fim_validade"] = bilhetes.fim_da_validade(
            tipo["validade_tipo"], tipo["validade_minutos"], instante
        )
    else:
        novo["viagens_restantes"] = bilhete["viagens_restantes"] - viagens_usadas
    return novo


def _lisboa(*partes):
    return datetime(*partes, tzinfo=FUSO)


def _real(fim, inicio):
    """Tempo real entre dois instantes (com o mesmo fuso, o Python subtrai horas de relógio)."""
    return fim.astimezone(UTC) - inicio.astimezone(UTC)


COMPRA = _lisboa(2026, 12, 1, 9, 0)


# Agora (A-17)


def test_rf25_agora_e_em_hora_de_lisboa():
    instante = bilhetes.agora()
    assert instante.tzinfo == FUSO
    assert abs(instante - datetime.now(UTC)) < timedelta(seconds=5)


def test_rf25_instante_sem_fuso_e_recusado():
    bilhete = _comprado("SIMPLES", COMPRA)
    with pytest.raises(ValueError):
        bilhetes.calcular_estado(bilhete, datetime(2026, 12, 1, 9, 30))
    with pytest.raises(ValueError):
        bilhetes.fim_da_validade("minutos", 60, datetime(2026, 12, 1, 9, 30))


def test_rf25_validade_tipo_desconhecido_e_recusado():
    with pytest.raises(ValueError):
        bilhetes.fim_da_validade("anual", None, COMPRA)


# Bilhete simples: 1 viagem, 60 minutos desde a compra


def test_rf25_simples_emitido_ate_ao_fim_da_validade():
    bilhete = _comprado("SIMPLES", COMPRA)
    assert bilhete["inicio_validade"] == COMPRA
    assert bilhete["fim_validade"] == _lisboa(2026, 12, 1, 10, 0)
    assert bilhetes.calcular_estado(bilhete, COMPRA) == EMITIDO
    assert bilhetes.calcular_estado(bilhete, _lisboa(2026, 12, 1, 10, 0) - UM_US) == EMITIDO


def test_rf25_simples_expirado_aos_60_minutos_sem_validacao():
    bilhete = _comprado("SIMPLES", COMPRA)
    assert bilhetes.calcular_estado(bilhete, _lisboa(2026, 12, 1, 10, 0)) == EXPIRADO


def test_rf25_simples_esgotado_depois_da_validacao():
    bilhete = _validado(_comprado("SIMPLES", COMPRA), _lisboa(2026, 12, 1, 9, 20))
    assert bilhete["viagens_restantes"] == 0
    assert bilhetes.calcular_estado(bilhete, _lisboa(2026, 12, 1, 9, 20)) == ESGOTADO


def test_rf25_esgotado_prevalece_sobre_expirado():
    bilhete = _validado(_comprado("SIMPLES", COMPRA), _lisboa(2026, 12, 1, 9, 20))
    assert bilhetes.calcular_estado(bilhete, _lisboa(2027, 1, 1)) == ESGOTADO


# Cartão de 10 viagens: 30 dias desde a compra


def test_rf25_dez_viagens_emitido_ativo_e_esgotado():
    comprado = _comprado("DEZ_VIAGENS", COMPRA)
    assert bilhetes.calcular_estado(comprado, COMPRA) == EMITIDO
    primeira = _lisboa(2026, 12, 2, 8, 0)
    assert bilhetes.calcular_estado(_validado(comprado, primeira), primeira) == ATIVO
    assert bilhetes.calcular_estado(_validado(comprado, primeira, 9), primeira) == ATIVO
    assert bilhetes.calcular_estado(_validado(comprado, primeira, 10), primeira) == ESGOTADO


def test_rf25_dez_viagens_expira_30_dias_depois_da_compra():
    comprado = _comprado("DEZ_VIAGENS", COMPRA)
    fim = _lisboa(2026, 12, 31, 9, 0)
    assert comprado["fim_validade"] == fim
    usado = _validado(comprado, _lisboa(2026, 12, 2, 8, 0), 3)
    assert bilhetes.calcular_estado(usado, fim - UM_US) == ATIVO
    assert bilhetes.calcular_estado(usado, fim) == EXPIRADO
    assert bilhetes.calcular_estado(comprado, fim) == EXPIRADO


def test_rf25_dez_viagens_30_dias_reais_atravessando_a_mudanca_de_hora():
    # 28/03/2027: os relógios avançam uma hora; 30 dias reais acabam às 10:00 do relógio
    comprado = _comprado("DEZ_VIAGENS", _lisboa(2027, 3, 15, 9, 0))
    assert comprado["fim_validade"] == _lisboa(2027, 4, 14, 10, 0)
    assert _real(comprado["fim_validade"], comprado["inicio_validade"]) == timedelta(days=30)


# Passe diário: 24 horas reais desde a primeira validação


def test_rf25_diario_emitido_sem_validade_nunca_expira():
    comprado = _comprado("DIARIO", COMPRA)
    assert comprado["inicio_validade"] is None
    assert comprado["fim_validade"] is None
    assert bilhetes.calcular_estado(comprado, _lisboa(2030, 1, 1)) == EMITIDO


def test_rf25_diario_ativo_24_horas_depois_expirado():
    primeira = _lisboa(2026, 12, 5, 18, 30)
    bilhete = _validado(_comprado("DIARIO", COMPRA), primeira)
    assert bilhete["viagens_restantes"] is None
    assert bilhete["fim_validade"] == _lisboa(2026, 12, 6, 18, 30)
    assert bilhetes.calcular_estado(bilhete, primeira) == ATIVO
    assert bilhetes.calcular_estado(bilhete, _lisboa(2026, 12, 6, 18, 30) - UM_US) == ATIVO
    assert bilhetes.calcular_estado(bilhete, _lisboa(2026, 12, 6, 18, 30)) == EXPIRADO


@pytest.mark.parametrize(
    ("primeira", "fim_no_relogio"),
    [
        # 28/03/2027 às 01:00 os relógios avançam: 24 h reais acabam às 11:00
        (_lisboa(2027, 3, 27, 10, 0), _lisboa(2027, 3, 28, 11, 0)),
        # 25/10/2026 às 02:00 os relógios recuam: 24 h reais acabam às 09:00
        (_lisboa(2026, 10, 24, 10, 0), _lisboa(2026, 10, 25, 9, 0)),
    ],
)
def test_rf25_diario_24_horas_reais_na_mudanca_de_hora(primeira, fim_no_relogio):
    bilhete = _validado(_comprado("DIARIO", COMPRA), primeira)
    assert bilhete["fim_validade"] == fim_no_relogio
    assert _real(bilhete["fim_validade"], primeira) == timedelta(hours=24)
    assert bilhetes.calcular_estado(bilhete, fim_no_relogio - UM_US) == ATIVO
    assert bilhetes.calcular_estado(bilhete, fim_no_relogio) == EXPIRADO


def test_rf25_diario_na_hora_repetida_compara_o_instante_real():
    # 25/10/2026: das 01:00 às 02:00 o relógio passa duas vezes (fold 0 em hora de verão,
    # fold 1 em hora de inverno). Validado às 01:30 de sábado (verão), acaba às 01:30 (fold 0)
    bilhete = _validado(_comprado("DIARIO", COMPRA), _lisboa(2026, 10, 24, 1, 30))
    # na hora repetida, o == entre fusos diferentes dá sempre False (PEP 495): compara-se em UTC
    assert bilhete["fim_validade"].astimezone(UTC) == datetime(2026, 10, 25, 0, 30, tzinfo=UTC)
    # 01:10 da segunda passagem (01:10 UTC) já é depois do fim, apesar de "01:10 < 01:30"
    segunda_passagem = datetime(2026, 10, 25, 1, 10, fold=1, tzinfo=FUSO)
    assert bilhetes.calcular_estado(bilhete, segunda_passagem) == EXPIRADO
    primeira_passagem = datetime(2026, 10, 25, 1, 10, fold=0, tzinfo=FUSO)
    assert bilhetes.calcular_estado(bilhete, primeira_passagem) == ATIVO


# Passe mensal: do 1.º ao último dia do mês civil da primeira validação


def test_rf25_mensal_emitido_sem_validade_nunca_expira():
    comprado = _comprado("MENSAL", COMPRA)
    assert comprado["fim_validade"] is None
    assert bilhetes.calcular_estado(comprado, _lisboa(2031, 6, 1)) == EMITIDO


@pytest.mark.parametrize(
    ("primeira", "ultimo_dia", "fim"),
    [
        (_lisboa(2027, 1, 10, 8, 0), _lisboa(2027, 1, 31, 23, 59), _lisboa(2027, 2, 1)),
        (_lisboa(2027, 4, 2, 8, 0), _lisboa(2027, 4, 30, 23, 59), _lisboa(2027, 5, 1)),
        (_lisboa(2027, 2, 1, 0, 0), _lisboa(2027, 2, 28, 23, 59), _lisboa(2027, 3, 1)),
        (_lisboa(2028, 2, 15, 12, 0), _lisboa(2028, 2, 29, 23, 59), _lisboa(2028, 3, 1)),
        (_lisboa(2026, 12, 20, 7, 0), _lisboa(2026, 12, 31, 23, 59), _lisboa(2027, 1, 1)),
    ],
    ids=["janeiro-31", "abril-30", "fevereiro-28", "fevereiro-29", "dezembro-janeiro"],
)
def test_rf25_mensal_vale_ate_ao_ultimo_dia_do_mes_civil(primeira, ultimo_dia, fim):
    bilhete = _validado(_comprado("MENSAL", COMPRA), primeira)
    assert bilhete["inicio_validade"] == primeira
    assert bilhete["fim_validade"] == fim
    assert bilhetes.calcular_estado(bilhete, primeira) == ATIVO
    assert bilhetes.calcular_estado(bilhete, ultimo_dia) == ATIVO
    assert bilhetes.calcular_estado(bilhete, fim - UM_US) == ATIVO
    assert bilhetes.calcular_estado(bilhete, fim) == EXPIRADO


def test_rf25_mensal_validado_no_ultimo_minuto_do_mes_expira_a_meia_noite():
    primeira = _lisboa(2027, 1, 31, 23, 59)
    bilhete = _validado(_comprado("MENSAL", COMPRA), primeira)
    assert bilhetes.calcular_estado(bilhete, primeira) == ATIVO
    assert bilhetes.calcular_estado(bilhete, _lisboa(2027, 2, 1)) == EXPIRADO


def test_rf25_mensal_usa_o_mes_de_lisboa_e_nao_o_de_utc():
    # 30/04 às 23:30 UTC já é 1/05 às 00:30 em Lisboa (hora de verão): vale em maio
    primeira = datetime(2027, 4, 30, 23, 30, tzinfo=UTC)
    bilhete = _validado(_comprado("MENSAL", COMPRA), primeira)
    assert bilhete["fim_validade"] == _lisboa(2027, 6, 1)
    assert bilhetes.calcular_estado(bilhete, _lisboa(2027, 5, 31, 23, 59)) == ATIVO


def test_rf25_mensal_atravessa_a_mudanca_de_hora_e_acaba_a_meia_noite_de_lisboa():
    # março de 2027 muda para a hora de verão: o fim é 1/04 às 00:00 de Lisboa (23:00 UTC)
    bilhete = _validado(_comprado("MENSAL", COMPRA), _lisboa(2027, 3, 3, 8, 0))
    assert bilhete["fim_validade"] == datetime(2027, 3, 31, 23, 0, tzinfo=UTC)
    # outubro de 2026 volta à hora de inverno: 1/11 às 00:00 de Lisboa é 00:00 UTC
    bilhete = _validado(_comprado("MENSAL", COMPRA), _lisboa(2026, 10, 3, 8, 0))
    assert bilhete["fim_validade"] == datetime(2026, 11, 1, 0, 0, tzinfo=UTC)


def test_rf25_fim_da_validade_vem_em_hora_de_lisboa():
    fim = bilhetes.fim_da_validade("minutos", 60, datetime(2026, 12, 1, 9, 0, tzinfo=UTC))
    assert fim.tzinfo == FUSO
    assert fim == _lisboa(2026, 12, 1, 10, 0)


# Estado na representação devolvida pela API


def test_rf25_representacao_usa_o_estado_calculado_e_nao_o_guardado():
    bilhete = {
        **_comprado("SIMPLES", COMPRA),
        "id": 1,
        "codigo": "c",
        "estado": "emitido",
        "preco_pago_centimos": 150,
    }
    corpo = bilhetes.representacao(bilhete, _lisboa(2026, 12, 1, 11, 0))
    assert corpo["estado"] == EXPIRADO
    assert set(corpo) == {
        "id",
        "codigo",
        "tipo_id",
        "estado",
        "viagens_restantes",
        "inicio_validade",
        "fim_validade",
        "preco_pago_centimos",
    }
