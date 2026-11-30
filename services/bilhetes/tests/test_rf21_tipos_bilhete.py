"""RF-21: o staff cria, altera e desativa tipos de bilhete (RNF-09, A-01, A-15).

Em memória (sem DATABASE_URL): cada teste começa com os 4 tipos do A-01 numa lista própria
(fixture tipos_isolados do conftest). A escrita no PostgreSQL é testada em
test_rf21_repositorio.py (ligação falsa) e em tests/integracao (base real).
"""

import io
import json
import logging

import pytest
from fastapi.testclient import TestClient

from app import dados
from app.main import app
from app.observabilidade import FormatadorJSON
from tests.tokens import SEM, SUB_STAFF

cliente = TestClient(app)

NOME = "Bilhete noturno muito particular"
CONDICOES = "Condições só deste teste, para procurar nos logs"
IDS_A01 = ["SIMPLES", "DIARIO", "DEZ_VIAGENS", "MENSAL"]


@pytest.fixture(autouse=True)
def sem_base_de_dados(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)


def _corpo(**campos):
    corpo = {
        "id": "NOTURNO",
        "nome": NOME,
        "preco_centimos": 200,
        "validade_tipo": "minutos",
        "validade_minutos": 90,
        "viagens": 2,
        "condicoes": CONDICOES,
        **campos,
    }
    return {nome: valor for nome, valor in corpo.items() if valor is not SEM}


def _criar(cabecalhos, **campos):
    return cliente.post("/tipos-bilhete", json=_corpo(**campos), headers=cabecalhos)


def _criado(cabecalhos, **campos):
    resposta = _criar(cabecalhos, **campos)
    assert resposta.status_code == 201, resposta.text
    return resposta.json()


def _alterar(cabecalhos, tipo_id, corpo):
    return cliente.patch(f"/tipos-bilhete/{tipo_id}", json=corpo, headers=cabecalhos)


def _desativar(cabecalhos, tipo_id):
    return cliente.post(f"/tipos-bilhete/{tipo_id}/desativar", headers=cabecalhos)


def _publicos():
    return {tipo["id"]: tipo for tipo in cliente.get("/tipos-bilhete").json()}


def _ids_guardados():
    return [tipo["id"] for tipo in dados.TIPOS_BILHETE]


def _estado_guardado():
    return [dict(tipo) for tipo in dados.TIPOS_BILHETE]


# RNF-09 nas rotas do staff


def _pedidos_do_staff(cabecalhos):
    return [
        cliente.post("/tipos-bilhete", json=_corpo(), headers=cabecalhos),
        cliente.patch("/tipos-bilhete/SIMPLES", json={"preco_centimos": 999}, headers=cabecalhos),
        cliente.post("/tipos-bilhete/SIMPLES/desativar", headers=cabecalhos),
    ]


def test_rf21_sem_token_da_401_nas_tres_rotas(emissor):
    antes = _estado_guardado()
    for resposta in _pedidos_do_staff({}):
        assert resposta.status_code == 401
        assert resposta.json() == {"detail": "Autenticação necessária"}
        assert resposta.headers["www-authenticate"] == "Bearer"
    assert _estado_guardado() == antes


def test_rf21_token_invalido_da_401_nas_tres_rotas(emissor):
    antes = _estado_guardado()
    cabecalhos = {"Authorization": "Bearer abc.def.ghi"}
    assert {r.status_code for r in _pedidos_do_staff(cabecalhos)} == {401}
    assert _estado_guardado() == antes


def test_rf21_passageiro_sem_staff_da_403_nas_tres_rotas(emissor):
    antes = _estado_guardado()
    cabecalhos = emissor.cabecalhos(papeis=("passageiro",))
    for resposta in _pedidos_do_staff(cabecalhos):
        assert resposta.status_code == 403
        assert resposta.json() == {"detail": "Sem permissão para esta operação"}
    assert _estado_guardado() == antes


def test_rf21_administrador_sem_staff_da_403_nas_tres_rotas(emissor):
    # O administrador gere as contas de staff (A-18); o papel não inclui o staff
    cabecalhos = emissor.cabecalhos(papeis=("passageiro", "administrador"))
    assert {r.status_code for r in _pedidos_do_staff(cabecalhos)} == {403}
    assert "NOTURNO" not in _ids_guardados()


