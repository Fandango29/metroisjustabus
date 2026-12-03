"""Os scripts de deploy/dev/init-db numa base vazia, e a proteção da base de testes (issue #52).

Os dados de exemplo da base têm de ser os de app/dados.py: é isso que permite comparar o modo
com base de dados com o modo em memória nos outros testes de integração.
"""

import psycopg
import pytest
from psycopg.conninfo import make_conninfo

from app import dados
from tests.integracao.base_testes import (
    BASE_TESTES,
    confirmar_base_de_testes,
    correr_script,
    preparar_esquema,
    scripts_init_db,
)

# Base que existe em todos os servidores PostgreSQL e que não é a de testes
OUTRA_BASE = "postgres"


def test_rnf18_protecao_recusa_apagar_o_esquema_noutra_base(base):
    url_outra = make_conninfo(base.url, dbname=OUTRA_BASE)
    with psycopg.connect(url_outra, autocommit=True) as ligacao:
        ligacao.execute("CREATE TABLE IF NOT EXISTS sentinela_testes_integracao (id INTEGER)")
    try:
        with pytest.raises(pytest.fail.Exception, match="Recuso apagar o esquema"):
            preparar_esquema(url_outra)
        with psycopg.connect(url_outra) as ligacao:
            existe = ligacao.execute(
                "SELECT to_regclass('public.sentinela_testes_integracao') IS NOT NULL"
            ).fetchone()[0]
        assert existe, "a proteção deixou apagar o esquema de outra base"
    finally:
        with psycopg.connect(url_outra, autocommit=True) as ligacao:
            ligacao.execute("DROP TABLE IF EXISTS sentinela_testes_integracao")


def test_rnf18_protecao_aceita_a_base_de_testes(base):
    with psycopg.connect(base.url) as ligacao:
        confirmar_base_de_testes(ligacao)  # não falha
        assert ligacao.execute("SELECT current_database()").fetchone()[0] == BASE_TESTES


def test_rnf18_scripts_correm_por_ordem_do_nome():
    nomes = [script.name for script in scripts_init_db()]
    assert nomes == sorted(nomes)
    assert nomes[:4] == [
        "01-rede.sql",
        "02-horarios-perturbacoes.sql",
        "03-linhas-ativas.sql",
        "04-paragens-ativas.sql",
    ]


def test_rnf18_scripts_criam_as_tabelas_numa_base_vazia(base):
    tabelas = {
        linha[0]
        for linha in base.sql(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'"
        )
    }
    assert tabelas == {
        "linhas",
        "paragens",
        "linha_paragens",
        "tipos_dia",
        "calendario_excecoes",
        "viagens",
        "viagem_horas",
        "perturbacoes",
        "perturbacao_paragens_nao_servidas",
        "outbox",
        "ocupacao_viagens",
        "eventos_processados",
    }


def test_a15_script_03_acrescenta_linhas_ativa_por_omissao_verdadeiro(base):
    [(tipo, nulo, omissao)] = base.sql(
        """
        SELECT data_type, is_nullable, column_default
        FROM information_schema.columns
        WHERE table_name = 'linhas' AND column_name = 'ativa'
        """
    )
    assert (tipo, nulo, omissao) == ("boolean", "NO", "true")


def test_rf15_script_04_acrescenta_paragens_ativa_por_omissao_verdadeiro(base):
    [(tipo, nulo, omissao)] = base.sql(
        """
        SELECT data_type, is_nullable, column_default
        FROM information_schema.columns
        WHERE table_name = 'paragens' AND column_name = 'ativa'
        """
    )
    assert (tipo, nulo, omissao) == ("boolean", "NO", "true")


def test_rf01_rf02_rede_de_exemplo_igual_a_da_memoria(base):
    linhas = base.sql("SELECT id, nome, ativa FROM linhas ORDER BY id")
    assert linhas == [(li["id"], li["nome"], li["ativa"]) for li in dados.LINHAS]
    paragens = base.sql("SELECT id, nome, ativa FROM paragens ORDER BY id")
    assert paragens == [(p["id"], p["nome"], p["ativa"]) for p in dados.PARAGENS]
    percursos = base.sql(
        "SELECT linha_id, paragem_id, ordem FROM linha_paragens ORDER BY linha_id, ordem"
    )
    assert percursos == [
        (linha_id, p["id"], p["ordem"])
        for linha_id, paragens_da_linha in sorted(dados.PARAGENS_POR_LINHA.items())
        for p in paragens_da_linha
    ]


