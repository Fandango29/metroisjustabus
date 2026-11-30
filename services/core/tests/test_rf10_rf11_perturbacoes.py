"""RF-10, RF-11: o staff regista, altera e encerra perturbações (RNF-09, RNF-03, A-15).

Em memória (sem DATABASE_URL): cada teste começa sem perturbações. A escrita no PostgreSQL
é testada em test_rf10_rf11_repositorio.py e no e2e.
"""

import io
import json
import logging

import pytest
from fastapi.testclient import TestClient

from app import dados, repositorio
from app.main import app
from app.observabilidade import FormatadorJSON
from app.perturbacoes import AMBITOS, TIPOS
from tests.tokens import SEM, SUB_STAFF

cliente = TestClient(app)

# Quarta-feira longínqua: o encerramento (agora) fica sempre antes das partidas desse dia
QUARTA = "2099-01-07"
DESCRICAO = "Trânsito intenso na Estação Central"


@pytest.fixture(autouse=True)
def sem_perturbacoes(monkeypatch):
    monkeypatch.setattr(dados, "PERTURBACOES", [])


def _corpo(**campos):
    corpo = {
        "tipo": "atraso",
        "ambito": "viagem",
        "elemento_id": "L1-U-1230",
        "descricao": DESCRICAO,
        "inicio": "2026-11-01T00:00",
        "atraso_minutos": 10,
        **campos,
    }
    return {nome: valor for nome, valor in corpo.items() if valor is not SEM}


def _registar(cabecalhos, **campos):
    return cliente.post("/perturbacoes", json=_corpo(**campos), headers=cabecalhos)


def _registada(cabecalhos, **campos):
    resposta = _registar(cabecalhos, **campos)
    assert resposta.status_code == 201, resposta.text
    return resposta.json()


def _alterar(cabecalhos, perturbacao_id, **campos):
    return cliente.patch(f"/perturbacoes/{perturbacao_id}", json=campos, headers=cabecalhos)


def _encerrar(cabecalhos, perturbacao_id):
    return cliente.post(f"/perturbacoes/{perturbacao_id}/encerrar", headers=cabecalhos)


# RNF-09 nas rotas do staff


def _pedidos_do_staff(cabecalhos):
    return [
        cliente.post("/perturbacoes", json=_corpo(), headers=cabecalhos),
        cliente.patch("/perturbacoes/1", json={"descricao": "Nova"}, headers=cabecalhos),
        cliente.post("/perturbacoes/1/encerrar", headers=cabecalhos),
    ]


def test_rf10_rf11_sem_token_da_401_nas_tres_rotas(emissor):
    for resposta in _pedidos_do_staff({}):
        assert resposta.status_code == 401
        assert resposta.json() == {"detail": "Autenticação necessária"}
    assert dados.PERTURBACOES == []


def test_rf10_rf11_token_invalido_da_401_nas_tres_rotas(emissor):
    cabecalhos = {"Authorization": "Bearer abc.def.ghi"}
    assert {r.status_code for r in _pedidos_do_staff(cabecalhos)} == {401}


def test_rf10_rf11_passageiro_sem_staff_da_403_nas_tres_rotas(emissor):
    cabecalhos = emissor.cabecalhos(papeis=("passageiro",))
    for resposta in _pedidos_do_staff(cabecalhos):
        assert resposta.status_code == 403
        assert resposta.json() == {"detail": "Sem permissão para esta operação"}
    assert dados.PERTURBACOES == []


def test_rf10_rf11_com_staff_funciona_nas_tres_rotas(staff):
    estados = [r.status_code for r in _pedidos_do_staff(staff)]
    assert estados == [201, 200, 200]


def test_rf10_autenticacao_vem_antes_da_validacao(emissor):
    resposta = cliente.post("/perturbacoes", content=b"lixo", headers={})
    assert resposta.status_code == 401
    resposta = cliente.patch("/perturbacoes/999", json={}, headers={})
    assert resposta.status_code == 401