def test_rf21_com_staff_funciona_nas_tres_rotas(staff):
    assert [r.status_code for r in _pedidos_do_staff(staff)] == [201, 200, 200]


def test_rf21_autenticacao_vem_antes_da_validacao(emissor):
    assert cliente.post("/tipos-bilhete", content=b"lixo").status_code == 401
    assert cliente.patch("/tipos-bilhete/x y", json={}).status_code == 401
    assert cliente.post("/tipos-bilhete/NAO_EXISTE/desativar").status_code == 401


def test_rf21_sem_configuracao_do_keycloak_da_503(staff, monkeypatch):
    monkeypatch.delenv("KEYCLOAK_ISSUER")
    assert _criar(staff).status_code == 503
    assert "NOTURNO" not in _ids_guardados()


# Criar


def test_rf21_criar_devolve_201_com_o_tipo_ativo(staff):
    resposta = _criar(staff)
    assert resposta.status_code == 201
    assert resposta.json() == {
        "id": "NOTURNO",
        "nome": NOME,
        "preco_centimos": 200,
        "validade_tipo": "minutos",
        "validade_minutos": 90,
        "viagens": 2,
        "condicoes": CONDICOES,
        "ativo": True,
    }
    assert _publicos()["NOTURNO"]["preco_centimos"] == 200


def test_rf21_criar_passe_mes_civil_com_viagens_ilimitadas(staff):
    tipo = _criado(
        staff, id="MENSAL_ESTUDANTE", validade_tipo="mes_civil", validade_minutos=SEM, viagens=None
    )
    assert tipo["validade_tipo"] == "mes_civil"
    assert tipo["validade_minutos"] is None
    assert tipo["viagens"] is None


def test_rf21_criar_passe_de_24_horas_com_viagens_ilimitadas(staff):
    tipo = _criado(staff, id="PASSE_24H", validade_minutos=1440, viagens=SEM)
    assert tipo["viagens"] is None
    assert tipo["validade_minutos"] == 1440


def test_rf21_nome_e_condicoes_guardados_sem_espacos_a_volta(staff):
    tipo = _criado(staff, nome="  Noturno  ", condicoes=" Só à noite. ")
    assert (tipo["nome"], tipo["condicoes"]) == ("Noturno", "Só à noite.")


def test_rf21_criar_com_id_que_ja_existe_da_409(staff):
    antes = _estado_guardado()
    resposta = _criar(staff, id="SIMPLES", preco_centimos=1)
    assert resposta.status_code == 409
    assert resposta.json() == {"detail": "Já existe um tipo de bilhete com esse ID"}
    assert _estado_guardado() == antes


def test_rf21_id_de_um_tipo_desativado_tambem_da_409(staff):
    assert _desativar(staff, "SIMPLES").status_code == 200
    assert _criar(staff, id="SIMPLES").status_code == 409


