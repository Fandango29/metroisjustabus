"""RF-16: o staff cria linhas com a sequência das paragens, muda o nome, desativa e substitui a
sequência (RNF-09, RNF-03, A-15).

Em memória (sem DATABASE_URL); a fixture rede_isolada de conftest.py dá a cada teste uma cópia
própria da rede. O PostgreSQL está em tests/integracao/test_integracao_rf15_rf16.py.
"""

import io
import json
import logging

import pytest
from fastapi.testclient import TestClient

from app import dados
from app.main import app
from app.observabilidade import FormatadorJSON
from tests.tokens import SUB_STAFF

cliente = TestClient(app)

NOME = "Circular do Centro"
# Quarta-feira longínqua, sem exceção no calendário
QUARTA = "2099-01-07"


def _corpo(**campos):
    return {"id": "L9", "nome": NOME, "paragens": ["P01", "P04", "P05"], **campos}


def _criar(cabecalhos, **campos):
    return cliente.post("/linhas", json=_corpo(**campos), headers=cabecalhos)


def _criada(cabecalhos, **campos):
    resposta = _criar(cabecalhos, **campos)
    assert resposta.status_code == 201, resposta.text
    return resposta.json()


def _alterar(cabecalhos, linha_id, corpo):
    return cliente.patch(f"/linhas/{linha_id}", json=corpo, headers=cabecalhos)


def _desativar(cabecalhos, linha_id):
    return cliente.post(f"/linhas/{linha_id}/desativar", headers=cabecalhos)


def _sequencia(cabecalhos, linha_id, paragens):
    return cliente.put(
        f"/linhas/{linha_id}/paragens", json={"paragens": paragens}, headers=cabecalhos
    )


def _eventos():
    return [linha["conteudo"]["dados"] for linha in dados.OUTBOX]


def _ids_da_sequencia(linha_id):
    return [p["id"] for p in cliente.get(f"/linhas/{linha_id}/paragens").json()]


def _evento(acao, linha_id, *campos):
    return {"acao": acao, "paragem_id": None, "linha_id": linha_id, "campos": list(campos)}


# RNF-09 nas rotas do staff


def _pedidos_do_staff(cabecalhos):
    return [
        _criar(cabecalhos),
        _alterar(cabecalhos, "L1", {"nome": "Outro nome"}),
        _desativar(cabecalhos, "L2"),
        _sequencia(cabecalhos, "L1", ["P01", "P03"]),
    ]


def test_rf16_sem_token_da_401_nas_quatro_rotas(emissor):
    for resposta in _pedidos_do_staff({}):
        assert resposta.status_code == 401
        assert resposta.json() == {"detail": "Autenticação necessária"}
    assert [li["id"] for li in dados.LINHAS] == ["L1", "L2"]
    assert all(li["ativa"] for li in dados.LINHAS)
    assert dados.OUTBOX == []


def test_rf16_token_invalido_da_401_nas_quatro_rotas(emissor):
    cabecalhos = {"Authorization": "Bearer abc.def.ghi"}
    assert {r.status_code for r in _pedidos_do_staff(cabecalhos)} == {401}


def test_rf16_passageiro_sem_staff_da_403_nas_quatro_rotas(emissor):
    for resposta in _pedidos_do_staff(emissor.cabecalhos(papeis=("passageiro",))):
        assert resposta.status_code == 403
        assert resposta.json() == {"detail": "Sem permissão para esta operação"}
    assert [li["nome"] for li in dados.LINHAS] == [
        "Estação Central - Hospital",
        "Universidade - Praia",
    ]
    assert dados.OUTBOX == []


def test_rf16_autenticacao_vem_antes_da_validacao(emissor):
    assert cliente.post("/linhas", content=b"lixo").status_code == 401
    assert cliente.put("/linhas/L99/paragens", json={}).status_code == 401


# Criar