def test_rf10_sem_configuracao_do_keycloak_da_503(staff, monkeypatch):
    monkeypatch.delenv("KEYCLOAK_ISSUER")
    assert _registar(staff).status_code == 503
    assert dados.PERTURBACOES == []


def test_rf10_consultas_continuam_publicas(staff):
    _registada(staff)
    assert cliente.get("/linhas").status_code == 200
    assert cliente.get(f"/viagens/L1-U-1230?data={QUARTA}").status_code == 200
    assert cliente.get(f"/linhas/L1/horario?data={QUARTA}").status_code == 200
    proximas = cliente.get(
        "/paragens/P02/proximas-passagens", params={"a_partir_de": QUARTA + "T00:00"}
    )
    assert proximas.status_code == 200


# RF-10: registar


def test_rf10_registar_devolve_201_com_o_id_e_a_perturbacao(staff):
    resposta = _registar(staff, fim_previsto="2026-12-31T23:00")
    assert resposta.status_code == 201
    perturbacao = resposta.json()
    assert perturbacao == {
        "id": 1,
        "tipo": "atraso",
        "ambito": "viagem",
        "elemento_id": "L1-U-1230",
        "descricao": DESCRICAO,
        "inicio": "2026-11-01T00:00:00+00:00",
        "fim_previsto": "2026-12-31T23:00:00+00:00",
        "encerrada_em": None,
        "atraso_minutos": 10,
        "paragens_nao_servidas": [],
        "criada_em": perturbacao["criada_em"],
        "alterada_em": perturbacao["criada_em"],
    }
    assert perturbacao["criada_em"] is not None
    assert _registada(staff)["id"] == 2


@pytest.mark.parametrize(
    "campos",
    [
        {"tipo": "atraso", "ambito": "linha", "elemento_id": "L1"},
        {"tipo": "cancelamento", "ambito": "viagem", "elemento_id": "L2-U-1300"},
        {"tipo": "desvio", "ambito": "paragem", "elemento_id": "P02"},
        {"tipo": "outro", "ambito": "periodo", "elemento_id": None},
        {"tipo": "outro", "ambito": "periodo", "elemento_id": SEM},
    ],
)
def test_rf10_registar_cada_tipo_e_ambito(staff, campos):
    if campos["tipo"] != "atraso":
        campos = {**campos, "atraso_minutos": SEM}
    perturbacao = _registada(staff, **campos)
    assert perturbacao["tipo"] == campos["tipo"]
    assert perturbacao["ambito"] == campos["ambito"]


def test_rf10_registar_desvio_com_paragens_nao_servidas(staff):
    perturbacao = _registada(
        staff,
        tipo="desvio",
        ambito="linha",
        elemento_id="L2",
        atraso_minutos=None,
        paragens_nao_servidas=["P05", "P02", "P05"],
    )
    assert perturbacao["paragens_nao_servidas"] == ["P02", "P05"]
    assert perturbacao["atraso_minutos"] is None


def test_rf10_inicio_com_fuso_e_convertido_para_lisboa(staff):
    perturbacao = _registada(staff, inicio="2027-07-01T08:00:00Z")
    assert perturbacao["inicio"] == "2027-07-01T09:00:00+01:00"


