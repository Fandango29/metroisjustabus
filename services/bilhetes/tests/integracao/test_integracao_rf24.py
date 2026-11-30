"""RF-24 contra um PostgreSQL real: os bilhetes do passageiro numa consulta com JOIN, isolados
pelo sub do token, com o estado calculado sem escrever na base.

Os estados que só a validação (RF-34, onda 2) produz são preparados com UPDATE, como ela deixará
a linha. O xmin de cada linha muda com qualquer escrita: compará-lo antes e depois prova que a
consulta não escreve.
"""

import itertools
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app import repositorio
from app.main import app
from app.repositorio import BilheteNaoEncontrado
from tests.conftest import SUB_PASSAGEIRO

cliente = TestClient(app)

SUB_OUTRO = "7c1e2a90-0000-4000-8000-0000000outro"
NAO_ENCONTRADO = {"detail": "Bilhete não encontrado"}
SQL_LINHAS = "SELECT xmin::text, * FROM bilhetes ORDER BY id"
_CHAVES = itertools.count(1)


@pytest.fixture
def outro(emissor):
    return emissor.cabecalhos(papeis=("passageiro",), sub=SUB_OUTRO)


def _comprar(cabecalhos, tipo_id="SIMPLES"):
    chave = f"chave-{next(_CHAVES)}"
    resposta = cliente.post(
        "/bilhetes", json={"tipo_id": tipo_id}, headers={**cabecalhos, "Idempotency-Key": chave}
    )
    assert resposta.status_code == 201, resposta.text
    return resposta.json()


def _meus(cabecalhos):
    resposta = cliente.get("/bilhetes/meus", headers=cabecalhos)
    assert resposta.status_code == 200, resposta.text
    return resposta.json()


def test_rf24_sem_bilhetes_devolve_lista_vazia_na_base(base, passageiro):
    assert _meus(passageiro) == []


def test_rf24_estados_ordem_e_tipo_vindos_da_base(base, passageiro, relogio):
    expirado = _comprar(passageiro)
    relogio.agora += timedelta(hours=2)
    ativo = _comprar(passageiro, "DEZ_VIAGENS")
    esgotado = _comprar(passageiro)
    relogio.agora += timedelta(minutes=1)
    passe = _comprar(passageiro, "MENSAL")
    base.sql(
        "UPDATE bilhetes SET primeira_validacao_em = %s, viagens_restantes = viagens_restantes - 1"
        " WHERE id IN (%s, %s)",
        (relogio.agora, ativo["id"], esgotado["id"]),
    )
    lidos = _meus(passageiro)
    assert [(b["id"], b["estado"], b["viagens_restantes"], b["tipo_nome"]) for b in lidos] == [
        (passe["id"], "emitido", None, "Passe mensal"),
        (esgotado["id"], "esgotado", 0, "Bilhete simples"),
        (ativo["id"], "ativo", 9, "Cartão de 10 viagens"),
        (expirado["id"], "expirado", 1, "Bilhete simples"),
    ]
    assert lidos[3]["inicio_validade"] == "2026-12-01T09:00:00+00:00"
    assert lidos[3]["fim_validade"] == "2026-12-01T10:00:00+00:00"
    assert (lidos[0]["inicio_validade"], lidos[0]["fim_validade"]) == (None, None)


def test_rf24_tipo_nome_e_o_atual_do_tipo_na_base(base, passageiro, staff, relogio):
    _comprar(passageiro)
    cliente.patch("/tipos-bilhete/SIMPLES", json={"nome": "Bilhete de bordo"}, headers=staff)
    assert _meus(passageiro)[0]["tipo_nome"] == "Bilhete de bordo"


def test_rf24_expirado_aparece_como_expirado_sem_escrever_na_base(base, passageiro, relogio):
    comprado = _comprar(passageiro)
    antes = base.sql(SQL_LINHAS)
    relogio.agora += timedelta(hours=1)
    assert _meus(passageiro)[0]["estado"] == "expirado"
    detalhe = cliente.get(f"/bilhetes/{comprado['id']}", headers=passageiro)
    assert detalhe.json()["estado"] == "expirado"
    assert base.sql(SQL_LINHAS) == antes  # xmin incluído: nenhuma linha foi reescrita
    assert base.valor("SELECT estado FROM bilhetes WHERE id = %s", (comprado["id"],)) == "emitido"


def test_rf24_isolamento_entre_passageiros_na_base(base, passageiro, outro, relogio):
    meu = _comprar(passageiro)
    dele = _comprar(outro, "DIARIO")
    assert [b["id"] for b in _meus(passageiro)] == [meu["id"]]
    assert [b["id"] for b in _meus(outro)] == [dele["id"]]
    resposta = cliente.get(f"/bilhetes/{dele['id']}", headers=passageiro)
    assert (resposta.status_code, resposta.json()) == (404, NAO_ENCONTRADO)
    proprio = cliente.get(f"/bilhetes/{dele['id']}", headers=outro)
    assert proprio.status_code == 200
    assert proprio.json()["codigo"] == dele["codigo"]


def test_rf24_resposta_sem_passageiro_id_nem_chave_na_base(base, passageiro, relogio):
    comprado = _comprar(passageiro)
    chave = base.valor(
        "SELECT chave_idempotencia FROM bilhetes WHERE id = %s", (comprado["id"],)
    )
    for resposta in (
        cliente.get("/bilhetes/meus", headers=passageiro),
        cliente.get(f"/bilhetes/{comprado['id']}", headers=passageiro),
    ):
        assert SUB_PASSAGEIRO not in resposta.text
        assert chave not in resposta.text


@pytest.mark.parametrize("texto", ["2147483647", "2147483648", "99999999999"])
def test_rf24_id_no_limite_do_integer_da_404_e_nao_500(base, passageiro, texto):
    resposta = cliente.get(f"/bilhetes/{texto}", headers=passageiro)
    assert (resposta.status_code, resposta.json()) == (404, NAO_ENCONTRADO)


def test_rf24_repositorio_igual_em_memoria_e_na_base(dois_modos, relogio):
    for chave, tipo_id in (("c1", "SIMPLES"), ("c2", "MENSAL"), ("c3", "DEZ_VIAGENS")):
        dois_modos(repositorio.comprar_bilhete, SUB_PASSAGEIRO, chave, tipo_id)
        relogio.agora += timedelta(minutes=1)
    dois_modos(repositorio.comprar_bilhete, SUB_OUTRO, "c1", "DIARIO")

    def sem_codigo(lidos):
        return [{k: v for k, v in b.items() if k != "codigo"} for b in lidos]

    memoria, na_base = dois_modos(repositorio.listar_bilhetes_do_passageiro, SUB_PASSAGEIRO)
    assert [b["tipo_id"] for b in na_base] == ["DEZ_VIAGENS", "MENSAL", "SIMPLES"]
    assert sem_codigo(memoria) == sem_codigo(na_base)
    assert dois_modos(repositorio.obter_bilhete_do_passageiro, SUB_OUTRO, 1) == (
        (BilheteNaoEncontrado, ""),
        (BilheteNaoEncontrado, ""),
    )