def test_a07_tipos_de_dia_e_calendario_iguais_aos_da_memoria(base):
    tipos = base.sql("SELECT id, nome FROM tipos_dia ORDER BY id")
    assert tipos == sorted((t["id"], t["nome"]) for t in dados.TIPOS_DIA)
    excecoes = base.sql("SELECT data, tipo_dia_id FROM calendario_excecoes ORDER BY data")
    assert excecoes == sorted(dados.CALENDARIO_EXCECOES.items())


def test_rf04_viagens_e_horas_iguais_as_da_memoria(base):
    viagens = base.sql(
        "SELECT id, linha_id, tipo_dia_id, partida_min, capacidade, ativa FROM viagens ORDER BY id"
    )
    assert viagens == sorted(
        (v["id"], v["linha_id"], v["tipo_dia_id"], v["partida_min"], v["capacidade"], v["ativa"])
        for v in dados.VIAGENS
    )
    horas = base.sql(
        """
        SELECT vh.viagem_id, vh.ordem, lp.paragem_id, vh.minutos
        FROM viagem_horas vh
        JOIN linha_paragens lp ON lp.linha_id = vh.linha_id AND lp.ordem = vh.ordem
        """
    )
    assert sorted(horas) == sorted(
        (v["id"], h["ordem"], h["paragem_id"], h["minutos"])
        for v in dados.VIAGENS
        for h in v["horas"]
    )


def test_rf08_perturbacoes_de_exemplo_iguais_as_da_memoria(base):
    colunas = (
        "id",
        "tipo",
        "ambito",
        "elemento_id",
        "descricao",
        "inicio",
        "fim_previsto",
        "encerrada_em",
        "atraso_min",
        "criada_em",
        "alterada_em",
    )
    perturbacoes = base.sql(f"SELECT {', '.join(colunas)} FROM perturbacoes ORDER BY id")
    assert perturbacoes == [tuple(p[c] for c in colunas) for p in dados.PERTURBACOES]
    nao_servidas = base.sql(
        "SELECT perturbacao_id, paragem_id FROM perturbacao_paragens_nao_servidas"
        " ORDER BY perturbacao_id, paragem_id"
    )
    assert nao_servidas == [
        (p["id"], paragem_id)
        for p in dados.PERTURBACOES
        for paragem_id in p["paragens_nao_servidas"]
    ]


def test_rf10_sequencia_acertada_a_proxima_perturbacao_e_a_6(base):
    proxima = base.valor(
        "INSERT INTO perturbacoes (tipo, ambito, descricao, inicio)"
        " VALUES ('outro', 'periodo', 'teste', now()) RETURNING id"
    )
    assert proxima == max(p["id"] for p in dados.PERTURBACOES) + 1 == 6


def test_rf13_outbox_comeca_vazia(base):
    assert base.valor("SELECT count(*) FROM outbox") == len(dados.OUTBOX) == 0


def _contagens(base):
    tabelas = (
        "tipos_dia",
        "calendario_excecoes",
        "viagens",
        "viagem_horas",
        "perturbacoes",
        "perturbacao_paragens_nao_servidas",
    )
    return {tabela: base.valor(f"SELECT count(*) FROM {tabela}") for tabela in tabelas}


def test_rnf18_scripts_02_a_05_voltam_a_correr_sem_duplicar(base):
    antes = _contagens(base)
    scripts = {script.name: script for script in scripts_init_db()}
    with psycopg.connect(base.url, autocommit=True) as ligacao:
        for nome in (
            "02-horarios-perturbacoes.sql",
            "03-linhas-ativas.sql",
            "04-paragens-ativas.sql",
            "05-lotacao.sql",
        ):
            correr_script(ligacao, scripts[nome])
    assert _contagens(base) == antes