@pytest.mark.parametrize(
    ("campos", "mensagem"),
    [
        ({"tipo": "greve"}, "Tipo inválido: usar atraso, cancelamento, desvio ou outro"),
        ({"tipo": ["atraso"]}, "Tipo inválido"),
        ({"ambito": "cidade"}, "Âmbito inválido: usar linha, paragem, viagem ou periodo"),
        ({"elemento_id": "L1-U-9999"}, "A viagem do âmbito não existe"),
        ({"ambito": "linha", "elemento_id": "L9"}, "A linha do âmbito não existe"),
        ({"ambito": "paragem", "elemento_id": "P99"}, "A paragem do âmbito não existe"),
        ({"ambito": "periodo"}, "O âmbito periodo abrange a rede inteira: não leva elemento_id"),
        ({"elemento_id": None}, "Falta elemento_id"),
        ({"elemento_id": "L1; DROP TABLE linhas"}, "elemento_id inválido"),
        ({"elemento_id": "X" * 21}, "elemento_id inválido"),
        ({"fim_previsto": "2026-11-01T00:00"}, "O fim previsto tem de ser depois do início"),
        ({"fim_previsto": "2026-10-31T23:59"}, "O fim previsto tem de ser depois do início"),
        ({"atraso_minutos": SEM}, "Falta atraso_minutos: é obrigatório nos atrasos"),
        ({"tipo": "cancelamento"}, "atraso_minutos só se usa nos atrasos"),
        ({"atraso_minutos": 0}, "atraso_minutos inválido"),
        ({"atraso_minutos": -5}, "atraso_minutos inválido"),
        ({"atraso_minutos": 1441}, "atraso_minutos inválido"),
        ({"atraso_minutos": 2.5}, "atraso_minutos inválido"),
        ({"atraso_minutos": "dez"}, "atraso_minutos inválido"),
        ({"atraso_minutos": True}, "atraso_minutos inválido"),
        ({"paragens_nao_servidas": ["P02"]}, "paragens_nao_servidas só se usa nos desvios"),
        (
            {"tipo": "desvio", "atraso_minutos": SEM, "paragens_nao_servidas": ["P04"]},
            "As paragens não servidas têm de ser paragens do percurso da viagem do âmbito",
        ),
        (
            {
                "tipo": "desvio",
                "ambito": "paragem",
                "elemento_id": "P02",
                "atraso_minutos": SEM,
                "paragens_nao_servidas": ["P01"],
            },
            "Com âmbito paragem, a única paragem não servida possível é a própria paragem",
        ),
        (
            {"tipo": "desvio", "atraso_minutos": SEM, "paragens_nao_servidas": "P02"},
            "paragens_nao_servidas inválido",
        ),
        (
            {"tipo": "desvio", "atraso_minutos": SEM, "paragens_nao_servidas": [2]},
            "paragens_nao_servidas inválido",
        ),
        ({"descricao": ""}, "Descrição inválida"),
        ({"descricao": "   "}, "Descrição inválida"),
        ({"descricao": "a" * 1001}, "Descrição inválida"),
        ({"descricao": 123}, "Descrição inválida"),
        ({"inicio": "amanhã de manhã"}, "Início inválido: usar o formato AAAA-MM-DDTHH:MM"),
        ({"inicio": "2026-13-01T00:00"}, "Início inválido"),
        ({"inicio": 1764547200}, "Início inválido"),
        ({"fim_previsto": "sexta-feira"}, "Fim previsto inválido"),
        ({"descricao": SEM}, "Faltam campos obrigatórios: descricao"),
        ({"tipo": None, "inicio": SEM}, "Faltam campos obrigatórios: tipo, inicio"),
        ({"id": 7}, "O pedido tem campos que não são permitidos"),
        ({"encerrada_em": "2026-11-02T00:00"}, "O pedido tem campos que não são permitidos"),
        ({"campo_secreto_xyz": 1}, "O pedido tem campos que não são permitidos"),
    ],
)
def test_rf10_dados_invalidos_dao_422_sem_repetir_o_valor(staff, campos, mensagem):
    resposta = _registar(staff, **campos)
    assert resposta.status_code == 422
    detalhe = resposta.json()["detail"]
    assert mensagem in detalhe
    # Os valores recebidos não aparecem (os valores permitidos de tipo e âmbito podem aparecer)
    for valor in campos.values():
        if isinstance(valor, str) and len(valor) > 3 and valor not in TIPOS + AMBITOS:
            assert valor not in detalhe
    assert "campo_secreto_xyz" not in detalhe
    assert dados.PERTURBACOES == []


