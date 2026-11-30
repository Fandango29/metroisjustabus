"""RF-24: o passageiro consulta os seus bilhetes (GET /bilhetes/meus e GET /bilhetes/{id}).

Em memória (sem DATABASE_URL), com o relógio fixo (fixture relogio). As compras passam pela API
(POST /bilhetes); os estados que só a validação (RF-34, onda 2) produz são preparados em
dados.BILHETES, como a validação deixará o bilhete. O mesmo contra um PostgreSQL real está em
tests/integracao/test_integracao_rf24.py.
"""

import copy
import io
import json
import logging
import time
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app import bilhetes, dados
from app.main import app
from app.observabilidade import FormatadorJSON
from tests.conftest import SUB_PASSAGEIRO

cliente = TestClient(app)

SUB_OUTRO = "7c1e2a90-0000-4000-8000-0000000outro"
CAMPOS = {
    "id",
    "codigo",
    "tipo_id",
    "tipo_nome",
    "estado",
    "viagens_restantes",
    "inicio_validade",
    "fim_validade",
    "preco_pago_centimos",
}
NAO_ENCONTRADO = {"detail": "Bilhete não encontrado"}


@pytest.fixture(autouse=True)
def sem_base_de_dados(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)


@pytest.fixture
def outro(emissor):
    """Cabeçalhos de outro passageiro (outro sub)."""
    return emissor.cabecalhos(papeis=("passageiro",), sub=SUB_OUTRO)


def _comprar(cabecalhos, tipo_id="SIMPLES"):
    chave = f"chave-{len(dados.BILHETES)}"
    resposta = cliente.post(
        "/bilhetes", json={"tipo_id": tipo_id}, headers={**cabecalhos, "Idempotency-Key": chave}
    )
    assert resposta.status_code == 201, resposta.text
    return resposta.json()


def _meus(cabecalhos):
    resposta = cliente.get("/bilhetes/meus", headers=cabecalhos)
    assert resposta.status_code == 200, resposta.text
    return resposta.json()


def _alterar_guardado(bilhete_id, **campos):
    """Prepara o bilhete guardado como a validação (RF-34) o deixará."""
    dados.BILHETES = [
        {**b, **campos} if b["id"] == bilhete_id else b for b in dados.BILHETES
    ]


# Lista


def test_rf24_sem_bilhetes_devolve_lista_vazia(passageiro):
    assert _meus(passageiro) == []


def test_rf24_lista_com_os_campos_pedidos_e_sem_dados_internos(passageiro, relogio):
    comprado = _comprar(passageiro, "DEZ_VIAGENS")
    (bilhete,) = _meus(passageiro)
    assert set(bilhete) == CAMPOS
    assert bilhete == {
        "id": comprado["id"],
        "codigo": comprado["codigo"],
        "tipo_id": "DEZ_VIAGENS",
        "tipo_nome": "Cartão de 10 viagens",
        "estado": "emitido",
        "viagens_restantes": 10,
        "inicio_validade": "2026-12-01T09:00:00+00:00",
        "fim_validade": "2026-12-31T09:00:00+00:00",
        "preco_pago_centimos": 1200,
    }


def test_rf24_resposta_nao_traz_o_passageiro_id_nem_a_chave(passageiro, relogio):
    _comprar(passageiro)
    resposta = cliente.get("/bilhetes/meus", headers=passageiro)
    guardado = dados.BILHETES[0]
    for texto in (SUB_PASSAGEIRO, guardado["chave_idempotencia"]):
        assert texto not in resposta.text
    detalhe = cliente.get(f"/bilhetes/{guardado['id']}", headers=passageiro)
    for texto in (SUB_PASSAGEIRO, guardado["chave_idempotencia"]):
        assert texto not in detalhe.text


def test_rf24_estados_diferentes_calculados_no_momento(passageiro, relogio):
    expirado = _comprar(passageiro)  # SIMPLES às 09:00: expira às 10:00
    relogio.agora += timedelta(hours=2)
    emitido = _comprar(passageiro, "DEZ_VIAGENS")
    ativo = _comprar(passageiro, "DEZ_VIAGENS")
    esgotado = _comprar(passageiro)
    passe = _comprar(passageiro, "MENSAL")
    _alterar_guardado(ativo["id"], primeira_validacao_em=relogio.agora, viagens_restantes=9)
    _alterar_guardado(esgotado["id"], primeira_validacao_em=relogio.agora, viagens_restantes=0)
    estados = {b["id"]: (b["estado"], b["viagens_restantes"]) for b in _meus(passageiro)}
    assert estados == {
        expirado["id"]: ("expirado", 1),
        emitido["id"]: ("emitido", 10),
        ativo["id"]: ("ativo", 9),
        esgotado["id"]: ("esgotado", 0),
        passe["id"]: ("emitido", None),
    }


