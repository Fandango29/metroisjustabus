"""RF-21 contra um PostgreSQL real: esquema (01 e 02), escritas do staff e preço pago.

Cada teste começa com o esquema recriado pelos scripts de deploy/dev/init-db-bilhetes.
"""

import threading

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.conninfo import make_conninfo

from app import dados, repositorio
from app.main import app
from app.repositorio import TipoJaExiste, TipoNaoEncontrado
from tests.integracao.base_testes import correr_script, preparar_esquema, scripts_init_db

cliente = TestClient(app)

# Base que existe em todos os servidores PostgreSQL e que não é a de testes
OUTRA_BASE = "postgres"
ESPERA_S = 15


def _novo(**campos):
    return {
        "id": "NOTURNO",
        "nome": "Noturno",
        "preco_centimos": 200,
        "validade_tipo": "minutos",
        "validade_minutos": 90,
        "viagens": 2,
        "condicoes": "Só à noite.",
        **campos,
    }


def _comprar_por_sql(base, tipo_id, preco_pago, chave="chave-1"):
    """Um bilhete já comprado (a compra pela API é da #26): o preço pago fica no bilhete."""
    return base.valor(
        "INSERT INTO bilhetes (codigo, tipo_id, passageiro_id, viagens_restantes,"
        " preco_pago_centimos, chave_idempotencia)"
        " VALUES (%s, %s, %s, %s, %s, %s) RETURNING id",
        (f"codigo-{chave}", tipo_id, "passageiro-teste", 1, preco_pago, chave),
    )


# Esquema


def test_rnf18_protecao_recusa_apagar_o_esquema_noutra_base(base):
    url_outra = make_conninfo(base.url, dbname=OUTRA_BASE)
    with psycopg.connect(url_outra, autocommit=True) as ligacao:
        ligacao.execute("CREATE TABLE IF NOT EXISTS sentinela_testes_bilhetes (id INTEGER)")
    try:
        with pytest.raises(pytest.fail.Exception, match="Recuso apagar o esquema"):
            preparar_esquema(url_outra)
        with psycopg.connect(url_outra) as ligacao:
            existe = ligacao.execute(
                "SELECT to_regclass('public.sentinela_testes_bilhetes') IS NOT NULL"
            ).fetchone()[0]
        assert existe, "a proteção deixou apagar o esquema de outra base"
    finally:
        with psycopg.connect(url_outra, autocommit=True) as ligacao:
            ligacao.execute("DROP TABLE IF EXISTS sentinela_testes_bilhetes")


def test_rf21_scripts_correm_por_ordem_do_nome():
    nomes = [script.name for script in scripts_init_db()]
    assert nomes[:2] == ["01-bilhetes.sql", "02-tipos-ilimitados-so-passes.sql"]
    assert nomes == sorted(nomes)


def test_rf21_scripts_sao_idempotentes_numa_base_com_dados(base):
    _comprar_por_sql(base, "SIMPLES", 150)
    with psycopg.connect(base.url, autocommit=True) as ligacao:
        for script in scripts_init_db():
            correr_script(ligacao, script)
    assert base.valor("SELECT count(*) FROM tipos_bilhete") == 4
    assert base.valor("SELECT count(*) FROM bilhetes") == 1
    restricoes = base.valor(
        "SELECT count(*) FROM pg_constraint WHERE conname = 'tipos_bilhete_ilimitado_so_passes'"
    )
    assert restricoes == 1


def test_rf20_dados_de_exemplo_iguais_nos_dois_modos(dois_modos):
    em_memoria, na_base = dois_modos(repositorio.obter_tipos_bilhete_ativos)
    assert em_memoria == na_base
    assert {tipo["id"] for tipo in na_base} == {t["id"] for t in dados.TIPOS_BILHETE}


@pytest.mark.parametrize(
    ("validade_tipo", "minutos", "aceite"),
    [("minutos", 60, False), ("minutos", 1439, False), ("minutos", 1440, True),
     ("mes_civil", None, True)],
)
def test_rf21_check_da_base_so_aceita_ilimitados_nos_passes(base, validade_tipo, minutos, aceite):
    inserir = (
        "INSERT INTO tipos_bilhete (id, nome, preco_centimos, validade_tipo, validade_minutos,"
        " viagens, condicoes) VALUES ('ILIMITADO', 'Ilimitado', 100, %s, %s, NULL, 'Teste')"
    )
    if aceite:
        base.sql(inserir, (validade_tipo, minutos))
        assert base.valor("SELECT count(*) FROM tipos_bilhete WHERE id = 'ILIMITADO'") == 1
    else:
        with pytest.raises(psycopg.errors.CheckViolation):
            base.sql(inserir, (validade_tipo, minutos))


# Escritas pela API


def test_rf21_criar_alterar_e_desativar_na_base(base, staff):
    resposta = cliente.post("/tipos-bilhete", json=_novo(), headers=staff)
    assert resposta.status_code == 201
    assert resposta.json() == {**_novo(), "ativo": True}
    assert cliente.post("/tipos-bilhete", json=_novo(), headers=staff).status_code == 409

    resposta = cliente.patch("/tipos-bilhete/NOTURNO", json={"preco_centimos": 250}, headers=staff)
    assert resposta.status_code == 200
    assert resposta.json()["preco_centimos"] == 250

    resposta = cliente.post("/tipos-bilhete/NOTURNO/desativar", headers=staff)
    assert resposta.status_code == 200
    assert resposta.json()["ativo"] is False
    assert cliente.post("/tipos-bilhete/NOTURNO/desativar", headers=staff).status_code == 200

    assert "NOTURNO" not in {t["id"] for t in cliente.get("/tipos-bilhete").json()}
    linha = base.sql(
        "SELECT preco_centimos, ativo, alterado_em > criado_em FROM tipos_bilhete"
        " WHERE id = 'NOTURNO'"
    )
    assert linha == [(250, False, True)]


