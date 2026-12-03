"""RF-60 a RF-62: as notificações a partir dos eventos do Core (em memória, sem broker)."""

import json
import logging
import urllib.error
import uuid

import pytest
from fastapi.testclient import TestClient

from app import clientecore, consumidor, dados, eventos, repositorio
from app.main import app
from tests.conftest import SUB_A, SUB_B

cliente = TestClient(app)


class CoreFalso:
    """O Core: as linhas de cada paragem e as viagens de cada linha (ou uma exceção)."""

    def __init__(self, linhas=None, viagens=None, erro=None):
        self.linhas, self.viagens, self.erro = linhas or {}, viagens or {}, erro
        self.pedidos = []

    def linhas_da_paragem(self, paragem_id, correlation_id=None):
        self.pedidos.append(("paragem", paragem_id))
        if self.erro:
            raise self.erro
        return self.linhas.get(paragem_id, [])

    def viagens_da_linha(self, linha_id, correlation_id=None):
        self.pedidos.append(("linha", linha_id))
        if self.erro:
            raise self.erro
        return self.viagens.get(linha_id, [])


class CanalFalso:
    def __init__(self):
        self.acks = []

    def basic_ack(self, tag):
        self.acks.append(tag)


def mensagem(tipo, dados_evento, id_evento=None, **extra):
    envelope = {
        "id_evento": id_evento or str(uuid.uuid4()),
        "tipo": tipo,
        "versao": 1,
        "ocorrido_em": "2099-01-07T07:05:00Z",
        "origem": "core",
        "correlation_id": "corr-1",
        "dados": dados_evento,
        **extra,
    }
    return json.dumps(envelope).encode()


def perturbacao(ambito="linha", elemento_id="L1", acao="registada", **extra):
    return mensagem(
        "PerturbacaoAlterada",
        {"acao": acao, "ambito": ambito, "elemento_id": elemento_id, "tipo": "atraso", **extra},
    )


def horario(acao="viagem_alterada", viagem_id=None, linha_id=None, **extra):
    return mensagem(
        "HorarioAlterado",
        {
            "acao": acao,
            "viagem_id": viagem_id,
            "linha_id": linha_id,
            "tipo_dia_id": "util",
            "data": None,
            "campos": ["horas"],
        },
        **extra,
    )


def rede(acao, paragem_id=None, linha_id=None):
    return mensagem(
        "RedeAlterada",
        {"acao": acao, "paragem_id": paragem_id, "linha_id": linha_id, "campos": ["nome"]},
    )


def subscrever(sub, tipo, alvo_id):
    repositorio.criar_subscricao(sub, tipo, alvo_id)


def tratar(corpo, core=None):
    """Trata uma mensagem como o consumidor e devolve os acks."""
    canal = CanalFalso()
    consumidor.Consumidor("amqp://x", core=core or CoreFalso()).tratar(canal, 1, corpo)
    return canal.acks


def textos(sub, canal="app"):
    return [
        n["texto"] for n in dados.NOTIFICACOES if n["passageiro_id"] == sub and n["canal"] == canal
    ]


# --- RF-60: passageiros afetados ---


def test_rf60_perturbacao_na_linha_notifica_quem_subscreve_a_linha():
    subscrever(SUB_A, "linha", "L1")
    subscrever(SUB_B, "linha", "L2")
    assert tratar(perturbacao("linha", "L1")) == [1]
    assert textos(SUB_A) == ["Perturbação na linha L1"]
    assert textos(SUB_B) == []


def test_rf60_perturbacao_na_linha_notifica_quem_subscreve_uma_viagem_dessa_linha():
    subscrever(SUB_A, "viagem", "V1")
    subscrever(SUB_B, "viagem", "V9")  # de outra linha
    tratar(perturbacao("linha", "L1"), CoreFalso(viagens={"L1": ["V1", "V2"]}))
    assert textos(SUB_A) == ["Perturbação na linha L1"]
    assert textos(SUB_B) == []


def test_rf60_perturbacao_na_paragem_notifica_a_paragem_e_a_linha_que_passa_nela():
    subscrever(SUB_A, "paragem", "P1")
    subscrever(SUB_B, "linha", "L1")  # subscrição indireta
    subscrever("outro", "linha", "L2")  # não passa na paragem
    core = CoreFalso(linhas={"P1": ["L1"]})
    tratar(perturbacao("paragem", "P1"), core)
    assert textos(SUB_A) == ["Perturbação na paragem P1"]
    assert textos(SUB_B) == ["Perturbação na paragem P1"]
    assert textos("outro") == []
    assert core.pedidos == [("paragem", "P1")]