def test_rf24_passe_por_validar_tem_validade_vazia_e_validado_tem_validade(passageiro, relogio):
    passe = _comprar(passageiro, "DIARIO")
    (lido,) = _meus(passageiro)
    assert (lido["inicio_validade"], lido["fim_validade"]) == (None, None)
    inicio = relogio.agora
    _alterar_guardado(
        passe["id"],
        primeira_validacao_em=inicio,
        inicio_validade=inicio,
        fim_validade=bilhetes.fim_da_validade("minutos", 1440, inicio),
    )
    (lido,) = _meus(passageiro)
    assert lido["estado"] == "ativo"
    assert lido["inicio_validade"] == "2026-12-01T09:00:00+00:00"
    assert lido["fim_validade"] == "2026-12-02T09:00:00+00:00"


def test_rf24_validade_em_hora_de_verao_de_lisboa(passageiro, relogio):
    relogio.agora = datetime(2026, 7, 1, 9, 0, tzinfo=bilhetes.FUSO)
    _comprar(passageiro)
    (lido,) = _meus(passageiro)
    assert lido["inicio_validade"] == "2026-07-01T09:00:00+01:00"
    assert lido["fim_validade"] == "2026-07-01T10:00:00+01:00"


def test_rf24_lista_do_mais_recente_para_o_mais_antigo(passageiro, relogio):
    primeiro = _comprar(passageiro)
    relogio.agora += timedelta(minutes=5)
    segundo = _comprar(passageiro, "MENSAL")
    relogio.agora += timedelta(minutes=5)
    terceiro = _comprar(passageiro, "DIARIO")
    terceiro_bis = _comprar(passageiro, "DIARIO")  # mesmo instante: desempata o id
    ids = [b["id"] for b in _meus(passageiro)]
    assert ids == [terceiro_bis["id"], terceiro["id"], segundo["id"], primeiro["id"]]


def test_rf24_preco_pago_e_o_da_compra_depois_de_mudar_o_preco(passageiro, staff, relogio):
    _comprar(passageiro)
    alterado = cliente.patch("/tipos-bilhete/SIMPLES", json={"preco_centimos": 200}, headers=staff)
    assert alterado.status_code == 200
    assert _meus(passageiro)[0]["preco_pago_centimos"] == 150


def test_rf24_tipo_desativado_continua_na_lista(passageiro, staff, relogio):
    comprado = _comprar(passageiro, "DIARIO")
    assert cliente.post("/tipos-bilhete/DIARIO/desativar", headers=staff).status_code == 200
    assert [b["id"] for b in _meus(passageiro)] == [comprado["id"]]


def test_rf24_expirado_aparece_como_expirado_sem_escrever(passageiro, relogio):
    comprado = _comprar(passageiro)
    antes = copy.deepcopy(dados.BILHETES)
    relogio.agora += timedelta(minutes=60)  # o fim é exclusivo
    assert _meus(passageiro)[0]["estado"] == "expirado"
    detalhe = cliente.get(f"/bilhetes/{comprado['id']}", headers=passageiro).json()
    assert detalhe["estado"] == "expirado"
    assert dados.BILHETES == antes
    assert dados.BILHETES[0]["estado"] == "emitido"  # a coluna guardada não muda


# Isolamento entre passageiros


def test_rf24_passageiro_so_ve_os_seus_bilhetes(passageiro, outro, relogio):
    meu = _comprar(passageiro)
    dele = _comprar(outro, "MENSAL")
    assert [b["id"] for b in _meus(passageiro)] == [meu["id"]]
    assert [b["id"] for b in _meus(outro)] == [dele["id"]]


def test_rf24_bilhete_de_outro_passageiro_da_404_como_o_inexistente(passageiro, outro, relogio):
    dele = _comprar(outro)
    resposta = cliente.get(f"/bilhetes/{dele['id']}", headers=passageiro)
    inexistente = cliente.get("/bilhetes/999", headers=passageiro)
    assert (resposta.status_code, resposta.json()) == (404, NAO_ENCONTRADO)
    assert (inexistente.status_code, inexistente.json()) == (404, NAO_ENCONTRADO)
    assert dele["codigo"] not in resposta.text


def test_rf24_parametro_de_passageiro_na_query_e_ignorado(passageiro, outro, relogio):
    _comprar(outro)
    resposta = cliente.get(
        "/bilhetes/meus", params={"passageiro_id": SUB_OUTRO}, headers=passageiro
    )
    assert resposta.json() == []


# Detalhe