def test_rf16_criar_devolve_201_com_a_sequencia_pela_ordem_pedida(staff):
    resposta = _criar(staff, nome=f" {NOME} ")
    assert resposta.status_code == 201, resposta.text
    assert resposta.json() == {
        "id": "L9",
        "nome": NOME,
        "ativa": True,
        "paragens": [
            {"id": "P01", "nome": "Estação Central", "ordem": 1},
            {"id": "P04", "nome": "Universidade", "ordem": 2},
            {"id": "P05", "nome": "Praia", "ordem": 3},
        ],
    }
    assert {"id": "L9", "nome": NOME} in cliente.get("/linhas").json()
    assert cliente.get("/linhas/L9/paragens").json() == resposta.json()["paragens"]
    assert {"id": "L9", "nome": NOME} in cliente.get("/paragens/P04").json()["linhas"]
    horario = cliente.get("/linhas/L9/horario", params={"data": QUARTA}).json()
    assert horario["viagens"] == []


def test_rf16_criar_gera_um_redealterada(staff):
    _criada(staff)
    [linha] = dados.OUTBOX
    assert linha["tipo"] == "RedeAlterada"
    assert _eventos() == [_evento("linha_criada", "L9", "nome", "paragens")]


def test_rf16_criar_com_id_que_ja_existe_da_409_e_nao_muda_nada(staff):
    resposta = _criar(staff, id="L1")
    assert resposta.status_code == 409
    assert resposta.json() == {"detail": "Já existe uma linha com esse ID"}
    assert _ids_da_sequencia("L1") == ["P01", "P02", "P03"]
    assert dados.LINHAS[0]["nome"] == "Estação Central - Hospital"
    assert dados.OUTBOX == []


@pytest.mark.parametrize(
    ("paragens", "mensagem"),
    [
        (["P01"], "de 2 a 100 IDs"),
        ([], "de 2 a 100 IDs"),
        (["P01", "P02", "P01"], "não pode repetir-se"),
        (["P01", "P01"], "não pode repetir-se"),
        (["P01", "P 2"], "de 2 a 100 IDs"),
        (["P01", 2], "de 2 a 100 IDs"),
        ("P01,P02", "de 2 a 100 IDs"),
        ([f"P{n}" for n in range(101)], "de 2 a 100 IDs"),
        (["P01", "P99"], "têm de existir e estar ativas"),
    ],
)
def test_rf16_criar_com_sequencia_invalida_da_422_e_nao_escreve(staff, paragens, mensagem):
    resposta = _criar(staff, paragens=paragens)
    assert resposta.status_code == 422
    assert mensagem in resposta.json()["detail"]
    assert "P99" not in resposta.json()["detail"]
    assert [li["id"] for li in dados.LINHAS] == ["L1", "L2"]
    assert "L9" not in dados.PARAGENS_POR_LINHA
    assert dados.OUTBOX == []


def test_rf16_criar_com_paragem_inativa_da_422(staff):
    cliente.post("/paragens", json={"id": "P10", "nome": "Mercado"}, headers=staff)
    cliente.post("/paragens/P10/desativar", headers=staff)
    resposta = _criar(staff, paragens=["P01", "P10"])
    assert resposta.status_code == 422
    assert resposta.json() == {"detail": "As paragens da sequência têm de existir e estar ativas"}


@pytest.mark.parametrize(
    ("campos", "mensagem"),
    [
        ({"id": "L123456789X"}, "id inválido"),
        ({"id": "L 9"}, "id inválido"),
        ({"nome": ""}, "Nome inválido"),
        ({"nome": "x" * 101}, "Nome inválido"),
        ({"paragens": None}, "Faltam campos obrigatórios: paragens"),
        ({"ativa": True}, "campos que não são permitidos"),
    ],
)
def test_rf16_criar_com_dados_invalidos_da_422(staff, campos, mensagem):
    resposta = _criar(staff, **campos)
    assert resposta.status_code == 422
    assert mensagem in resposta.json()["detail"]
    assert dados.OUTBOX == []


def test_rf16_sequencia_com_100_paragens_e_aceite(staff):
    for numero in range(100):
        cliente.post("/paragens", json={"id": f"Q{numero}", "nome": "Q"}, headers=staff)
    resposta = _criar(staff, paragens=[f"Q{numero}" for numero in range(100)])
    assert resposta.status_code == 201
    assert [p["ordem"] for p in resposta.json()["paragens"]] == list(range(1, 101))


