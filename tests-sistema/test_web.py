"""Web App no ambiente de dev: a SPA e a configuração do login. Só leitura."""

import os

from apoio import URLS, obter_json


def test_web_serve_a_spa(cliente):
    resposta = cliente.get(f"{URLS['web']}/")
    assert resposta.status_code == 200
    assert resposta.headers["content-type"].startswith("text/html")
    assert '<div id="root"></div>' in resposta.text


def test_web_config_json_aponta_para_o_keycloak_de_dev(cliente):
    # Na metro-dev, o Keycloak está na porta 8080 do host da página (WEB_KEYCLOAK_URL)
    url = os.environ.get("KEYCLOAK_URL_ESPERADO", ":8080")
    assert obter_json(cliente, "web", "/config.json") == {
        "keycloak": {"url": url, "realm": "metroisjustabus", "cliente": "web"}
    }
