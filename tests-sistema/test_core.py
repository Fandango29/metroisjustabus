"""Consultas públicas do Core no ambiente de dev (RF-01 a RF-04, RF-12). Só leitura."""

import re

import pytest

from apoio import URLS, obter_json

_DATA = re.compile(r"\d{4}-\d{2}-\d{2}")


@pytest.fixture(scope="module")
def linhas(cliente):
    return obter_json(cliente, "core", "/linhas")


@pytest.fixture(scope="module")
def linha_id(linhas):
    assert linhas, "a rede de dev não tem linhas"
    return linhas[0]["id"]


@pytest.fixture(scope="module")
def paragens(cliente, linha_id):
    return obter_json(cliente, "core", f"/linhas/{linha_id}/paragens")


def test_rf01_linhas_da_rede(linhas):
    assert isinstance(linhas, list) and linhas
    for linha in linhas:
        assert isinstance(linha["id"], str) and linha["id"]
        assert isinstance(linha["nome"], str) and linha["nome"]


def test_rf02_paragens_de_uma_linha(paragens):
    assert isinstance(paragens, list) and paragens
    for paragem in paragens:
        assert isinstance(paragem["id"], str) and paragem["id"]
        assert isinstance(paragem["nome"], str) and paragem["nome"]


def test_rf03_paragem_e_linhas_que_a_servem(cliente, linhas, linha_id, paragens):
    primeira = paragens[0]["id"]
    paragem = obter_json(cliente, "core", f"/paragens/{primeira}")
    assert paragem["id"] == primeira
    servidas = [linha["id"] for linha in paragem["linhas"]]
    assert linha_id in servidas
    assert set(servidas) <= {linha["id"] for linha in linhas}


def test_rf04_horario_de_uma_linha(cliente, linha_id):
    horario = obter_json(cliente, "core", f"/linhas/{linha_id}/horario")
    assert horario["linha_id"] == linha_id
    assert _DATA.fullmatch(horario["data"])
    assert horario["tipo_dia"]["id"]
    assert isinstance(horario["viagens"], list)


def test_rf02_linha_inexistente_da_404(cliente):
    resposta = cliente.get(f"{URLS['core']}/linhas/inexistente-sistema/paragens")
    assert resposta.status_code == 404


def test_rf12_perturbacoes_so_ativas_e_planeadas(cliente):
    perturbacoes = obter_json(cliente, "core", "/perturbacoes")
    assert isinstance(perturbacoes, list)
    for perturbacao in perturbacoes:
        assert perturbacao["estado"] in {"ativa", "planeada"}
        # Representação pública: sem os campos internos do backoffice
        assert not {"criada_em", "alterada_em", "encerrada_em"} & perturbacao.keys()