def test_rf60_perturbacao_na_viagem_notifica_quem_subscreve_a_viagem_sem_ir_ao_core():
    subscrever(SUB_A, "viagem", "V1")
    core = CoreFalso()
    tratar(perturbacao("viagem", "V1"), core)
    assert textos(SUB_A) == ["Perturbação na viagem V1"]
    assert core.pedidos == []


def test_rf60_perturbacao_de_periodo_e_a_rede_inteira_e_notifica_cada_subscritor_uma_vez():
    subscrever(SUB_A, "linha", "L1")
    subscrever(SUB_A, "paragem", "P1")  # duas subscrições, uma só notificação
    subscrever(SUB_B, "viagem", "V1")
    subscrever("inativo", "linha", "L2")
    dados.SUBSCRICOES[-1]["ativa"] = False
    core = CoreFalso()
    corpo = perturbacao("periodo", None)
    assert tratar(corpo, core) == [1]
    tratar(corpo, core)  # evento repetido: nada de novo (RF-62)
    assert textos(SUB_A) == ["Perturbação na rede"]
    assert textos(SUB_B) == ["Perturbação na rede"]
    assert textos("inativo") == []
    assert core.pedidos == []


def test_rf60_perturbacao_de_periodo_respeita_as_preferencias():
    subscrever(SUB_A, "linha", "L1")
    subscrever(SUB_B, "linha", "L1")
    repositorio.guardar_preferencias(SUB_A, ["app"], ["horario"])
    repositorio.guardar_preferencias(SUB_B, ["email"], ["perturbacao"])
    tratar(perturbacao("periodo", None))
    assert [(n["passageiro_id"], n["canal"]) for n in dados.NOTIFICACOES] == [(SUB_B, "email")]


def test_rf60_texto_da_perturbacao_alterada_e_encerrada():
    subscrever(SUB_A, "linha", "L1")
    tratar(perturbacao("linha", "L1", "alterada"))
    tratar(perturbacao("linha", "L1", "encerrada"))
    assert textos(SUB_A) == [
        "Perturbação alterada na linha L1",
        "Perturbação encerrada na linha L1",
    ]


def test_rf60_horario_notifica_quem_subscreve_a_viagem_ou_a_linha_do_evento():
    subscrever(SUB_A, "viagem", "V1")
    subscrever(SUB_B, "linha", "L1")
    subscrever("outro", "viagem", "V2")
    tratar(horario(viagem_id="V1", linha_id="L1"))
    assert textos(SUB_A) == ["Horário alterado na viagem V1 (linha L1)"]
    assert textos(SUB_B) == ["Horário alterado na viagem V1 (linha L1)"]
    assert textos("outro") == []


def test_rf60_horario_sem_viagem_nem_linha_nao_notifica_ninguem():
    subscrever(SUB_A, "linha", "L1")
    tratar(horario("tipo_dia_alterado"))
    assert dados.NOTIFICACOES == []


def test_rf60_rede_notifica_quem_subscreve_a_paragem_ou_a_linha():
    subscrever(SUB_A, "paragem", "P1")
    subscrever(SUB_B, "linha", "L1")
    tratar(rede("paragem_alterada", paragem_id="P1"))
    tratar(rede("linha_alterada", linha_id="L1"))
    assert textos(SUB_A) == ["Paragem P1 alterada"]
    assert textos(SUB_B) == ["Linha L1 alterada"]


def test_rf60_desativar_a_paragem_notifica_e_depois_desativa_as_subscricoes():
    subscrever(SUB_A, "paragem", "P1")
    subscrever(SUB_B, "paragem", "P2")
    tratar(rede("paragem_desativada", paragem_id="P1"))
    assert textos(SUB_A) == ["Paragem P1 desativada"]
    ativas = {s["alvo_id"]: s["ativa"] for s in dados.SUBSCRICOES}
    assert ativas == {"P1": False, "P2": True}
    # Uma subscrição inativa já não recebe nada
    tratar(perturbacao("paragem", "P1"))
    assert textos(SUB_A) == ["Paragem P1 desativada"]


def test_rf60_desativar_a_linha_desativa_as_subscricoes_da_linha():
    subscrever(SUB_A, "linha", "L1")
    tratar(rede("linha_desativada", linha_id="L1"))
    assert textos(SUB_A) == ["Linha L1 desativada"]
    assert dados.SUBSCRICOES[0]["ativa"] is False