def test_rf21_alterar_o_preco_nao_muda_o_preco_pago_dos_bilhetes(base, staff):
    bilhete_id = _comprar_por_sql(base, "SIMPLES", 150)
    resposta = cliente.patch("/tipos-bilhete/SIMPLES", json={"preco_centimos": 200}, headers=staff)
    assert resposta.status_code == 200
    assert base.valor("SELECT preco_centimos FROM tipos_bilhete WHERE id = 'SIMPLES'") == 200
    assert base.valor(
        "SELECT preco_pago_centimos FROM bilhetes WHERE id = %s", (bilhete_id,)
    ) == 150


def test_rf21_desativar_um_tipo_com_bilhetes_nao_apaga_nem_muda_os_bilhetes(base, staff):
    bilhete_id = _comprar_por_sql(base, "DEZ_VIAGENS", 1200)
    antes = base.sql("SELECT * FROM bilhetes WHERE id = %s", (bilhete_id,))
    assert cliente.post("/tipos-bilhete/DEZ_VIAGENS/desativar", headers=staff).status_code == 200
    assert base.sql("SELECT * FROM bilhetes WHERE id = %s", (bilhete_id,)) == antes
    assert base.valor("SELECT ativo FROM tipos_bilhete WHERE id = 'DEZ_VIAGENS'") is False
    assert base.valor("SELECT count(*) FROM tipos_bilhete") == 4
    assert "DEZ_VIAGENS" not in {t["id"] for t in cliente.get("/tipos-bilhete").json()}


def test_rf21_dados_invalidos_nao_escrevem_na_base(base, staff):
    antes = base.sql("SELECT * FROM tipos_bilhete ORDER BY id")
    for corpo in ({"viagens": None}, {"validade_tipo": "mes_civil"}, {"preco_centimos": 0}):
        resposta = cliente.patch("/tipos-bilhete/SIMPLES", json=corpo, headers=staff)
        assert resposta.status_code == 422
    resposta = cliente.post("/tipos-bilhete", json=_novo(viagens=None), headers=staff)
    assert resposta.status_code == 422
    assert base.sql("SELECT * FROM tipos_bilhete ORDER BY id") == antes


# As mesmas regras nos dois modos


@pytest.mark.parametrize(
    ("funcao", "argumentos"),
    [
        (repositorio.criar_tipo_bilhete, (_novo(),)),
        (repositorio.criar_tipo_bilhete, (_novo(id="SIMPLES"),)),
        (repositorio.criar_tipo_bilhete, (_novo(viagens=None),)),
        (repositorio.criar_tipo_bilhete, (_novo(validade_tipo="mes_civil"),)),
        (repositorio.alterar_tipo_bilhete, ("SIMPLES", {"preco_centimos": 180})),
        (repositorio.alterar_tipo_bilhete, ("SIMPLES", {"viagens": None})),
        (repositorio.alterar_tipo_bilhete, ("DIARIO", {"validade_tipo": "mes_civil"})),
        (
            repositorio.alterar_tipo_bilhete,
            ("DIARIO", {"validade_tipo": "mes_civil", "validade_minutos": None}),
        ),
        (repositorio.alterar_tipo_bilhete, ("NAO_EXISTE", {"preco_centimos": 1})),
        (repositorio.desativar_tipo_bilhete, ("MENSAL",)),
        (repositorio.desativar_tipo_bilhete, ("NAO_EXISTE",)),
    ],
)
def test_rf21_mesmo_resultado_em_memoria_e_na_base(dois_modos, funcao, argumentos):
    em_memoria, na_base = dois_modos(funcao, *argumentos)
    assert em_memoria == na_base


def test_rf21_desativar_duas_vezes_igual_nos_dois_modos(dois_modos):
    assert dois_modos(repositorio.desativar_tipo_bilhete, "SIMPLES")[1][1] is True
    em_memoria, na_base = dois_modos(repositorio.desativar_tipo_bilhete, "SIMPLES")
    assert em_memoria == na_base
    assert na_base[1] is False


def test_rf21_erros_da_base_sao_as_excecoes_do_repositorio(base):
    with pytest.raises(TipoJaExiste):
        repositorio.criar_tipo_bilhete(_novo(id="MENSAL"))
    with pytest.raises(TipoNaoEncontrado):
        repositorio.alterar_tipo_bilhete("NAO_EXISTE", {"nome": "X"})


# FOR UPDATE


def test_rf21_alterar_espera_pelo_bloqueio_de_outra_transacao(base):
    """Com o tipo bloqueado por outra transação, o PATCH espera e só depois escreve."""
    resultado = {}

    def alterar():
        resultado["tipo"] = repositorio.alterar_tipo_bilhete("SIMPLES", {"preco_centimos": 170})

    with psycopg.connect(base.url) as outra:
        outra.execute("SELECT id FROM tipos_bilhete WHERE id = 'SIMPLES' FOR UPDATE")
        fio = threading.Thread(target=alterar, daemon=True)
        fio.start()
        fio.join(1)
        assert fio.is_alive(), "o PATCH não esperou pelo bloqueio"
        assert "tipo" not in resultado
        outra.execute("UPDATE tipos_bilhete SET nome = 'Bloqueado' WHERE id = 'SIMPLES'")
        outra.commit()
    fio.join(ESPERA_S)
    assert not fio.is_alive()
    # O PATCH leu o tipo depois do commit da outra transação: o nome dela mantém-se
    assert resultado["tipo"]["nome"] == "Bloqueado"
    assert resultado["tipo"]["preco_centimos"] == 170
