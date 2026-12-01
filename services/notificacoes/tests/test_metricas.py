"""RNF-12: métricas HTTP para o Prometheus (testes iguais nos três serviços, salvo SERVICO).

As etiquetas só podem ter o serviço, o método, o MODELO da rota e o código de estado: nunca o
caminho real, a query string nem cabeçalhos (sem IDs, códigos nem tokens; RNF-10, RNF-11).
"""

import urllib.request

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from prometheus_client import REGISTRY, generate_latest

from app import main, metricas
from app.observabilidade import MiddlewareCorrelacao

SERVICO = "notificacoes"
NOMES = ("metro_http_pedidos_total", "metro_http_erros_total", "metro_http_duracao_segundos")


def _cliente_de_teste(servico):
    """App pequena com os mesmos middlewares e pela mesma ordem do main.py de cada serviço."""
    app = FastAPI()

    @app.get("/algo/{item_id}")
    def algo(item_id: int):
        return {"id": item_id}

    @app.get("/erro")
    def erro():
        raise RuntimeError("falha simulada no teste")

    app.add_middleware(MiddlewareCorrelacao)
    app.add_middleware(metricas.MiddlewareMetricas, servico=servico)
    return TestClient(app, raise_server_exceptions=False)


def _valor(nome, **etiquetas):
    return REGISTRY.get_sample_value(nome, etiquetas) or 0.0


def _etiquetas_do_servico(servico):
    """Todas as etiquetas das amostras metro_http_* deste serviço."""
    return [
        amostra.labels
        for familia in REGISTRY.collect()
        if familia.name.startswith("metro_http_")
        for amostra in familia.samples
        if amostra.labels.get("servico") == servico
    ]


@pytest.fixture
def servidor_de_metricas():
    """Servidor de métricas numa porta livre do loopback, sempre parado no fim do teste."""
    instancia = metricas.arrancar_servidor(0, endereco="127.0.0.1")
    assert instancia is not None
    servidor, thread = instancia
    yield servidor
    metricas.parar_servidor(instancia)
    assert not thread.is_alive()


def test_rnf12_servidor_de_metricas_expoe_metrics(servidor_de_metricas):
    _cliente_de_teste("teste-servidor").get("/algo/1")
    url = f"http://127.0.0.1:{servidor_de_metricas.server_port}/metrics"
    with urllib.request.urlopen(url, timeout=15) as resposta:
        assert resposta.status == 200
        texto = resposta.read().decode("utf-8")
    for nome in NOMES:
        assert nome in texto
    assert 'servico="teste-servidor"' in texto


def test_rnf12_parar_servidor_sem_servidor_nao_falha():
    metricas.parar_servidor(None)


@pytest.mark.parametrize("porta", [None, "", "   ", "abc", "-1", "65536"])
def test_rnf12_sem_porta_valida_nao_arranca_servidor(porta):
    assert metricas.arrancar_servidor(porta) is None


def test_rnf12_porta_ocupada_nao_impede_o_arranque(servidor_de_metricas):
    ocupada = servidor_de_metricas.server_port
    assert metricas.arrancar_servidor(ocupada, endereco="127.0.0.1") is None


def test_rnf12_metrics_nao_esta_na_porta_da_api():
    cliente = TestClient(main.app)
    assert cliente.get("/metrics").status_code == 404


def test_rnf12_rota_com_id_fica_com_o_modelo():
    servico = "teste-modelo"
    cliente = _cliente_de_teste(servico)
    assert cliente.get("/algo/123").status_code == 200
    assert cliente.get("/algo/456").status_code == 200

    pedidos = _valor(
        "metro_http_pedidos_total",
        servico=servico, metodo="GET", rota="/algo/{item_id}", codigo="200",
    )
    assert pedidos == 2
    for etiquetas in _etiquetas_do_servico(servico):
        assert etiquetas["rota"] == "/algo/{item_id}"
        assert not any("123" in valor or "456" in valor for valor in etiquetas.values())


def test_rnf12_rotas_inexistentes_numa_etiqueta_unica():
    servico = "teste-inexistente"
    cliente = _cliente_de_teste(servico)
    assert cliente.get("/nao/existe/987").status_code == 404
    assert cliente.post("/outra-coisa/555").status_code == 404

    rotas = {etiquetas["rota"] for etiquetas in _etiquetas_do_servico(servico)}
    assert rotas == {metricas.ROTA_INEXISTENTE}
    assert _valor(
        "metro_http_pedidos_total",
        servico=servico, metodo="GET", rota=metricas.ROTA_INEXISTENTE, codigo="404",
    ) == 1