def test_rf60_subscricao_inativa_nao_recebe_notificacoes():
    subscrever(SUB_A, "linha", "L1")
    dados.SUBSCRICOES[0]["ativa"] = False
    tratar(perturbacao("linha", "L1"))
    assert dados.NOTIFICACOES == []


def test_rf60_core_em_baixo_nao_confirma_a_mensagem_e_nao_grava_nada():
    subscrever(SUB_A, "paragem", "P1")
    core = CoreFalso(erro=clientecore.CoreIndisponivel("tempo"))
    canal = CanalFalso()
    with pytest.raises(clientecore.CoreIndisponivel):
        consumidor.Consumidor("amqp://x", core=core).tratar(canal, 1, perturbacao("paragem", "P1"))
    assert canal.acks == []
    assert dados.NOTIFICACOES == []
    # Quando o Core volta, a mesma mensagem é tratada
    tratar(perturbacao("paragem", "P1"), CoreFalso())
    assert textos(SUB_A) == ["Perturbação na paragem P1"]


# --- Core: o cliente HTTP ---


class RespostaFalsa:
    def __init__(self, corpo):
        self.corpo = corpo

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return self.corpo


def test_rf60_cliente_core_le_as_linhas_da_paragem(monkeypatch):
    monkeypatch.setenv("CORE_URL", "http://core:8000/")
    vistos = []

    def abrir(pedido, timeout):
        vistos.append((pedido.full_url, timeout, pedido.get_header("X-correlation-id")))
        return RespostaFalsa(b'{"id": "P1", "linhas": [{"id": "L1"}, {"id": "L2"}]}')

    monkeypatch.setattr(clientecore.urllib.request, "urlopen", abrir)
    assert clientecore.linhas_da_paragem("P1", "corr-9") == ["L1", "L2"]
    assert vistos == [("http://core:8000/paragens/P1", 5, "corr-9")]


def test_rf60_cliente_core_le_as_viagens_da_linha(monkeypatch):
    monkeypatch.setenv("CORE_URL", "http://core:8000")
    monkeypatch.setattr(
        clientecore.urllib.request,
        "urlopen",
        lambda pedido, timeout: RespostaFalsa(b'{"viagens": [{"id": "V1"}, {"id": "V2"}]}'),
    )
    assert clientecore.viagens_da_linha("L1") == ["V1", "V2"]


def _erro_http(codigo):
    return urllib.error.HTTPError("http://core", codigo, "x", {}, None)


def test_rf60_cliente_core_404_e_lista_vazia_mas_outros_erros_sobem(monkeypatch):
    monkeypatch.setenv("CORE_URL", "http://core:8000")

    def abrir_404(pedido, timeout):
        raise _erro_http(404)

    monkeypatch.setattr(clientecore.urllib.request, "urlopen", abrir_404)
    assert clientecore.linhas_da_paragem("P1") == []
    for erro in (_erro_http(503), TimeoutError(), ConnectionRefusedError()):

        def abrir(pedido, timeout, erro=erro):
            raise erro

        monkeypatch.setattr(clientecore.urllib.request, "urlopen", abrir)
        with pytest.raises(clientecore.CoreIndisponivel):
            clientecore.linhas_da_paragem("P1")


def test_rf60_cliente_core_sem_configuracao_ou_resposta_estranha_da_indisponivel(monkeypatch):
    monkeypatch.delenv("CORE_URL", raising=False)
    with pytest.raises(clientecore.CoreIndisponivel):
        clientecore.linhas_da_paragem("P1")
    monkeypatch.setenv("CORE_URL", "http://core:8000")
    for corpo in (b"isto nao e json", b'{"sem_linhas": 1}'):
        monkeypatch.setattr(
            clientecore.urllib.request, "urlopen", lambda pedido, timeout, c=corpo: RespostaFalsa(c)
        )
        with pytest.raises(clientecore.CoreIndisponivel):
            clientecore.linhas_da_paragem("P1")


def test_rf60_cliente_core_nao_pede_ids_fora_do_formato(monkeypatch):
    monkeypatch.setenv("CORE_URL", "http://core:8000")
    monkeypatch.setattr(
        clientecore.urllib.request,
        "urlopen",
        lambda *a, **k: pytest.fail("não devia ir ao Core"),
    )
    assert clientecore.linhas_da_paragem("../x") == []
    assert clientecore.viagens_da_linha("a b") == []


# --- RF-61: preferências ---


def test_rf61_sem_preferencias_usa_o_canal_app_e_todos_os_tipos():
    subscrever(SUB_A, "linha", "L1")
    tratar(perturbacao("linha", "L1"))
    tratar(horario(linha_id="L1"))
    tratar(rede("linha_alterada", linha_id="L1"))
    assert [(n["canal"], n["tipo_evento"]) for n in dados.NOTIFICACOES] == [
        ("app", "perturbacao"),
        ("app", "horario"),
        ("app", "rede"),
    ]