def test_rf24_detalhe_do_proprio_bilhete(passageiro, relogio):
    _comprar(passageiro)
    comprado = _comprar(passageiro, "MENSAL")
    resposta = cliente.get(f"/bilhetes/{comprado['id']}", headers=passageiro)
    assert resposta.status_code == 200
    assert resposta.json() == {
        "id": comprado["id"],
        "codigo": comprado["codigo"],
        "tipo_id": "MENSAL",
        "tipo_nome": "Passe mensal",
        "estado": "emitido",
        "viagens_restantes": None,
        "inicio_validade": None,
        "fim_validade": None,
        "preco_pago_centimos": 4000,
    }


def test_rf24_detalhe_igual_ao_item_da_lista(passageiro, relogio):
    comprado = _comprar(passageiro, "DEZ_VIAGENS")
    detalhe = cliente.get(f"/bilhetes/{comprado['id']}", headers=passageiro).json()
    assert detalhe == _meus(passageiro)[0]


@pytest.mark.parametrize(
    "texto", ["abc", "0", "-1", "1.5", "99999999999", "2147483648", "٣", "1e3", "%20"]
)
def test_rf24_id_invalido_da_404_sem_repetir_o_valor(passageiro, relogio, texto):
    _comprar(passageiro)
    resposta = cliente.get(f"/bilhetes/{texto}", headers=passageiro)
    assert resposta.status_code == 404
    assert resposta.json() == NAO_ENCONTRADO


def test_rf24_maior_id_possivel_e_aceite_e_nao_encontrado(passageiro):
    resposta = cliente.get("/bilhetes/2147483647", headers=passageiro)
    assert (resposta.status_code, resposta.json()) == (404, NAO_ENCONTRADO)


# RNF-09: autenticação e papéis

ROTAS = ["/bilhetes/meus", "/bilhetes/1"]


@pytest.mark.parametrize("rota", ROTAS)
def test_rf24_sem_token_da_401(jwks, rota):
    assert cliente.get(rota).status_code == 401


@pytest.mark.parametrize("rota", ROTAS)
def test_rf24_token_expirado_da_401(emissor, rota):
    agora = int(time.time())
    cabecalhos = emissor.cabecalhos(papeis=("passageiro",), iat=agora - 600, exp=agora - 120)
    assert cliente.get(rota, headers=cabecalhos).status_code == 401


@pytest.mark.parametrize("rota", ROTAS)
@pytest.mark.parametrize("papeis", [("staff",), ("administrador",), ()])
def test_rf24_sem_o_papel_passageiro_da_403(emissor, rota, papeis):
    resposta = cliente.get(rota, headers=emissor.cabecalhos(papeis=papeis))
    assert resposta.status_code == 403


def test_rf24_sem_token_e_id_invalido_da_401(jwks):
    assert cliente.get("/bilhetes/abc").status_code == 401


# Logs (RNF-10, RNF-12)


def _linhas_de_log(funcao):
    saida = io.StringIO()
    handler = logging.StreamHandler(saida)
    handler.setFormatter(FormatadorJSON("bilhetes"))
    logger = logging.getLogger("app.main")
    logger.addHandler(handler)
    try:
        funcao()
    finally:
        logger.removeHandler(handler)
    return [json.loads(linha) for linha in saida.getvalue().splitlines()]


def test_rf24_log_da_consulta_so_com_o_sub_e_a_contagem(passageiro, relogio):
    comprados = [_comprar(passageiro), _comprar(passageiro, "MENSAL")]

    def consultar():
        _meus(passageiro)
        cliente.get(f"/bilhetes/{comprados[0]['id']}", headers=passageiro)
        cliente.get("/bilhetes/999", headers=passageiro)

    obrigatorios = {"timestamp", "nivel", "servico", "logger", "mensagem", "correlation_id"}
    extras = [
        {campo: valor for campo, valor in linha.items() if campo not in obrigatorios}
        for linha in _linhas_de_log(consultar)
        if linha["mensagem"] == "bilhetes consultados"
    ]
    assert extras == [
        {"sub": SUB_PASSAGEIRO, "contagem": 2},
        {"sub": SUB_PASSAGEIRO, "contagem": 1},
    ]


def test_rf24_codigo_e_token_nunca_vao_para_os_logs(passageiro, relogio, caplog):
    comprado = _comprar(passageiro)
    token = passageiro["Authorization"].removeprefix("Bearer ")
    with caplog.at_level(logging.DEBUG):
        _meus(passageiro)
        cliente.get(f"/bilhetes/{comprado['id']}", headers=passageiro)
    texto = "\n".join(str(vars(r)) for r in caplog.records)
    assert caplog.records
    assert comprado["codigo"] not in texto
    for parte in token.split("."):
        assert parte not in texto