# Alterar o nome


def test_rf16_alterar_muda_o_nome_e_gera_um_evento(staff):
    resposta = _alterar(staff, "L2", {"nome": "Universidade - Praia Norte"})
    assert resposta.status_code == 200, resposta.text
    linha = resposta.json()
    assert linha["nome"] == "Universidade - Praia Norte"
    assert (linha["id"], linha["ativa"]) == ("L2", True)
    assert [p["id"] for p in linha["paragens"]] == ["P04", "P02", "P05"]
    assert {"id": "L2", "nome": "Universidade - Praia Norte"} in cliente.get("/linhas").json()
    assert _eventos() == [_evento("linha_alterada", "L2", "nome")]


def test_rf16_alterar_com_o_mesmo_nome_nao_gera_evento(staff):
    resposta = _alterar(staff, "L1", {"nome": "Estação Central - Hospital"})
    assert resposta.status_code == 200
    assert dados.OUTBOX == []


def test_rf16_alterar_linha_inexistente_ou_id_fora_do_formato_da_404(staff):
    for linha_id in ("L99", "L123456789X"):
        assert _alterar(staff, linha_id, {"nome": "X"}).status_code == 404
        assert _desativar(staff, linha_id).status_code == 404
        resposta = _sequencia(staff, linha_id, ["P01", "P02"])
        assert resposta.status_code == 404
        assert resposta.json() == {"detail": "Linha não encontrada"}
    assert dados.OUTBOX == []


@pytest.mark.parametrize("corpo", [{}, {"nome": ""}, {"nome": "X", "paragens": ["P01", "P02"]}])
def test_rf16_alterar_com_dados_invalidos_da_422(staff, corpo):
    assert _alterar(staff, "L1", corpo).status_code == 422
    assert dados.OUTBOX == []


# Desativar


def test_rf16_desativar_tira_a_linha_das_consultas_e_gera_um_evento(staff):
    resposta = _desativar(staff, "L2")
    assert resposta.status_code == 200
    assert resposta.json()["ativa"] is False
    assert cliente.get("/linhas/L2/horario", params={"data": QUARTA}).status_code == 404
    assert cliente.get("/viagens/L2-U-1830", params={"data": QUARTA}).status_code == 404
    assert cliente.get("/paragens/P04").json()["linhas"] == []
    assert _eventos() == [_evento("linha_desativada", "L2", "ativa")]
    # As viagens ficam guardadas, só deixam de aparecer
    assert any(v["linha_id"] == "L2" and v["ativa"] for v in dados.VIAGENS)


def test_rf16_desativar_de_novo_nao_da_erro_nem_gera_evento(staff):
    _desativar(staff, "L2")
    resposta = _desativar(staff, "L2")
    assert resposta.status_code == 200
    assert resposta.json()["ativa"] is False
    assert len(dados.OUTBOX) == 1


def test_rf16_alterar_uma_linha_inativa_nao_a_reativa(staff):
    _desativar(staff, "L2")
    resposta = _alterar(staff, "L2", {"nome": "Antiga L2"})
    assert resposta.status_code == 200
    assert resposta.json()["ativa"] is False


def test_rf15_rf16_desativar_a_linha_liberta_as_paragens_so_dela(staff):
    assert cliente.post("/paragens/P03/desativar", headers=staff).status_code == 409
    _desativar(staff, "L1")
    assert cliente.post("/paragens/P03/desativar", headers=staff).status_code == 200


# Substituir a sequência


def test_rf16_substituir_a_sequencia_de_uma_linha_sem_viagens(staff):
    _criada(staff)
    resposta = _sequencia(staff, "L9", ["P05", "P02", "P03", "P04"])
    assert resposta.status_code == 200, resposta.text
    assert resposta.json()["paragens"] == [
        {"id": "P05", "nome": "Praia", "ordem": 1},
        {"id": "P02", "nome": "Praça da República", "ordem": 2},
        {"id": "P03", "nome": "Hospital", "ordem": 3},
        {"id": "P04", "nome": "Universidade", "ordem": 4},
    ]
    assert _ids_da_sequencia("L9") == ["P05", "P02", "P03", "P04"]
    # A P01 saiu da L9, mas continua na L1
    assert {li["id"] for li in cliente.get("/paragens/P01").json()["linhas"]} == {"L1"}
    assert _eventos()[1:] == [_evento("sequencia_alterada", "L9", "paragens")]