def test_rf61_so_os_tipos_de_evento_escolhidos():
    subscrever(SUB_A, "linha", "L1")
    repositorio.guardar_preferencias(SUB_A, ["app"], ["horario"])
    tratar(perturbacao("linha", "L1"))
    tratar(rede("linha_alterada", linha_id="L1"))
    assert dados.NOTIFICACOES == []
    tratar(horario(linha_id="L1"))
    assert textos(SUB_A) == ["Horário alterado na linha L1"]


def test_rf61_so_os_canais_escolhidos_e_o_email_e_simulado():
    subscrever(SUB_A, "linha", "L1")
    subscrever(SUB_B, "linha", "L1")
    repositorio.guardar_preferencias(SUB_A, ["email"], ["perturbacao"])
    repositorio.guardar_preferencias(SUB_B, ["app", "email"], ["perturbacao"])
    tratar(perturbacao("linha", "L1"))
    registadas = {(n["passageiro_id"], n["canal"]): n["estado"] for n in dados.NOTIFICACOES}
    assert registadas == {
        (SUB_A, "email"): "simulado",
        (SUB_B, "app"): "entregue",
        (SUB_B, "email"): "simulado",
    }


def test_rf61_o_email_nunca_guarda_enderecos():
    subscrever(SUB_A, "linha", "L1")
    repositorio.guardar_preferencias(SUB_A, ["email"], ["perturbacao"])
    tratar(perturbacao("linha", "L1"))
    assert set(dados.NOTIFICACOES[0]) == {
        "id",
        "passageiro_id",
        "id_evento",
        "canal",
        "tipo_evento",
        "texto",
        "estado",
        "criada_em",
    }


def test_rf61_o_canal_de_envio_e_chamado_so_nas_notificacoes_novas(monkeypatch):
    from app import envio

    enviados = []
    monkeypatch.setattr(
        envio.CanalApp, "enviar", lambda self, passageiro_id, texto: enviados.append(texto)
    )
    subscrever(SUB_A, "linha", "L1")
    corpo = perturbacao("linha", "L1")
    tratar(corpo)
    tratar(corpo)
    assert enviados == ["Perturbação na linha L1"]


# --- RF-62: uma só por passageiro, evento e canal ---


def test_rf62_evento_repetido_nao_cria_outra_notificacao():
    subscrever(SUB_A, "linha", "L1")
    subscrever(SUB_A, "viagem", "V1")  # duas subscrições afetadas: ainda uma só notificação
    repositorio.guardar_preferencias(SUB_A, ["app", "email"], ["perturbacao"])
    corpo = perturbacao("linha", "L1")
    assert tratar(corpo, CoreFalso(viagens={"L1": ["V1"]})) == [1]
    assert tratar(corpo, CoreFalso(viagens={"L1": ["V1"]})) == [1]
    assert sorted(n["canal"] for n in dados.NOTIFICACOES) == ["app", "email"]


def test_rf62_eventos_diferentes_geram_notificacoes_diferentes():
    subscrever(SUB_A, "linha", "L1")
    tratar(perturbacao("linha", "L1"))
    tratar(perturbacao("linha", "L1"))
    assert len(dados.NOTIFICACOES) == 2


# --- Mensagens que não se tratam ---


@pytest.mark.parametrize(
    "corpo",
    [
        b"isto nao e json",
        b"[1, 2]",
        json.dumps({"tipo": "Outro", "versao": 1}).encode(),
        perturbacao("linha", "L1").replace(b'"versao": 1', b'"versao": 2'),
        perturbacao("linha", "L1").replace(b'"versao": 1', b'"versao": true'),
        perturbacao("linha", "L1").replace(b"-", b"_"),
        mensagem("PerturbacaoAlterada", "texto"),
        perturbacao("linha", "L 1"),
        perturbacao("linha", "L1", "apagada"),
        horario("viagem_apagada"),
        horario(viagem_id="x y"),
        rede("paragem_desativada"),
        rede("coisa_estranha", paragem_id="P1"),
    ],
)
def test_rf60_mensagem_invalida_ou_de_versao_desconhecida_e_confirmada_sem_notificar(corpo, caplog):
    subscrever(SUB_A, "linha", "L1")
    with caplog.at_level(logging.WARNING):
        assert tratar(corpo) == [1]
    assert dados.NOTIFICACOES == []
    assert any(r.message == "evento das notificações ignorado" for r in caplog.records)


