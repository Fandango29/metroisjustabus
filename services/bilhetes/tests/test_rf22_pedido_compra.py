"""RF-22, RF-23, RF-26, A-10: formato do pedido de compra, código do bilhete e pagamento simulado.

Sem base de dados nem rotas: app/compra.py, app/bilhetes.py e app/pagamento.py.
"""

import ast
import inspect
from datetime import UTC, datetime

import pytest

from app import bilhetes, compra, pagamento
from app.compra import ChaveInvalida
from app.repositorio import DadosInvalidos, TipoNaoEncontrado

# Chave de idempotência


@pytest.mark.parametrize(
    "chave",
    ["a", "3f2b9c1e-7d4a-4b8e-9f00-123456789abc", "compra_1", "A" * compra.MAX_CHAVE],
)
def test_rf23_chave_valida(chave):
    assert compra.ler_chave(chave) == chave


@pytest.mark.parametrize(
    "chave",
    [None, "", " ", "A" * (compra.MAX_CHAVE + 1), "com espaço", "chave/1", "chave'1", "çãé", 123],
)
def test_rf23_chave_invalida(chave):
    with pytest.raises(ChaveInvalida):
        compra.ler_chave(chave)


def test_rf23_mensagem_da_chave_invalida_nao_repete_o_valor():
    assert "chave'1" not in ChaveInvalida.mensagem
    assert compra.CABECALHO_CHAVE in ChaveInvalida.mensagem


# Corpo do pedido


def test_rf22_pedido_so_com_o_tipo():
    assert compra.ler_pedido({"tipo_id": "SIMPLES"}) == {
        "tipo_id": "SIMPLES",
        "simular_falha": False,
    }


@pytest.mark.parametrize(
    ("corpo", "mensagem"),
    [
        ({}, "Falta o tipo_id"),
        ({"tipo_id": None}, "Falta o tipo_id"),
        ({"tipo_id": 1}, "Falta o tipo_id"),
        ({"tipo_id": "SIMPLES", "passageiro_id": "outro"}, "campos que não são permitidos"),
        ({"tipo_id": "SIMPLES", "preco_centimos": 1}, "campos que não são permitidos"),
        ({"tipo_id": "SIMPLES", "simular_falha_pagamento": "sim"}, "usar true ou false"),
        ({"tipo_id": "SIMPLES", "simular_falha_pagamento": 1}, "usar true ou false"),
    ],
)
def test_rf22_pedido_invalido(corpo, mensagem):
    with pytest.raises(DadosInvalidos, match=mensagem):
        compra.ler_pedido(corpo)


def test_rf22_campo_desconhecido_nao_e_repetido_na_mensagem():
    with pytest.raises(DadosInvalidos) as erro:
        compra.ler_pedido({"tipo_id": "SIMPLES", "campo_muito_particular": 1})
    assert "campo_muito_particular" not in erro.value.mensagem


@pytest.mark.parametrize("tipo_id", ["", "simples", "COM ESPAÇO", "A" * 21, "1SIMPLES"])
def test_rf22_tipo_id_fora_do_formato_e_tipo_inexistente(tipo_id):
    with pytest.raises(TipoNaoEncontrado):
        compra.ler_pedido({"tipo_id": tipo_id})


# A-10: falha simulada só com a variável


def test_a10_falha_simulada_recusada_sem_a_variavel(monkeypatch):
    monkeypatch.delenv(pagamento.VARIAVEL_FALHA, raising=False)
    with pytest.raises(DadosInvalidos, match="só está disponível em ambientes de teste"):
        compra.ler_pedido({"tipo_id": "SIMPLES", "simular_falha_pagamento": True})


@pytest.mark.parametrize("valor", ["0", "true", "sim", ""])
def test_a10_falha_simulada_so_com_a_variavel_igual_a_1(monkeypatch, valor):
    monkeypatch.setenv(pagamento.VARIAVEL_FALHA, valor)
    assert not pagamento.falha_simulada_permitida()


def test_a10_falha_simulada_aceite_com_a_variavel(monkeypatch):
    monkeypatch.setenv(pagamento.VARIAVEL_FALHA, "1")
    pedido = compra.ler_pedido({"tipo_id": "SIMPLES", "simular_falha_pagamento": True})
    assert pedido == {"tipo_id": "SIMPLES", "simular_falha": True}


def test_a10_falso_e_sempre_aceite(monkeypatch):
    monkeypatch.delenv(pagamento.VARIAVEL_FALHA, raising=False)
    pedido = compra.ler_pedido({"tipo_id": "SIMPLES", "simular_falha_pagamento": False})
    assert pedido["simular_falha"] is False


def test_a10_pagamento_simulado_e_sempre_aprovado():
    assert pagamento.cobrar(150) is None
    assert pagamento.cobrar(4000, simular_falha=False) is None