@pytest.mark.parametrize(
    ("campos", "mensagem"),
    [
        ({"preco_centimos": 0}, "preco_centimos inválido: usar um número inteiro de cêntimos"),
        ({"preco_centimos": -150}, "preco_centimos inválido"),
        ({"preco_centimos": 1.5}, "preco_centimos inválido"),
        ({"preco_centimos": 150.0}, "preco_centimos inválido"),
        ({"preco_centimos": "150"}, "preco_centimos inválido"),
        ({"preco_centimos": True}, "preco_centimos inválido"),
        ({"preco_centimos": 1_000_001}, "preco_centimos inválido"),
        ({"preco_centimos": 2**31}, "preco_centimos inválido"),
        ({"validade_tipo": "semanal"}, "validade_tipo inválido: usar minutos ou mes_civil"),
        ({"validade_minutos": SEM}, "Falta validade_minutos"),
        ({"validade_minutos": None}, "Falta validade_minutos"),
        ({"validade_minutos": 0}, "validade_minutos inválido"),
        ({"validade_minutos": -60}, "validade_minutos inválido"),
        ({"validade_minutos": "60"}, "validade_minutos inválido"),
        ({"validade_minutos": 527_041}, "validade_minutos inválido"),
        (
            {"validade_tipo": "mes_civil", "validade_minutos": 60},
            "validade_minutos só se usa com validade_tipo minutos",
        ),
        ({"viagens": 0}, "viagens inválido: usar um número inteiro de 1 a 1000"),
        ({"viagens": -1}, "viagens inválido"),
        ({"viagens": False}, "viagens inválido"),
        ({"viagens": "muitas"}, "viagens inválido"),
        ({"viagens": 1001}, "viagens inválido"),
        ({"viagens": None}, "Viagens ilimitadas só nos passes"),
        ({"viagens": SEM, "validade_minutos": 1439}, "Viagens ilimitadas só nos passes"),
        ({"nome": ""}, "Nome inválido: usar um texto de 1 a 100 caracteres"),
        ({"nome": "   "}, "Nome inválido"),
        ({"nome": "n" * 101}, "Nome inválido"),
        ({"nome": 123}, "Nome inválido"),
        ({"nome": SEM}, "Faltam campos obrigatórios: nome"),
        ({"nome": None, "preco_centimos": SEM}, "Faltam campos obrigatórios: nome, preco_centimos"),
        ({"condicoes": ""}, "Condições inválido"),
        ({"condicoes": "c" * 1001}, "Condições inválido"),
        ({"condicoes": SEM}, "Faltam campos obrigatórios: condicoes"),
        ({"id": SEM}, "Faltam campos obrigatórios: id"),
        ({"id": "noturno"}, "id inválido: usar letras maiúsculas"),
        ({"id": "_NOTURNO"}, "id inválido"),
        ({"id": "NOTURNO-2"}, "id inválido"),
        ({"id": "NOTURNO ESPECIAL"}, "id inválido"),
        ({"id": "NOTURNÃO"}, "id inválido"),
        ({"id": "A" * 21}, "id inválido"),
        ({"id": 7}, "id inválido"),
        ({"ativo": False}, "O pedido tem campos que não são permitidos"),
        ({"criado_em": "2026-11-30T00:00"}, "O pedido tem campos que não são permitidos"),
        ({"campo_secreto_xyz": 1}, "O pedido tem campos que não são permitidos"),
    ],
)
def test_rf21_dados_invalidos_dao_422_sem_repetir_o_valor(staff, campos, mensagem):
    antes = _estado_guardado()
    resposta = _criar(staff, **campos)
    assert resposta.status_code == 422
    detalhe = resposta.json()["detail"]
    assert mensagem in detalhe
    # Os valores recebidos não aparecem (os valores permitidos de validade_tipo podem aparecer)
    for valor in campos.values():
        if isinstance(valor, str) and len(valor) > 3 and valor not in ("minutos", "mes_civil"):
            assert valor not in detalhe
        if isinstance(valor, int) and not isinstance(valor, bool) and valor > 1440:
            assert str(valor) not in detalhe
    assert "campo_secreto_xyz" not in detalhe
    assert _estado_guardado() == antes


@pytest.mark.parametrize(
    "conteudo", [b"isto n\xc3\xa3o \xc3\xa9 JSON", b"[1, 2]", b'"texto"', b"", b"\xff"]
)
def test_rf21_corpo_que_nao_e_objeto_json_da_422(staff, conteudo):
    resposta = cliente.post(
        "/tipos-bilhete", content=conteudo, headers={**staff, "Content-Type": "application/json"}
    )
    assert resposta.status_code == 422
    assert resposta.json() == {"detail": "Corpo do pedido inválido: enviar um objeto JSON"}


# Alterar


def test_rf21_alterar_muda_so_os_campos_enviados(staff):
    original = _publicos()["SIMPLES"]
    resposta = _alterar(staff, "SIMPLES", {"preco_centimos": 180, "nome": "Bilhete simples+"})
    assert resposta.status_code == 200
    assert resposta.json() == {
        **original,
        "preco_centimos": 180,
        "nome": "Bilhete simples+",
    }
    assert _publicos()["SIMPLES"]["preco_centimos"] == 180


def test_rf21_alterar_nao_mexe_nos_dados_de_exemplo(staff):
    simples = next(t for t in dados.TIPOS_BILHETE if t["id"] == "SIMPLES")
    assert _alterar(staff, "SIMPLES", {"preco_centimos": 180}).status_code == 200
    assert simples["preco_centimos"] == 150