def test_rf60_logs_do_consumidor_sem_dados_pessoais(caplog):
    subscrever(SUB_A, "linha", "L1")
    repositorio.guardar_preferencias(SUB_A, ["app", "email"], ["perturbacao"])
    with caplog.at_level(logging.INFO):
        tratar(perturbacao("linha", "L1"))
        tratar(b"lixo " + SUB_A.encode())
    texto = " ".join(str(r.__dict__) for r in caplog.records)
    assert SUB_A not in texto
    assert "Perturbação na linha" not in texto


def test_rf60_leitura_do_evento_devolve_o_que_falta_resolver():
    evento = eventos.ler_evento(perturbacao("paragem", "P1"))
    assert evento.paragem_com_linhas == "P1"
    assert evento.alvos == (("paragem", "P1"),)
    evento = eventos.ler_evento(perturbacao("linha", "L1"))
    assert evento.linha_com_viagens == "L1"
    assert eventos.ler_evento(rede("linha_desativada", linha_id="L1")).desativar == ("linha", "L1")


def test_rf60_consumidor_so_arranca_com_base_e_broker(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("RABBITMQ_URL", "amqp://x")
    assert consumidor.arrancar() is None
    monkeypatch.setenv("DATABASE_URL", "postgresql://x")
    monkeypatch.delenv("RABBITMQ_URL")
    assert consumidor.arrancar() is None


def test_rf60_espera_crescente_ate_ao_maximo():
    c = consumidor.Consumidor("amqp://x", aleatorio=lambda: 0)
    esperas = []
    for falhas in (1, 2, 3, 10):
        c.falhas = falhas
        esperas.append(c._espera_depois_de_falhar())
    assert esperas == [1.0, 2.0, 4.0, 60.0]


# --- GET /notificacoes ---


def test_rf61_caixa_sem_token_da_401(jwks):
    assert cliente.get("/notificacoes").status_code == 401


def test_rf61_caixa_sem_papel_passageiro_da_403(so_staff):
    assert cliente.get("/notificacoes", headers=so_staff).status_code == 403


def test_rf61_caixa_so_mostra_as_notificacoes_do_proprio(passageiro, outro_passageiro):
    subscrever(SUB_A, "linha", "L1")
    subscrever(SUB_B, "linha", "L2")
    tratar(perturbacao("linha", "L1"))
    tratar(perturbacao("linha", "L2"))
    minhas = cliente.get("/notificacoes", headers=passageiro).json()
    dele = cliente.get("/notificacoes", headers=outro_passageiro).json()
    assert [n["texto"] for n in minhas["notificacoes"]] == ["Perturbação na linha L1"]
    assert [n["texto"] for n in dele["notificacoes"]] == ["Perturbação na linha L2"]
    assert SUB_A not in json.dumps(minhas) and SUB_B not in json.dumps(minhas)
    assert set(minhas["notificacoes"][0]) == {"id", "tipo_evento", "texto", "criada_em"}


def test_rf61_caixa_so_tem_o_canal_app(passageiro):
    subscrever(SUB_A, "linha", "L1")
    repositorio.guardar_preferencias(SUB_A, ["email"], ["perturbacao"])
    tratar(perturbacao("linha", "L1"))
    assert cliente.get("/notificacoes", headers=passageiro).json()["notificacoes"] == []


def test_rf61_caixa_mais_recentes_primeiro_e_paginada(passageiro):
    subscrever(SUB_A, "linha", "L1")
    for _ in range(3):
        tratar(perturbacao("linha", "L1"))
    ids = [n["id"] for n in dados.NOTIFICACOES]
    primeira = cliente.get("/notificacoes?limite=2", headers=passageiro).json()
    assert [n["id"] for n in primeira["notificacoes"]] == [ids[2], ids[1]]
    assert (primeira["pagina"], primeira["limite"], primeira["tem_seguinte"]) == (1, 2, True)
    segunda = cliente.get("/notificacoes?limite=2&pagina=2", headers=passageiro).json()
    assert [n["id"] for n in segunda["notificacoes"]] == [ids[0]]
    assert segunda["tem_seguinte"] is False


@pytest.mark.parametrize(
    "consulta",
    ["limite=0", "limite=101", "limite=x", "pagina=0", "pagina=-1", "limite=1&limite=2", "x=1"],
)
def test_rf61_caixa_com_parametros_invalidos_da_422(passageiro, consulta):
    assert cliente.get(f"/notificacoes?{consulta}", headers=passageiro).status_code == 422