def test_a10_pagamento_com_falha_forcada_e_recusado():
    with pytest.raises(pagamento.PagamentoRecusado):
        pagamento.cobrar(150, simular_falha=True)


# RF-26: código do bilhete


def test_rf26_codigos_gerados_sao_diferentes_e_cabem_na_coluna():
    codigos = {bilhetes.gerar_codigo() for _ in range(1000)}
    assert len(codigos) == 1000
    assert all(len(codigo) <= 64 for codigo in codigos)
    assert all(len(codigo) >= 22 for codigo in codigos)  # 16 bytes em base64 URL-safe


def test_rf26_codigo_vem_do_modulo_secrets(monkeypatch):
    pedidos = []

    def token_falso(n):
        pedidos.append(n)
        return "codigo-do-secrets"

    monkeypatch.setattr(bilhetes.secrets, "token_urlsafe", token_falso)
    assert bilhetes.gerar_codigo() == "codigo-do-secrets"
    assert pedidos == [bilhetes.BYTES_CODIGO]
    assert bilhetes.BYTES_CODIGO >= 16


def test_rf26_modulo_do_bilhete_nao_usa_o_random():
    arvore = ast.parse(inspect.getsource(bilhetes))
    importados = {
        nome.name
        for no in ast.walk(arvore)
        if isinstance(no, ast.Import | ast.ImportFrom)
        for nome in no.names
    } | {no.module for no in ast.walk(arvore) if isinstance(no, ast.ImportFrom)}
    assert "random" not in importados
    assert "secrets" in importados


def test_rf25_estado_inicial_e_emitido():
    assert bilhetes.ESTADO_INICIAL == "emitido"


def test_rf22_representacao_tem_so_os_campos_da_resposta():
    bilhete = {
        "id": 7,
        "codigo": "abc",
        "tipo_id": "SIMPLES",
        "passageiro_id": "sub-qualquer",
        "estado": "emitido",
        "viagens_restantes": 1,
        "preco_pago_centimos": 150,
        "chave_idempotencia": "chave-1",
        # RF-24 (#28): a validade vai na resposta, em hora de Lisboa; a compra e a primeira
        # validação não vão
        "comprado_em": datetime(2026, 12, 1, 9, 0, tzinfo=bilhetes.FUSO),
        "inicio_validade": datetime(2026, 12, 1, 9, 0, tzinfo=UTC),
        "fim_validade": datetime(2026, 12, 1, 10, 0, tzinfo=UTC),
        "primeira_validacao_em": None,
    }
    instante = datetime(2026, 12, 1, 9, 30, tzinfo=bilhetes.FUSO)
    assert bilhetes.representacao(bilhete, instante) == {
        "id": 7,
        "codigo": "abc",
        "tipo_id": "SIMPLES",
        "estado": "emitido",
        "viagens_restantes": 1,
        "inicio_validade": "2026-12-01T09:00:00+00:00",
        "fim_validade": "2026-12-01T10:00:00+00:00",
        "preco_pago_centimos": 150,
    }


def test_rf24_representacao_converte_a_validade_para_hora_de_lisboa():
    """O psycopg devolve o TIMESTAMPTZ no fuso da sessão (UTC): a resposta vem em Lisboa."""
    bilhete = {
        "id": 8,
        "codigo": "abc",
        "tipo_id": "DIARIO",
        "estado": "emitido",
        "viagens_restantes": None,
        "preco_pago_centimos": 450,
        "inicio_validade": datetime(2026, 7, 1, 8, 0, tzinfo=UTC),
        "fim_validade": datetime(2026, 7, 2, 8, 0, tzinfo=UTC),
        "primeira_validacao_em": datetime(2026, 7, 1, 8, 0, tzinfo=UTC),
    }
    instante = datetime(2026, 7, 1, 12, 0, tzinfo=bilhetes.FUSO)
    corpo = bilhetes.representacao(bilhete, instante)
    assert corpo["inicio_validade"] == "2026-07-01T09:00:00+01:00"
    assert corpo["fim_validade"] == "2026-07-02T09:00:00+01:00"
    assert corpo["estado"] == "ativo"


def test_rf24_representacao_de_passe_por_validar_tem_validade_vazia():
    bilhete = {
        "id": 9,
        "codigo": "abc",
        "tipo_id": "MENSAL",
        "viagens_restantes": None,
        "preco_pago_centimos": 4000,
        "inicio_validade": None,
        "fim_validade": None,
        "primeira_validacao_em": None,
    }
    corpo = bilhetes.representacao(bilhete, datetime(2027, 1, 1, tzinfo=bilhetes.FUSO))
    assert (corpo["inicio_validade"], corpo["fim_validade"], corpo["estado"]) == (
        None,
        None,
        "emitido",
    )