@pytest.mark.parametrize(
    "conteudo", [b"isto n\xc3\xa3o \xc3\xa9 JSON", b"[1, 2]", b'"texto"', b"", b"\xff"]
)
def test_rf10_corpo_que_nao_e_objeto_json_da_422(staff, conteudo):
    resposta = cliente.post(
        "/perturbacoes",
        content=conteudo,
        headers={**staff, "Content-Type": "application/json"},
    )
    assert resposta.status_code == 422
    assert resposta.json() == {"detail": "Corpo do pedido inválido: enviar um objeto JSON"}


# RF-11: alterar


def test_rf11_alterar_muda_so_os_campos_enviados(staff):
    original = _registada(staff)
    resposta = _alterar(
        staff, original["id"], descricao="Trânsito já a normalizar", atraso_minutos=5
    )
    assert resposta.status_code == 200
    alterada = resposta.json()
    assert alterada["descricao"] == "Trânsito já a normalizar"
    assert alterada["atraso_minutos"] == 5
    for campo in ("id", "tipo", "ambito", "elemento_id", "inicio", "fim_previsto", "criada_em"):
        assert alterada[campo] == original[campo]
    assert alterada["alterada_em"] >= original["alterada_em"]


def test_rf11_null_limpa_um_campo_opcional(staff):
    perturbacao = _registada(staff, fim_previsto="2026-12-31T23:00")
    alterada = _alterar(staff, perturbacao["id"], fim_previsto=None).json()
    assert alterada["fim_previsto"] is None


def test_rf11_mudar_de_tipo_obriga_a_limpar_o_que_ja_nao_se_aplica(staff):
    perturbacao = _registada(staff)
    resposta = _alterar(staff, perturbacao["id"], tipo="desvio")
    assert resposta.status_code == 422
    assert resposta.json() == {"detail": "atraso_minutos só se usa nos atrasos"}
    resposta = _alterar(
        staff, perturbacao["id"], tipo="desvio", atraso_minutos=None, paragens_nao_servidas=["P02"]
    )
    assert resposta.status_code == 200
    assert resposta.json()["paragens_nao_servidas"] == ["P02"]


def test_rf11_alterar_valida_o_fim_contra_o_inicio_guardado(staff):
    perturbacao = _registada(staff)
    resposta = _alterar(staff, perturbacao["id"], fim_previsto="2026-10-01T00:00")
    assert resposta.status_code == 422
    assert resposta.json() == {"detail": "O fim previsto tem de ser depois do início"}


def test_rf11_alterar_valida_as_referencias(staff):
    perturbacao = _registada(staff)
    resposta = _alterar(staff, perturbacao["id"], ambito="linha", elemento_id="L9")
    assert resposta.status_code == 422
    assert resposta.json() == {"detail": "A linha do âmbito não existe"}
    # Nada mudou
    assert dados.PERTURBACOES[0]["elemento_id"] == "L1-U-1230"


@pytest.mark.parametrize(
    ("corpo", "mensagem"),
    [
        ({}, "Nada para alterar: enviar pelo menos um campo"),
        ({"tipo": None}, "Estes campos não podem ficar vazios: tipo"),
        (
            {"descricao": None, "inicio": None},
            "Estes campos não podem ficar vazios: descricao, inicio",
        ),
        ({"encerrada_em": None}, "O pedido tem campos que não são permitidos"),
        ({"tipo": "greve"}, "Tipo inválido"),
    ],
)
def test_rf11_alteracao_invalida_da_422(staff, corpo, mensagem):
    perturbacao = _registada(staff)
    resposta = cliente.patch(f"/perturbacoes/{perturbacao['id']}", json=corpo, headers=staff)
    assert resposta.status_code == 422
    assert mensagem in resposta.json()["detail"]


def test_rf11_alterar_inexistente_da_404(staff):
    resposta = _alterar(staff, 999, descricao="Nova")
    assert resposta.status_code == 404
    assert resposta.json() == {"detail": "Perturbação não encontrada"}


