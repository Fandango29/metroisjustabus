"""RF-25, RF-26, A-01 contra um PostgreSQL real: validade escrita na compra, estado calculado a
partir das linhas da base e o script 03-primeira-validacao.sql (#27).

A validação (RF-34) é da onda 2: aqui a linha é preparada com UPDATE, como a validação a deixará,
e o estado é lido pela API (uma compra repetida devolve o bilhete guardado, com o estado desse
momento).
"""

from datetime import UTC, datetime, timedelta

import psycopg
import pytest
from fastapi.testclient import TestClient

from app.bilhetes import FUSO
from app.main import app
from tests.integracao.base_testes import correr_script, scripts_init_db

cliente = TestClient(app)

CHAVE = "a1b2c3d4-0000-4000-8000-000000000027"
SQL_VALIDADE = (
    "SELECT comprado_em, inicio_validade, fim_validade, primeira_validacao_em"
    " FROM bilhetes WHERE id = %s"
)


def _comprar(cabecalhos, tipo_id, chave=CHAVE):
    resposta = cliente.post(
        "/bilhetes", json={"tipo_id": tipo_id}, headers={**cabecalhos, "Idempotency-Key": chave}
    )
    assert resposta.status_code in (200, 201), resposta.text
    return resposta.json()


def _script_03():
    return next(s for s in scripts_init_db() if s.name.startswith("03-"))


# Validade escrita na compra


@pytest.mark.parametrize(
    ("tipo_id", "duracao"),
    [("SIMPLES", timedelta(minutes=60)), ("DEZ_VIAGENS", timedelta(days=30))],
)
def test_rf25_compra_com_viagens_escreve_a_validade_na_base(
    base, passageiro, relogio, tipo_id, duracao
):
    bilhete = _comprar(passageiro, tipo_id)
    assert bilhete["estado"] == "emitido"
    assert base.sql(SQL_VALIDADE, (bilhete["id"],)) == [
        (relogio.agora, relogio.agora, relogio.agora + duracao, None)
    ]


@pytest.mark.parametrize("tipo_id", ["DIARIO", "MENSAL"])
def test_rf25_compra_de_passe_deixa_a_validade_vazia_na_base(base, passageiro, relogio, tipo_id):
    bilhete = _comprar(passageiro, tipo_id)
    assert bilhete["estado"] == "emitido"
    assert base.sql(SQL_VALIDADE, (bilhete["id"],)) == [(relogio.agora, None, None, None)]


# Estado calculado a partir da linha guardada


def test_rf25_dez_viagens_ativo_esgotado_e_expirado_a_partir_da_base(base, passageiro, relogio):
    bilhete = _comprar(passageiro, "DEZ_VIAGENS")
    base.sql(
        "UPDATE bilhetes SET primeira_validacao_em = %s, viagens_restantes = 4 WHERE id = %s",
        (relogio.agora + timedelta(hours=1), bilhete["id"]),
    )
    relogio.agora += timedelta(days=2)
    assert _comprar(passageiro, "DEZ_VIAGENS")["estado"] == "ativo"
    relogio.agora += timedelta(days=28)  # 30 dias depois da compra
    assert _comprar(passageiro, "DEZ_VIAGENS")["estado"] == "expirado"
    base.sql("UPDATE bilhetes SET viagens_restantes = 0 WHERE id = %s", (bilhete["id"],))
    assert _comprar(passageiro, "DEZ_VIAGENS")["estado"] == "esgotado"
    # a coluna estado não é lida
    assert base.valor("SELECT estado FROM bilhetes WHERE id = %s", (bilhete["id"],)) == "emitido"


def test_rf25_mensal_ativo_ate_ao_fim_do_mes_a_partir_da_base(base, passageiro, relogio):
    bilhete = _comprar(passageiro, "MENSAL")
    primeira = datetime(2027, 2, 10, 8, 0, tzinfo=FUSO)
    base.sql(
        "UPDATE bilhetes SET primeira_validacao_em = %s, inicio_validade = %s,"
        " fim_validade = %s WHERE id = %s",
        (primeira, primeira, datetime(2027, 3, 1, tzinfo=FUSO), bilhete["id"]),
    )
    relogio.agora = datetime(2027, 2, 28, 23, 59, tzinfo=FUSO)
    assert _comprar(passageiro, "MENSAL")["estado"] == "ativo"
    relogio.agora = datetime(2027, 3, 1, tzinfo=FUSO)
    assert _comprar(passageiro, "MENSAL")["estado"] == "expirado"


# RF-26: código único na base


def test_rf26_codigo_unico_na_base(base):
    with pytest.raises(psycopg.errors.UniqueViolation):
        for chave in ("c1", "c2"):
            base.sql(
                "INSERT INTO bilhetes (codigo, tipo_id, passageiro_id, preco_pago_centimos,"
                " chave_idempotencia) VALUES ('mesmo-codigo', 'SIMPLES', 'p', 150, %s)",
                (chave,),
            )


# Script 03: idempotente e acerta só os bilhetes com viagens sem validade


def _inserir_antigo(base, tipo_id, viagens, chave, comprado_em):
    """Um bilhete como a #26 o escrevia: sem validade."""
    return base.valor(
        "INSERT INTO bilhetes (codigo, tipo_id, passageiro_id, viagens_restantes,"
        " preco_pago_centimos, chave_idempotencia, comprado_em)"
        " VALUES (%s, %s, 'p', %s, 100, %s, %s) RETURNING id",
        (f"codigo-{chave}", tipo_id, viagens, chave, comprado_em),
    )


def test_rf25_script_03_acerta_os_bilhetes_antigos_e_e_idempotente(base):
    base.sql(
        "INSERT INTO tipos_bilhete (id, nome, preco_centimos, validade_tipo, viagens, condicoes)"
        " VALUES ('MES_20', 'Mês com 20 viagens', 2000, 'mes_civil', 20, 'Teste.')"
    )
    compra = datetime(2027, 3, 15, 9, 0, tzinfo=UTC)
    simples = _inserir_antigo(base, "SIMPLES", 1, "k1", compra)
    dez = _inserir_antigo(base, "DEZ_VIAGENS", 10, "k2", compra)
    mes_20 = _inserir_antigo(base, "MES_20", 20, "k3", compra)
    diario = _inserir_antigo(base, "DIARIO", None, "k4", compra)
    ja_tinha = _inserir_antigo(base, "SIMPLES", 1, "k5", compra)
    fim_proprio = datetime(2027, 3, 15, 9, 30, tzinfo=UTC)
    base.sql(
        "UPDATE bilhetes SET inicio_validade = %s, fim_validade = %s WHERE id = %s",
        (compra, fim_proprio, ja_tinha),
    )
    esperado = {
        simples: (compra, compra, compra + timedelta(minutes=60), None),
        dez: (compra, compra, compra + timedelta(days=30), None),
        # mês civil de Lisboa: 1/04 às 00:00 (hora de verão) = 31/03 às 23:00 UTC
        mes_20: (compra, compra, datetime(2027, 3, 31, 23, 0, tzinfo=UTC), None),
        diario: (compra, None, None, None),
        ja_tinha: (compra, compra, fim_proprio, None),
    }
    with psycopg.connect(base.url, autocommit=True) as ligacao:
        for _ in range(2):
            correr_script(ligacao, _script_03())
            for bilhete_id, linha in esperado.items():
                assert base.sql(SQL_VALIDADE, (bilhete_id,)) == [linha]
