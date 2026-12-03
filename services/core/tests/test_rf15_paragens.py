"""RF-15: o staff cria, altera e desativa paragens (RNF-09, RNF-03, A-15).

Em memória (sem DATABASE_URL); a fixture rede_isolada de conftest.py dá a cada teste uma cópia
própria da rede. O PostgreSQL (transação, trincos e o mesmo resultado nos dois modos) está em
tests/integracao/test_integracao_rf15_rf16.py.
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

NOME = "Mercado Municipal"


def _criar(cabecalhos, **corpo):
    return cliente.post("/paragens", json={"id": "P10", "nome": NOME, **corpo}, headers=cabecalhos)


def _alterar(cabecalhos, paragem_id, corpo):
    return cliente.patch(f"/paragens/{paragem_id}", json=corpo, headers=cabecalhos)


def _desativar(cabecalhos, paragem_id):
    return cliente.post(f"/paragens/{paragem_id}/desativar", headers=cabecalhos)


def _eventos():
    return [linha["conteudo"]["dados"] for linha in dados.OUTBOX]


def _paragem(paragem_id):
    return next(p for p in dados.PARAGENS if p["id"] == paragem_id)


def _desativar_linha_em_memoria(linha_id):
    dados.LINHAS = [{**li, "ativa": li["ativa"] and li["id"] != linha_id} for li in dados.LINHAS]


# RNF-09 nas rotas do staff


def _pedidos_do_staff(cabecalhos):
    return [
        _criar(cabecalhos),
        _alterar(cabecalhos, "P01", {"nome": "Outro nome"}),
        _desativar(cabecalhos, "P05"),
    ]


def test_rf15_sem_token_da_401_nas_tres_rotas(emissor):
    for resposta in _pedidos_do_staff({}):
        assert resposta.status_code == 401
        assert resposta.json() == {"detail": "Autenticação necessária"}
    assert len(dados.PARAGENS) == 5
    assert _paragem("P01")["nome"] == "Estação Central"
    assert dados.OUTBOX == []


def test_rf15_token_invalido_da_401_nas_tres_rotas(emissor):
    cabecalhos = {"Authorization": "Bearer abc.def.ghi"}
    assert {r.status_code for r in _pedidos_do_staff(cabecalhos)} == {401}


def test_rf15_passageiro_sem_staff_da_403_nas_tres_rotas(emissor):
    for resposta in _pedidos_do_staff(emissor.cabecalhos(papeis=("passageiro",))):
        assert resposta.status_code == 403
        assert resposta.json() == {"detail": "Sem permissão para esta operação"}
    assert len(dados.PARAGENS) == 5
    assert dados.OUTBOX == []


def test_rf15_autenticacao_vem_antes_da_validacao(emissor):
    assert cliente.post("/paragens", content=b"lixo").status_code == 401
    assert cliente.patch("/paragens/P99", json={}).status_code == 401
    assert cliente.post("/paragens/nao%20valido/desativar").status_code == 401


# Criar


def test_rf15_criar_devolve_201_e_a_paragem_fica_na_rede(staff):
    resposta = _criar(staff, nome=f"  {NOME} ")
    assert resposta.status_code == 201, resposta.text
    assert resposta.json() == {"id": "P10", "nome": NOME, "ativa": True}
    consulta = cliente.get("/paragens/P10")
    assert consulta.status_code == 200
    assert consulta.json() == {"id": "P10", "nome": NOME, "linhas": []}
    assert cliente.get("/paragens/P10/proximas-passagens").json() == []


def test_rf15_criar_gera_um_redealterada(staff):
    assert _criar(staff).status_code == 201
    [linha] = dados.OUTBOX
    assert linha["tipo"] == "RedeAlterada"
    assert _eventos() == [
        {"acao": "paragem_criada", "paragem_id": "P10", "linha_id": None, "campos": ["nome"]}
    ]


def test_rf15_criar_com_id_que_ja_existe_da_409_e_nao_muda_nada(staff):
    resposta = _criar(staff, id="P01")
    assert resposta.status_code == 409
    assert resposta.json() == {"detail": "Já existe uma paragem com esse ID"}
    assert _paragem("P01") == {"id": "P01", "nome": "Estação Central", "ativa": True}
    assert len(dados.PARAGENS) == 5
    assert dados.OUTBOX == []


def test_rf15_criar_com_id_de_uma_paragem_inativa_tambem_da_409(staff):
    _criar(staff)
    _desativar(staff, "P10")
    assert _criar(staff, nome="Outra").status_code == 409
    assert _paragem("P10")["ativa"] is False


@pytest.mark.parametrize(
    ("corpo", "mensagem"),
    [
        ({"id": "P123456789X"}, "id inválido"),
        ({"id": "P 1"}, "id inválido"),
        ({"id": "P/1"}, "id inválido"),
        ({"id": "Pé"}, "id inválido"),
        ({"id": 10}, "id inválido"),
        ({"id": ""}, "id inválido"),
        ({"nome": ""}, "Nome inválido"),
        ({"nome": "   "}, "Nome inválido"),
        ({"nome": "x" * 101}, "Nome inválido"),
        ({"nome": 5}, "Nome inválido"),
        ({"nome": None}, "Faltam campos obrigatórios: nome"),
        ({"id": None}, "Faltam campos obrigatórios: id"),
        ({"ativa": False}, "campos que não são permitidos"),
    ],
)
def test_rf15_criar_com_dados_invalidos_da_422_sem_repetir_o_valor(staff, corpo, mensagem):
    resposta = _criar(staff, **corpo)
    assert resposta.status_code == 422
    assert mensagem in resposta.json()["detail"]
    for valor in corpo.values():
        if isinstance(valor, str) and valor.strip():
            assert valor not in resposta.json()["detail"]
    assert len(dados.PARAGENS) == 5
    assert dados.OUTBOX == []


def test_rf15_criar_com_corpo_que_nao_e_um_objeto_da_422(staff):
    for corpo in (b"lixo", b"[]", b'"P10"'):
        resposta = cliente.post("/paragens", content=corpo, headers=staff)
        assert resposta.status_code == 422
        assert resposta.json() == {"detail": "Corpo do pedido inválido: enviar um objeto JSON"}


def test_rf15_nome_com_100_caracteres_e_aceite(staff):
    assert _criar(staff, nome="x" * 100).status_code == 201


def test_rf15_id_com_10_caracteres_e_aceite(staff):
    resposta = _criar(staff, id="Ab-_012345")
    assert resposta.status_code == 201
    assert cliente.get("/paragens/Ab-_012345").status_code == 200


# Alterar


def test_rf15_alterar_muda_o_nome_em_todas_as_consultas(staff):
    resposta = _alterar(staff, "P02", {"nome": "Praça da Liberdade"})
    assert resposta.status_code == 200, resposta.text
    assert resposta.json() == {"id": "P02", "nome": "Praça da Liberdade", "ativa": True}
    assert cliente.get("/paragens/P02").json()["nome"] == "Praça da Liberdade"
    for linha_id in ("L1", "L2"):
        nomes = {p["id"]: p["nome"] for p in cliente.get(f"/linhas/{linha_id}/paragens").json()}
        assert nomes["P02"] == "Praça da Liberdade"
    viagem = cliente.get("/viagens/L1-U-0700", params={"data": "2099-01-07"}).json()
    assert viagem["passagens"][1]["nome"] == "Praça da Liberdade"
    assert _eventos() == [
        {"acao": "paragem_alterada", "paragem_id": "P02", "linha_id": None, "campos": ["nome"]}
    ]


def test_rf15_alterar_com_o_mesmo_nome_nao_gera_evento(staff):
    resposta = _alterar(staff, "P02", {"nome": " Praça da República "})
    assert resposta.status_code == 200
    assert resposta.json()["nome"] == "Praça da República"
    assert dados.OUTBOX == []


def test_rf15_alterar_paragem_inexistente_ou_id_fora_do_formato_da_404(staff):
    for paragem_id in ("P99", "P123456789X", "P%201"):
        resposta = _alterar(staff, paragem_id, {"nome": "Outro"})
        assert resposta.status_code == 404
        assert resposta.json() == {"detail": "Paragem não encontrada"}
    assert dados.OUTBOX == []


@pytest.mark.parametrize(
    "corpo", [{}, {"nome": ""}, {"nome": None}, {"id": "P09"}, {"nome": "Outro", "ativa": True}]
)
def test_rf15_alterar_com_dados_invalidos_da_422(staff, corpo):
    resposta = _alterar(staff, "P02", corpo)
    assert resposta.status_code == 422
    assert _paragem("P02")["nome"] == "Praça da República"
    assert dados.OUTBOX == []


def test_rf15_alterar_uma_paragem_inativa_nao_a_reativa(staff):
    _criar(staff)
    _desativar(staff, "P10")
    resposta = _alterar(staff, "P10", {"nome": "Mercado Velho"})
    assert resposta.status_code == 200
    assert resposta.json() == {"id": "P10", "nome": "Mercado Velho", "ativa": False}


# Desativar


def test_rf15_desativar_paragem_numa_linha_ativa_da_409_e_nao_muda_nada(staff):
    resposta = _desativar(staff, "P01")
    assert resposta.status_code == 409
    assert "linha ativa" in resposta.json()["detail"]
    assert "perturbação" in resposta.json()["detail"]
    assert _paragem("P01")["ativa"] is True
    assert dados.OUTBOX == []


def test_rf15_desativar_devolve_a_paragem_inativa_e_gera_um_evento(staff):
    _criar(staff)
    dados.OUTBOX.clear()
    resposta = _desativar(staff, "P10")
    assert resposta.status_code == 200
    assert resposta.json() == {"id": "P10", "nome": NOME, "ativa": False}
    assert _eventos() == [
        {"acao": "paragem_desativada", "paragem_id": "P10", "linha_id": None, "campos": ["ativa"]}
    ]


def test_rf15_desativar_de_novo_nao_da_erro_nem_gera_evento(staff):
    _criar(staff)
    _desativar(staff, "P10")
    resposta = _desativar(staff, "P10")
    assert resposta.status_code == 200
    assert resposta.json()["ativa"] is False
    assert [e["acao"] for e in _eventos()] == ["paragem_criada", "paragem_desativada"]


def test_rf15_paragem_so_em_linhas_inativas_desativa_se(staff):
    _desativar_linha_em_memoria("L1")
    assert _desativar(staff, "P01").status_code == 200
    # A P02 também está na L2, que continua ativa
    assert _desativar(staff, "P02").status_code == 409


def test_rf15_paragem_desativada_continua_na_consulta(staff):
    _desativar_linha_em_memoria("L1")
    _desativar(staff, "P03")
    resposta = cliente.get("/paragens/P03")
    assert resposta.status_code == 200
    assert resposta.json() == {"id": "P03", "nome": "Hospital", "linhas": []}


def test_rf15_desativar_inexistente_ou_id_fora_do_formato_da_404(staff):
    for paragem_id in ("P99", "P123456789X"):
        resposta = _desativar(staff, paragem_id)
        assert resposta.status_code == 404
        assert resposta.json() == {"detail": "Paragem não encontrada"}


# Perturbações numa paragem inativa


def _perturbacao(**campos):
    return {
        "tipo": "outro",
        "ambito": "paragem",
        "elemento_id": "P10",
        "descricao": "Abrigo partido",
        "inicio": "2026-12-03T08:00",
        **campos,
    }


def test_rf15_perturbacao_nova_numa_paragem_inativa_da_422(staff, monkeypatch):
    monkeypatch.setattr(dados, "PERTURBACOES", [])
    _criar(staff)
    assert cliente.post("/perturbacoes", json=_perturbacao(), headers=staff).status_code == 201
    _desativar(staff, "P10")
    resposta = cliente.post("/perturbacoes", json=_perturbacao(), headers=staff)
    assert resposta.status_code == 422
    assert resposta.json() == {"detail": "A paragem do âmbito não existe"}
    # A já registada mantém o elemento_id e continua a poder ser encerrada
    assert dados.PERTURBACOES[0]["elemento_id"] == "P10"
    assert cliente.post("/perturbacoes/1/encerrar", headers=staff).status_code == 200


def test_rf15_paragem_inativa_nao_entra_nas_nao_servidas_da_rede_inteira(staff, monkeypatch):
    monkeypatch.setattr(dados, "PERTURBACOES", [])
    _criar(staff)
    _desativar(staff, "P10")
    corpo = _perturbacao(
        tipo="desvio", ambito="periodo", elemento_id=None, paragens_nao_servidas=["P10"]
    )
    resposta = cliente.post("/perturbacoes", json=corpo, headers=staff)
    assert resposta.status_code == 422
    assert resposta.json() == {"detail": "As paragens não servidas têm de ser paragens existentes"}


# Auditoria e logs (RNF-09, RNF-10, RNF-12)


def test_rf15_auditoria_com_sub_acao_id_e_correlation_id(staff):
    linhas = io.StringIO()
    handler = logging.StreamHandler(linhas)
    handler.setFormatter(FormatadorJSON("core"))
    logger = logging.getLogger("app.main")
    logger.addHandler(handler)
    try:
        pedido = {**staff, "X-Correlation-ID": "auditoria-rf15"}
        _criar(pedido)
        _alterar(pedido, "P10", {"nome": "Mercado Velho"})
        _desativar(pedido, "P10")
        _desativar(pedido, "P10")
    finally:
        logger.removeHandler(handler)
    auditoria = [
        registo
        for registo in map(json.loads, linhas.getvalue().splitlines())
        if registo["mensagem"].startswith("paragem ")
    ]
    assert [(a["mensagem"], a["acao"], a["sem_alteracao"]) for a in auditoria] == [
        ("paragem criada", "paragem_criada", False),
        ("paragem alterada", "paragem_alterada", False),
        ("paragem desativada", "paragem_desativada", False),
        ("paragem desativada", "paragem_desativada", True),
    ]
    assert {a["sub"] for a in auditoria} == {SUB_STAFF}
    assert {a["paragem_id"] for a in auditoria} == {"P10"}
    assert {a["correlation_id"] for a in auditoria} == {"auditoria-rf15"}
    assert NOME not in linhas.getvalue()
    assert "Mercado Velho" not in linhas.getvalue()


def test_rf15_token_nunca_vai_para_os_logs(staff, caplog):
    token = staff["Authorization"].removeprefix("Bearer ")
    with caplog.at_level(logging.DEBUG):
        _criar(staff)
        _desativar(staff, "P10")
    texto = "\n".join(str(vars(r)) for r in caplog.records)
    assert caplog.records
    for parte in token.split("."):
        assert parte not in texto