def test_rf16_a_mesma_sequencia_nao_gera_evento(staff):
    _criada(staff)
    resposta = _sequencia(staff, "L9", ["P01", "P04", "P05"])
    assert resposta.status_code == 200
    assert [e["acao"] for e in _eventos()] == ["linha_criada"]


def test_rf16_sequencia_de_uma_linha_com_viagens_da_409_e_nao_muda_nada(staff):
    resposta = _sequencia(staff, "L1", ["P01", "P03"])
    assert resposta.status_code == 409
    assert "linha nova" in resposta.json()["detail"]
    assert _ids_da_sequencia("L1") == ["P01", "P02", "P03"]
    assert dados.OUTBOX == []


def test_rf16_sequencia_de_uma_linha_so_com_viagens_inativas_tambem_da_409(staff):
    dados.VIAGENS = [{**v, "ativa": v["linha_id"] != "L2"} for v in dados.VIAGENS]
    _desativar(staff, "L2")
    assert _sequencia(staff, "L2", ["P04", "P05"]).status_code == 409
    assert _ids_da_sequencia("L2") == ["P04", "P02", "P05"]


@pytest.mark.parametrize(
    "corpo",
    [
        {"paragens": ["P01"]},
        {"paragens": ["P01", "P02", "P01"]},
        {"paragens": ["P01", "P99"]},
        {"paragens": None},
        {"paragens": ["P01", "P02"], "nome": "X"},
        {},
    ],
)
def test_rf16_sequencia_invalida_da_422_e_nao_muda_nada(staff, corpo):
    _criada(staff)
    resposta = cliente.put("/linhas/L9/paragens", json=corpo, headers=staff)
    assert resposta.status_code == 422
    assert _ids_da_sequencia("L9") == ["P01", "P04", "P05"]
    assert len(dados.OUTBOX) == 1


def test_rf16_sequencia_com_paragem_inativa_da_422(staff):
    _criada(staff)
    cliente.post("/paragens", json={"id": "P10", "nome": "Mercado"}, headers=staff)
    cliente.post("/paragens/P10/desativar", headers=staff)
    resposta = _sequencia(staff, "L9", ["P01", "P10"])
    assert resposta.status_code == 422
    assert _ids_da_sequencia("L9") == ["P01", "P04", "P05"]


# Auditoria e logs (RNF-09, RNF-10, RNF-12)


def test_rf16_auditoria_com_sub_acao_id_e_correlation_id(staff):
    linhas = io.StringIO()
    handler = logging.StreamHandler(linhas)
    handler.setFormatter(FormatadorJSON("core"))
    logger = logging.getLogger("app.main")
    logger.addHandler(handler)
    try:
        pedido = {**staff, "X-Correlation-ID": "auditoria-rf16"}
        _criar(pedido)
        _alterar(pedido, "L9", {"nome": "Circular Nova"})
        _sequencia(pedido, "L9", ["P02", "P03"])
        _sequencia(pedido, "L9", ["P02", "P03"])
        _desativar(pedido, "L9")
    finally:
        logger.removeHandler(handler)
    auditoria = [
        registo
        for registo in map(json.loads, linhas.getvalue().splitlines())
        if registo.get("acao")
        in {"linha_criada", "linha_alterada", "linha_desativada", "sequencia_alterada"}
    ]
    assert [(a["mensagem"], a["sem_alteracao"]) for a in auditoria] == [
        ("linha criada", False),
        ("linha alterada", False),
        ("sequencia alterada", False),
        ("sequencia alterada", True),
        ("linha desativada", False),
    ]
    assert {a["sub"] for a in auditoria} == {SUB_STAFF}
    assert {a["linha_id"] for a in auditoria} == {"L9"}
    assert {a["correlation_id"] for a in auditoria} == {"auditoria-rf16"}
    assert NOME not in linhas.getvalue()
    assert "Circular Nova" not in linhas.getvalue()
