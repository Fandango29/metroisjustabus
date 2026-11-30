"""RF-22, RF-23, RNF-03: o passageiro compra um bilhete por POST /bilhetes (RNF-09, A-10).

Em memória (sem DATABASE_URL): cada teste começa sem bilhetes e com os 4 tipos do A-01
(fixtures autouse do conftest). A compra numa base real, com pedidos em paralelo, está em
tests/integracao/test_integracao_rf22.py.
"""

import io
import json
import logging
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app import bilhetes, dados, pagamento, repositorio
from app.main import app
from app.observabilidade import FormatadorJSON
from tests.conftest import SUB_PASSAGEIRO

cliente = TestClient(app)

CHAVE = "3f2b9c1e-7d4a-4b8e-9f00-123456789abc"
CAMPOS_RESPOSTA = {
    "id",
    "codigo",
    "tipo_id",
    "estado",
    "viagens_restantes",
    "inicio_validade",
    "fim_validade",
    "preco_pago_centimos",
}


@pytest.fixture(autouse=True)
def sem_base_de_dados(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv(pagamento.VARIAVEL_FALHA, raising=False)


@pytest.fixture
def emissoes(monkeypatch):
    """Espião do ponto do outbox (_depois_de_emitir)."""
    chamadas = []
    monkeypatch.setattr(
        repositorio, "_depois_de_emitir", lambda _ligacao, bilhete: chamadas.append(bilhete)
    )
    return chamadas


def _comprar(cabecalhos, corpo=None, chave=CHAVE, **opcoes):
    cabecalhos = dict(cabecalhos)
    if chave is not None:
        cabecalhos["Idempotency-Key"] = chave
    corpo = {"tipo_id": "SIMPLES"} if corpo is None else corpo
    return cliente.post("/bilhetes", json=corpo, headers=cabecalhos, **opcoes)


# RF-22: compra


def test_rf22_compra_devolve_201_com_o_bilhete_emitido(passageiro, emissoes):
    resposta = _comprar(passageiro)
    assert resposta.status_code == 201, resposta.text
    bilhete = resposta.json()
    assert set(bilhete) == CAMPOS_RESPOSTA
    assert bilhete["tipo_id"] == "SIMPLES"
    assert bilhete["estado"] == "emitido"
    assert bilhete["viagens_restantes"] == 1
    assert bilhete["preco_pago_centimos"] == 150
    assert isinstance(bilhete["codigo"], str) and len(bilhete["codigo"]) >= 22
    assert len(emissoes) == 1


@pytest.mark.parametrize(
    ("tipo_id", "viagens", "preco"),
    [("DIARIO", None, 450), ("DEZ_VIAGENS", 10, 1200), ("MENSAL", None, 4000)],
)
def test_rf22_compra_de_cada_tipo_do_a01(passageiro, tipo_id, viagens, preco):
    resposta = _comprar(passageiro, {"tipo_id": tipo_id})
    assert resposta.status_code == 201
    assert resposta.json()["viagens_restantes"] == viagens
    assert resposta.json()["preco_pago_centimos"] == preco


def test_rf22_passageiro_id_e_o_sub_do_token(passageiro):
    _comprar(passageiro)
    assert [b["passageiro_id"] for b in dados.BILHETES] == [SUB_PASSAGEIRO]


def test_rf22_passageiro_id_no_corpo_da_422_e_nao_cria(passageiro, emissoes):
    resposta = _comprar(passageiro, {"tipo_id": "SIMPLES", "passageiro_id": "outra-pessoa"})
    assert resposta.status_code == 422
    assert dados.BILHETES == []
    assert emissoes == []


def test_rf22_preco_pago_fica_congelado(passageiro, staff):
    assert _comprar(passageiro).json()["preco_pago_centimos"] == 150
    alterado = cliente.patch("/tipos-bilhete/SIMPLES", json={"preco_centimos": 200}, headers=staff)
    assert alterado.status_code == 200
    assert _comprar(passageiro).json()["preco_pago_centimos"] == 150
    assert _comprar(passageiro, chave="outra-chave").json()["preco_pago_centimos"] == 200


# RNF-09: autenticação e papéis


def test_rnf09_compra_sem_token_da_401(jwks, emissoes):
    resposta = _comprar({})
    assert resposta.status_code == 401
    assert dados.BILHETES == []
    assert emissoes == []


def test_rnf09_compra_com_token_invalido_da_401(passageiro):
    token = passageiro["Authorization"]
    assert _comprar({"Authorization": token[:-4] + "AAAA"}).status_code == 401


@pytest.mark.parametrize("papeis", [("staff",), ("administrador",), ()])
def test_rnf09_compra_sem_o_papel_passageiro_da_403(emissor, papeis):
    resposta = _comprar(emissor.cabecalhos(papeis=papeis))
    assert resposta.status_code == 403
    assert dados.BILHETES == []


def test_rnf09_sem_token_da_401_antes_de_validar_a_chave(jwks):
    assert _comprar({}, chave=None).status_code == 401


# RF-23: chave de idempotência


def test_rf23_sem_chave_da_400(passageiro, emissoes):
    resposta = _comprar(passageiro, chave=None)
    assert resposta.status_code == 400
    assert "Idempotency-Key" in resposta.json()["detail"]
    assert dados.BILHETES == []
    assert emissoes == []


@pytest.mark.parametrize("chave", ["", "chave com espacos", "x" * 101, "chave;DROP", "a.b"])
def test_rf23_chave_invalida_da_400_sem_repetir_o_valor(passageiro, chave):
    resposta = _comprar(passageiro, chave=chave)
    assert resposta.status_code == 400
    if chave:
        assert chave not in resposta.text
    assert dados.BILHETES == []


def test_rf23_mesma_chave_mesmo_tipo_devolve_200_com_o_mesmo_bilhete(passageiro, emissoes):
    primeiro = _comprar(passageiro)
    segundo = _comprar(passageiro)
    assert primeiro.status_code == 201
    assert segundo.status_code == 200
    assert segundo.json() == primeiro.json()
    assert len(dados.BILHETES) == 1
    assert len(emissoes) == 1


def test_rnf03_cinco_pedidos_iguais_criam_um_bilhete(passageiro, emissoes):
    respostas = [_comprar(passageiro) for _ in range(5)]
    assert [r.status_code for r in respostas] == [201, 200, 200, 200, 200]
    assert len({json.dumps(r.json(), sort_keys=True) for r in respostas}) == 1
    assert len(dados.BILHETES) == 1
    assert len(emissoes) == 1


def test_rf23_mesma_chave_outro_tipo_da_409(passageiro, emissoes):
    assert _comprar(passageiro, {"tipo_id": "SIMPLES"}).status_code == 201
    resposta = _comprar(passageiro, {"tipo_id": "DIARIO"})
    assert resposta.status_code == 409
    assert "chave de idempotência" in resposta.json()["detail"]
    assert len(dados.BILHETES) == 1
    assert len(emissoes) == 1


def test_rf23_passageiros_diferentes_com_a_mesma_chave_tem_bilhetes_diferentes(
    passageiro, emissor
):
    outro = emissor.cabecalhos(papeis=("passageiro",), sub="outro-passageiro")
    a = _comprar(passageiro)
    b = _comprar(outro)
    assert a.status_code == b.status_code == 201
    assert a.json()["id"] != b.json()["id"]
    assert {bil["passageiro_id"] for bil in dados.BILHETES} == {SUB_PASSAGEIRO, "outro-passageiro"}


def test_rf23_repeticao_depois_de_desativar_o_tipo_devolve_o_bilhete(passageiro, staff):
    primeiro = _comprar(passageiro)
    assert cliente.post("/tipos-bilhete/SIMPLES/desativar", headers=staff).status_code == 200
    segundo = _comprar(passageiro)
    assert segundo.status_code == 200
    assert segundo.json() == primeiro.json()


# Tipo inexistente ou desativado


@pytest.mark.parametrize("tipo_id", ["NAO_EXISTE", "tipo-com-formato-errado", "X" * 50])
def test_rf22_tipo_inexistente_da_404_sem_repetir_o_valor(passageiro, emissoes, tipo_id):
    resposta = _comprar(passageiro, {"tipo_id": tipo_id})
    assert resposta.status_code == 404
    assert resposta.json() == {"detail": "Tipo de bilhete não encontrado"}
    assert dados.BILHETES == []
    assert emissoes == []


def test_rf22_tipo_desativado_da_409(passageiro, staff, emissoes):
    assert cliente.post("/tipos-bilhete/DIARIO/desativar", headers=staff).status_code == 200
    resposta = _comprar(passageiro, {"tipo_id": "DIARIO"})
    assert resposta.status_code == 409
    assert resposta.json() == {"detail": "Este tipo de bilhete já não está à venda"}
    assert dados.BILHETES == []
    assert emissoes == []


@pytest.mark.parametrize(
    "corpo",
    [{}, {"tipo_id": None}, {"tipo_id": 3}, [], {"tipo_id": "SIMPLES", "preco_centimos": 1}],
)
def test_rf22_corpo_invalido_da_422(passageiro, corpo):
    resposta = _comprar(passageiro, corpo)
    assert resposta.status_code == 422
    assert dados.BILHETES == []


def test_rf22_corpo_que_nao_e_json_da_422(passageiro):
    cabecalhos = {**passageiro, "Idempotency-Key": CHAVE, "Content-Type": "application/json"}
    resposta = cliente.post("/bilhetes", content=b"{nao json", headers=cabecalhos)
    assert resposta.status_code == 422


# A-10: pagamento simulado


def test_a10_pagamento_falhado_da_402_sem_bilhete(passageiro, monkeypatch, emissoes):
    monkeypatch.setenv(pagamento.VARIAVEL_FALHA, "1")
    resposta = _comprar(passageiro, {"tipo_id": "SIMPLES", "simular_falha_pagamento": True})
    assert resposta.status_code == 402
    assert dados.BILHETES == []
    assert emissoes == []
    # A chave continua livre: a nova tentativa, sem a falha, emite o bilhete
    assert _comprar(passageiro).status_code == 201
    assert len(emissoes) == 1


def test_a10_falha_simulada_sem_a_variavel_da_422(passageiro, emissoes):
    resposta = _comprar(passageiro, {"tipo_id": "SIMPLES", "simular_falha_pagamento": True})
    assert resposta.status_code == 422
    assert dados.BILHETES == []
    assert emissoes == []


def test_a10_sem_a_opcao_o_pagamento_e_aprovado(passageiro, monkeypatch):
    monkeypatch.setenv(pagamento.VARIAVEL_FALHA, "1")
    corpo = {"tipo_id": "SIMPLES", "simular_falha_pagamento": False}
    assert _comprar(passageiro, corpo).status_code == 201


# Auditoria e logs (RNF-09, RNF-11, RNF-12)


def test_rf22_auditoria_da_compra_e_da_repeticao(passageiro):
    saida = io.StringIO()
    handler = logging.StreamHandler(saida)
    handler.setFormatter(FormatadorJSON("bilhetes"))
    logger = logging.getLogger("app.main")
    logger.addHandler(handler)
    try:
        pedido = {**passageiro, "X-Correlation-ID": "auditoria-compra-1"}
        bilhete = _comprar(pedido).json()
        _comprar(pedido)
    finally:
        logger.removeHandler(handler)
    linhas = [json.loads(linha) for linha in saida.getvalue().splitlines()]
    auditoria = [linha for linha in linhas if linha.get("acao")]
    assert [(linha["mensagem"], linha["acao"]) for linha in auditoria] == [
        ("bilhete emitido", "emitido"),
        ("compra repetida", "compra_repetida"),
    ]
    for linha in auditoria:
        assert linha["sub"] == SUB_PASSAGEIRO
        assert linha["bilhete_id"] == bilhete["id"]
        assert linha["tipo_bilhete_id"] == "SIMPLES"
        assert linha["correlation_id"] == "auditoria-compra-1"


def test_rf22_sem_auditoria_quando_a_compra_falha(passageiro, staff, caplog):
    cliente.post("/tipos-bilhete/DIARIO/desativar", headers=staff)
    with caplog.at_level(logging.INFO, logger="app.main"):
        _comprar(passageiro, {"tipo_id": "NAO_EXISTE"})
        _comprar(passageiro, {"tipo_id": "DIARIO"})
        _comprar(passageiro, chave=None)
    mensagens = {r.getMessage() for r in caplog.records}
    assert not mensagens & {"bilhete emitido", "compra repetida"}


def test_rf22_token_chave_e_codigo_nunca_vao_para_os_logs(passageiro, caplog):
    token = passageiro["Authorization"].removeprefix("Bearer ")
    with caplog.at_level(logging.DEBUG):
        codigo = _comprar(passageiro).json()["codigo"]
        _comprar(passageiro)
        _comprar(passageiro, {"tipo_id": "DIARIO"})
    texto = "\n".join(str(vars(r)) for r in caplog.records)
    assert caplog.records
    for parte in token.split("."):
        assert parte not in texto
    assert CHAVE not in texto
    assert codigo not in texto


# RF-25: estado na resposta da compra, calculado no momento da resposta (#27)


@pytest.mark.parametrize("tipo_id", ["SIMPLES", "DIARIO", "DEZ_VIAGENS", "MENSAL"])
def test_rf25_compra_de_cada_tipo_devolve_estado_emitido(passageiro, relogio, tipo_id):
    resposta = _comprar(passageiro, {"tipo_id": tipo_id})
    assert resposta.status_code == 201
    assert resposta.json()["estado"] == "emitido"


def test_rf25_repeticao_depois_dos_60_minutos_devolve_simples_expirado(passageiro, relogio):
    primeira = _comprar(passageiro)
    relogio.agora += timedelta(minutes=60)
    repetida = _comprar(passageiro)
    assert repetida.status_code == 200
    assert repetida.json()["id"] == primeira.json()["id"]
    assert repetida.json()["estado"] == "expirado"
    assert dados.BILHETES[0]["estado"] == "emitido"  # a coluna guardada não é a resposta


def test_rf25_repeticao_um_ano_depois_devolve_passe_ainda_emitido(passageiro, relogio):
    _comprar(passageiro, {"tipo_id": "MENSAL"})
    relogio.agora += timedelta(days=365)
    repetida = _comprar(passageiro, {"tipo_id": "MENSAL"})
    assert repetida.status_code == 200
    assert repetida.json()["estado"] == "emitido"


# RF-24: validade na resposta da compra, em hora de Lisboa (#28)


@pytest.mark.parametrize(
    ("tipo_id", "fim"),
    [("SIMPLES", "2026-12-01T10:00:00+00:00"), ("DEZ_VIAGENS", "2026-12-31T09:00:00+00:00")],
)
def test_rf24_compra_com_viagens_devolve_a_validade_em_hora_de_lisboa(
    passageiro, relogio, tipo_id, fim
):
    bilhete = _comprar(passageiro, {"tipo_id": tipo_id}).json()
    assert bilhete["inicio_validade"] == "2026-12-01T09:00:00+00:00"
    assert bilhete["fim_validade"] == fim


def test_rf24_compra_no_verao_devolve_a_validade_com_o_offset_de_verao(passageiro, relogio):
    relogio.agora = datetime(2026, 7, 1, 9, 0, tzinfo=bilhetes.FUSO)
    bilhete = _comprar(passageiro).json()
    assert bilhete["inicio_validade"] == "2026-07-01T09:00:00+01:00"
    assert bilhete["fim_validade"] == "2026-07-01T10:00:00+01:00"


@pytest.mark.parametrize("tipo_id", ["DIARIO", "MENSAL"])
def test_rf24_compra_de_passe_devolve_a_validade_vazia(passageiro, relogio, tipo_id):
    bilhete = _comprar(passageiro, {"tipo_id": tipo_id}).json()
    assert bilhete["inicio_validade"] is None
    assert bilhete["fim_validade"] is None