def test_rf21_alterar_valida_o_tipo_junto_com_o_guardado(staff):
    # O SIMPLES tem 60 minutos: tirar o limite de viagens faria um "passe" de uma hora
    resposta = _alterar(staff, "SIMPLES", {"viagens": None})
    assert resposta.status_code == 422
    assert "Viagens ilimitadas só nos passes" in resposta.json()["detail"]
    # Mudar o DIARIO para mes_civil obriga a limpar os minutos no mesmo pedido
    resposta = _alterar(staff, "DIARIO", {"validade_tipo": "mes_civil"})
    assert resposta.status_code == 422
    assert "validade_minutos só se usa com validade_tipo minutos" in resposta.json()["detail"]
    resposta = _alterar(staff, "DIARIO", {"validade_tipo": "mes_civil", "validade_minutos": None})
    assert resposta.status_code == 200
    assert resposta.json()["validade_minutos"] is None
    # E o MENSAL para minutos obriga a dar os minutos
    resposta = _alterar(staff, "MENSAL", {"validade_tipo": "minutos"})
    assert resposta.status_code == 422
    assert "Falta validade_minutos" in resposta.json()["detail"]


def test_rf21_alterar_para_passe_ilimitado_com_24_horas(staff):
    resposta = _alterar(staff, "SIMPLES", {"viagens": None, "validade_minutos": 1440})
    assert resposta.status_code == 200
    assert resposta.json()["viagens"] is None


@pytest.mark.parametrize(
    ("corpo", "mensagem"),
    [
        ({}, "Nada para alterar"),
        ({"id": "OUTRO"}, "O pedido tem campos que não são permitidos"),
        ({"ativo": True}, "O pedido tem campos que não são permitidos"),
        ({"nome": None}, "Estes campos não podem ficar vazios: nome"),
        ({"preco_centimos": None, "condicoes": None}, "preco_centimos, condicoes"),
        ({"validade_tipo": None}, "Estes campos não podem ficar vazios: validade_tipo"),
        ({"preco_centimos": 0}, "preco_centimos inválido"),
        ({"preco_centimos": 1.99}, "preco_centimos inválido"),
        ({"viagens": 0}, "viagens inválido"),
        ({"nome": ""}, "Nome inválido"),
    ],
)
def test_rf21_alteracao_invalida_da_422(staff, corpo, mensagem):
    antes = _estado_guardado()
    resposta = _alterar(staff, "SIMPLES", corpo)
    assert resposta.status_code == 422
    assert mensagem in resposta.json()["detail"]
    assert "OUTRO" not in resposta.json()["detail"]
    assert _estado_guardado() == antes


def test_rf21_alterar_inexistente_da_404(staff):
    resposta = _alterar(staff, "NAO_EXISTE", {"preco_centimos": 100})
    assert resposta.status_code == 404
    assert resposta.json() == {"detail": "Tipo de bilhete não encontrado"}


@pytest.mark.parametrize("tipo_id", ["simples", "SIMPLES%20X", "A" * 21, "<script>"])
def test_rf21_id_que_nao_e_possivel_da_404_sem_o_repetir(staff, tipo_id):
    for resposta in (
        _alterar(staff, tipo_id, {"preco_centimos": 100}),
        _desativar(staff, tipo_id),
    ):
        assert resposta.status_code == 404
        assert resposta.json() == {"detail": "Tipo de bilhete não encontrado"}


def test_rf21_alterar_desativado_e_permitido_e_continua_desativado(staff):
    assert _desativar(staff, "DEZ_VIAGENS").status_code == 200
    resposta = _alterar(staff, "DEZ_VIAGENS", {"condicoes": "Retirado de venda."})
    assert resposta.status_code == 200
    assert resposta.json()["ativo"] is False
    assert resposta.json()["condicoes"] == "Retirado de venda."
    assert "DEZ_VIAGENS" not in _publicos()


# Desativar


def test_rf21_desativar_tira_o_tipo_do_get_publico(staff):
    resposta = _desativar(staff, "SIMPLES")
    assert resposta.status_code == 200
    assert resposta.json()["ativo"] is False
    assert resposta.json()["preco_centimos"] == 150
    assert set(_publicos()) == {"DIARIO", "DEZ_VIAGENS", "MENSAL"}