def test_rnf12_etiquetas_sem_authorization_nem_query_string():
    servico = "teste-segredos"
    cliente = _cliente_de_teste(servico)
    resposta = cliente.get(
        "/algo/4242?token=query-secreta-xyz&codigo=codigo-secreto-abc",
        headers={"Authorization": "Bearer token-secreto-do-cabecalho"},
    )
    assert resposta.status_code == 200

    etiquetas = _etiquetas_do_servico(servico)
    assert etiquetas
    proibidos = ("4242", "query-secreta-xyz", "codigo-secreto-abc", "token-secreto-do-cabecalho")
    for valores in etiquetas:
        for valor in valores.values():
            assert not any(proibido in valor for proibido in proibidos)
    exposicao = generate_latest(REGISTRY).decode("utf-8")
    for proibido in proibidos[1:]:
        assert proibido not in exposicao


def test_rnf12_erros_4xx_e_5xx_separados():
    servico = "teste-erros"
    cliente = _cliente_de_teste(servico)
    assert cliente.get("/algo/nao-e-numero").status_code == 422
    assert cliente.get("/nao-existe").status_code == 404
    assert cliente.get("/erro").status_code == 500
    assert cliente.get("/algo/1").status_code == 200

    def erros(classe, rota, codigo):
        return _valor(
            "metro_http_erros_total",
            servico=servico, metodo="GET", rota=rota, codigo=codigo, classe=classe,
        )

    assert erros("4xx", "/algo/{item_id}", "422") == 1
    assert erros("4xx", metricas.ROTA_INEXISTENTE, "404") == 1
    assert erros("5xx", "/erro", "500") == 1
    # Uma resposta 200 conta como pedido e nunca como erro
    assert erros("4xx", "/algo/{item_id}", "200") == 0
    assert _valor(
        "metro_http_pedidos_total",
        servico=servico, metodo="GET", rota="/algo/{item_id}", codigo="200",
    ) == 1


def test_rnf12_duracao_fica_no_histograma():
    servico = "teste-duracao"
    cliente = _cliente_de_teste(servico)
    cliente.get("/algo/1")
    cliente.get("/algo/2")
    etiquetas = {"servico": servico, "metodo": "GET", "rota": "/algo/{item_id}", "codigo": "200"}

    assert _valor("metro_http_duracao_segundos_count", **etiquetas) == 2
    assert _valor("metro_http_duracao_segundos_sum", **etiquetas) > 0
    assert _valor("metro_http_duracao_segundos_bucket", **etiquetas, le="+Inf") == 2


def test_rnf12_metodo_desconhecido_fica_em_outro():
    servico = "teste-metodo"
    cliente = _cliente_de_teste(servico)
    cliente.request("PROPFIND", "/algo/1")
    cliente.request("METODOINVENTADO", "/algo/1")

    metodos = {etiquetas["metodo"] for etiquetas in _etiquetas_do_servico(servico)}
    assert metodos == {metricas.METODO_OUTRO}


def test_rnf12_servico_regista_os_seus_pedidos():
    cliente = TestClient(main.app)
    etiquetas = {"servico": SERVICO, "metodo": "GET", "rota": "/health", "codigo": "200"}
    antes = _valor("metro_http_pedidos_total", **etiquetas)
    assert cliente.get("/health").status_code == 200
    assert _valor("metro_http_pedidos_total", **etiquetas) == antes + 1


def test_rnf12_ciclo_de_vida_arranca_e_para_o_servidor_de_metricas(monkeypatch):
    chamadas = []
    instancia = object()
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("METRICAS_PORTA", "9000")

    def arrancar(porta):
        chamadas.append(("arrancar", porta))
        return instancia

    monkeypatch.setattr(metricas, "arrancar_servidor", arrancar)
    monkeypatch.setattr(metricas, "parar_servidor", lambda i: chamadas.append(("parar", i)))

    with TestClient(main.app):
        assert chamadas == [("arrancar", "9000")]
    assert chamadas == [("arrancar", "9000"), ("parar", instancia)]