@pytest.mark.parametrize("perturbacao_id", ["abc", "0", "-1", "01", "1.5", "2147483648", "9" * 30])
def test_rf11_id_que_nao_e_possivel_da_404_sem_o_repetir(staff, perturbacao_id):
    _registada(staff)
    alterar = _alterar(staff, perturbacao_id, descricao="Nova")
    for resposta in (alterar, _encerrar(staff, perturbacao_id)):
        assert resposta.status_code == 404
        assert resposta.json() == {"detail": "Perturbação não encontrada"}


def test_rf11_alterar_encerrada_da_409(staff):
    perturbacao = _registada(staff)
    assert _encerrar(staff, perturbacao["id"]).status_code == 200
    resposta = _alterar(staff, perturbacao["id"], descricao="Nova")
    assert resposta.status_code == 409
    assert resposta.json() == {"detail": "A perturbação está encerrada e já não pode ser alterada"}
    assert dados.PERTURBACOES[0]["descricao"] == DESCRICAO


# RF-11: encerrar


def test_rf11_encerrar_regista_a_data_de_encerramento(staff):
    perturbacao = _registada(staff)
    resposta = _encerrar(staff, perturbacao["id"])
    assert resposta.status_code == 200
    encerrada = resposta.json()
    assert encerrada["encerrada_em"] is not None
    assert encerrada["alterada_em"] == encerrada["encerrada_em"]
    assert {k: v for k, v in encerrada.items() if k not in ("encerrada_em", "alterada_em")} == {
        k: v for k, v in perturbacao.items() if k not in ("encerrada_em", "alterada_em")
    }


def test_rf11_encerrar_duas_vezes_nao_da_erro_nem_muda_a_data(staff):
    perturbacao = _registada(staff)
    primeira = _encerrar(staff, perturbacao["id"]).json()
    segunda = _encerrar(staff, perturbacao["id"])
    assert segunda.status_code == 200
    assert segunda.json() == primeira


def test_rf11_encerrar_inexistente_da_404(staff):
    resposta = _encerrar(staff, 999)
    assert resposta.status_code == 404
    assert resposta.json() == {"detail": "Perturbação não encontrada"}


def test_rf11_encerrar_nunca_apaga(staff):
    perturbacao = _registada(staff)
    _encerrar(staff, perturbacao["id"])
    assert [p["id"] for p in dados.PERTURBACOES] == [perturbacao["id"]]


# A perturbação registada reflete-se logo nas consultas (RF-04, RF-05, RF-06, RF-08)


def _viagem(viagem_id="L1-U-1230"):
    resposta = cliente.get(f"/viagens/{viagem_id}", params={"data": QUARTA})
    assert resposta.status_code == 200
    return resposta.json()


def _proximas(paragem_id="P02", a_partir_de="12:00"):
    resposta = cliente.get(
        f"/paragens/{paragem_id}/proximas-passagens",
        params={"a_partir_de": f"{QUARTA}T{a_partir_de}", "limite": "1"},
    )
    assert resposta.status_code == 200
    return resposta.json()[0]


def test_rf10_registada_aparece_logo_no_rf06_e_no_rf05(staff):
    assert _viagem()["estado"] == "normal"
    _registada(staff)
    viagem = _viagem()
    assert viagem["estado"] == "atrasada"
    assert viagem["atraso_minutos"] == 10
    passagem = _proximas()
    assert passagem["viagem_id"] == "L1-U-1230"
    assert passagem["estado"] == "atrasada"
    assert passagem["hora_prevista"] == f"{QUARTA}T12:50:00+00:00"
    horario = cliente.get("/linhas/L1/horario", params={"data": QUARTA}).json()
    assert {v["id"]: v["estado"] for v in horario["viagens"]}["L1-U-1230"] == "atrasada"


def test_rf10_desvio_registado_marca_a_paragem_no_rf05(staff):
    _registada(
        staff,
        tipo="desvio",
        ambito="linha",
        elemento_id="L1",
        atraso_minutos=SEM,
        paragens_nao_servidas=["P02"],
    )
    passagem = _proximas()
    assert passagem["estado"] == "desviada"
    assert passagem["servida"] is False