def test_rf21_desativar_duas_vezes_nao_da_erro(staff):
    primeira = _desativar(staff, "MENSAL")
    segunda = _desativar(staff, "MENSAL")
    assert primeira.status_code == segunda.status_code == 200
    assert primeira.json() == segunda.json()


def test_rf21_desativar_inexistente_da_404(staff):
    resposta = _desativar(staff, "NAO_EXISTE")
    assert resposta.status_code == 404
    assert resposta.json() == {"detail": "Tipo de bilhete não encontrado"}


def test_rf21_tipos_nunca_se_apagam(staff):
    _criado(staff)
    _alterar(staff, "NOTURNO", {"preco_centimos": 250})
    for tipo_id in [*IDS_A01, "NOTURNO"]:
        assert _desativar(staff, tipo_id).status_code == 200
    assert cliente.get("/tipos-bilhete").json() == []
    assert _ids_guardados() == [*IDS_A01, "NOTURNO"]
    assert {tipo["ativo"] for tipo in dados.TIPOS_BILHETE} == {False}


def test_rf21_get_publico_nao_mostra_os_inativos_ao_staff(staff):
    _desativar(staff, "SIMPLES")
    resposta = cliente.get("/tipos-bilhete", headers=staff)
    assert "SIMPLES" not in {tipo["id"] for tipo in resposta.json()}


# Auditoria e logs (RNF-09, RNF-10, RNF-12)


def test_rf21_auditoria_com_sub_acao_id_e_correlation_id(staff):
    linhas = io.StringIO()
    handler = logging.StreamHandler(linhas)
    handler.setFormatter(FormatadorJSON("bilhetes"))
    logger = logging.getLogger("app.main")
    logger.addHandler(handler)
    try:
        pedido = {**staff, "X-Correlation-ID": "auditoria-1"}
        _criado(pedido)
        _alterar(pedido, "NOTURNO", {"preco_centimos": 250})
        _desativar(pedido, "NOTURNO")
        _desativar(pedido, "NOTURNO")
    finally:
        logger.removeHandler(handler)
    auditoria = [
        json.loads(linha)
        for linha in linhas.getvalue().splitlines()
        if json.loads(linha)["mensagem"].startswith("tipo de bilhete ")
    ]
    assert [(a["mensagem"], a["acao"]) for a in auditoria] == [
        ("tipo de bilhete criado", "criado"),
        ("tipo de bilhete alterado", "alterado"),
        ("tipo de bilhete desativado", "desativado"),
        ("tipo de bilhete desativado", "desativado"),
    ]
    assert {a["sub"] for a in auditoria} == {SUB_STAFF}
    assert {a["tipo_bilhete_id"] for a in auditoria} == {"NOTURNO"}
    assert {a["correlation_id"] for a in auditoria} == {"auditoria-1"}
    assert [a.get("ja_estava_desativado") for a in auditoria] == [None, None, False, True]


def test_rf21_sem_auditoria_quando_a_escrita_falha(staff, caplog):
    with caplog.at_level(logging.INFO, logger="app.main"):
        _criar(staff, preco_centimos=0)
        _criar(staff, id="SIMPLES")
        _alterar(staff, "NAO_EXISTE", {"preco_centimos": 100})
    assert not [r for r in caplog.records if r.getMessage().startswith("tipo de bilhete ")]


def test_rf21_token_nome_e_condicoes_nunca_vao_para_os_logs(staff, emissor, caplog):
    token = staff["Authorization"].removeprefix("Bearer ")
    with caplog.at_level(logging.DEBUG):
        _criado(staff)
        _alterar(staff, "NOTURNO", {"condicoes": "Outras condições muito particulares"})
        _desativar(staff, "NOTURNO")
        _criar(emissor.cabecalhos(papeis=("passageiro",)))
        _criar({"Authorization": "Bearer " + token[:-4] + "AAAA"})
    texto = "\n".join(str(vars(r)) for r in caplog.records)
    assert caplog.records
    for parte in token.split("."):
        assert parte not in texto
    assert "Bearer" not in texto
    assert NOME not in texto
    assert CONDICOES not in texto
    assert "Outras condições muito particulares" not in texto