def test_rf11_alteracao_e_encerramento_refletem_se_nas_consultas(staff):
    perturbacao = _registada(staff)
    _alterar(staff, perturbacao["id"], atraso_minutos=25)
    assert _viagem()["atraso_minutos"] == 25
    _alterar(staff, perturbacao["id"], tipo="cancelamento", atraso_minutos=None)
    assert _viagem()["estado"] == "cancelada"
    _encerrar(staff, perturbacao["id"])
    # Encerrada agora: as partidas de 2099 já não contam com ela
    assert _viagem()["estado"] == "normal"
    assert _proximas()["estado"] == "prevista"


# Auditoria e logs (RNF-09, RNF-10, RNF-12)


def test_rf10_rf11_auditoria_com_sub_acao_id_e_correlation_id(staff):
    linhas = io.StringIO()
    handler = logging.StreamHandler(linhas)
    handler.setFormatter(FormatadorJSON("core"))
    logger = logging.getLogger("app.main")
    logger.addHandler(handler)
    try:
        pedido = {**staff, "X-Correlation-ID": "auditoria-1"}
        perturbacao = cliente.post("/perturbacoes", json=_corpo(), headers=pedido).json()
        _alterar(pedido, perturbacao["id"], atraso_minutos=5)
        _encerrar(pedido, perturbacao["id"])
        _encerrar(pedido, perturbacao["id"])
    finally:
        logger.removeHandler(handler)
    auditoria = [
        json.loads(linha)
        for linha in linhas.getvalue().splitlines()
        if json.loads(linha)["mensagem"].startswith("perturbação ")
    ]
    assert [(a["mensagem"], a["acao"]) for a in auditoria] == [
        ("perturbação registada", "registada"),
        ("perturbação alterada", "alterada"),
        ("perturbação encerrada", "encerrada"),
        ("perturbação encerrada", "encerrada"),
    ]
    assert {a["sub"] for a in auditoria} == {SUB_STAFF}
    assert {a["perturbacao_id"] for a in auditoria} == {perturbacao["id"]}
    assert {a["correlation_id"] for a in auditoria} == {"auditoria-1"}
    assert [a.get("ja_estava_encerrada") for a in auditoria] == [None, None, False, True]


def test_rf10_rf11_token_e_descricao_nunca_vao_para_os_logs(staff, emissor, caplog):
    token = staff["Authorization"].removeprefix("Bearer ")
    with caplog.at_level(logging.DEBUG):
        perturbacao = _registada(staff)
        _alterar(staff, perturbacao["id"], descricao="Outra descrição muito particular")
        _encerrar(staff, perturbacao["id"])
        _registar(emissor.cabecalhos(papeis=("passageiro",)))
        _registar({"Authorization": "Bearer " + token[:-4] + "AAAA"})
    texto = "\n".join(str(vars(r)) for r in caplog.records)
    assert caplog.records
    for parte in token.split("."):
        assert parte not in texto
    assert "Bearer" not in texto
    assert DESCRICAO not in texto
    assert "Outra descrição muito particular" not in texto


# Ponto único do outbox (#16)


def test_rf10_rf11_ponto_do_outbox_uma_vez_por_escrita(staff, monkeypatch):
    acoes = []
    monkeypatch.setattr(
        repositorio, "_depois_de_escrever", lambda _ligacao, acao, p: acoes.append((acao, p["id"]))
    )
    perturbacao = _registada(staff)
    _alterar(staff, perturbacao["id"], atraso_minutos=5)
    _alterar(staff, perturbacao["id"], tipo="greve")  # 422: não escreve
    _encerrar(staff, perturbacao["id"])
    _encerrar(staff, perturbacao["id"])  # idempotente: não escreve
    _alterar(staff, perturbacao["id"], atraso_minutos=7)  # 409: não escreve
    assert acoes == [("registada", 1), ("alterada", 1), ("encerrada", 1)]
