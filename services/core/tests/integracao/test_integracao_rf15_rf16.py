"""RF-15, RF-16: escrita da rede pelo staff no PostgreSQL (A-15, RNF-03).

Cada escrita numa transação, com o RedeAlterada no outbox; o mesmo resultado em memória e na
base (fixture dois_modos); os trincos entre escritas concorrentes; e nada escrito quando algo
falha antes do commit.
"""

import threading
import time
from datetime import date

import psycopg
import pytest

from app import dados, repositorio
from app.repositorio import Conflito, DadosInvalidos

# Tempo máximo de cada espera nos testes de concorrência: passado este tempo o teste falha
LIMITE_S = 15


def _resultado(funcao, *args):
    """O resultado da função, ou o nome da exceção (para comparar os dois modos)."""
    try:
        return funcao(*args)
    except (Conflito, DadosInvalidos, repositorio.RecursoNaoEncontrado) as erro:
        return type(erro).__name__


def _outbox(base):
    """Os dados de cada RedeAlterada do outbox, pela ordem da escrita."""
    return [
        registo[0]
        for registo in base.sql(
            "SELECT conteudo->'dados' FROM outbox WHERE tipo = 'RedeAlterada'"
            " ORDER BY criado_em, evento_id"
        )
    ]


def _outbox_em_memoria():
    return [linha["conteudo"]["dados"] for linha in dados.OUTBOX if linha["tipo"] == "RedeAlterada"]


def _paragem_na_base(base, paragem_id):
    return base.sql("SELECT id, nome, ativa FROM paragens WHERE id = %s", (paragem_id,))


def _desativar_linha_nos_dois_modos(base, linha_id):
    base.sql("UPDATE linhas SET ativa = FALSE WHERE id = %s", (linha_id,))
    dados.LINHAS = [{**li, "ativa": li["ativa"] and li["id"] != linha_id} for li in dados.LINHAS]


def _esperar_que_fique_bloqueada(base, pid_que_bloqueia):
    """Espera, no máximo LIMITE_S, que uma ligação fique à espera do bloqueio do pid dado."""
    limite = time.monotonic() + LIMITE_S
    while time.monotonic() < limite:
        bloqueadas = base.valor(
            "SELECT count(*) FROM pg_stat_activity"
            " WHERE wait_event_type = 'Lock' AND %s = ANY(pg_blocking_pids(pid))",
            (pid_que_bloqueia,),
        )
        if bloqueadas:
            return
        time.sleep(0.05)
    pytest.fail(f"Nenhuma escrita ficou à espera do bloqueio em {LIMITE_S} s", pytrace=False)


def _contra_outra_transacao(base, comandos, escrita):
    """Corre os comandos numa transação que fica aberta, corre `escrita` numa thread, espera
    que ela fique bloqueada por essa transação e só então faz commit.

    Devolve o resultado da escrita (ou o nome da exceção). A ligação fecha-se sempre (o
    rollback liberta a thread), mesmo se o teste falhar a meio.
    """
    resultado = {}

    def correr():
        resultado["valor"] = _resultado(escrita)

    ligacao = psycopg.connect(base.url)
    try:
        for sql, parametros in comandos:
            ligacao.execute(sql, parametros)
        fio = threading.Thread(target=correr, daemon=True)
        fio.start()
        _esperar_que_fique_bloqueada(base, ligacao.info.backend_pid)
        ligacao.commit()
        fio.join(LIMITE_S)
        if fio.is_alive():
            pytest.fail(f"A escrita não terminou em {LIMITE_S} s", pytrace=False)
    finally:
        ligacao.close()
    return resultado["valor"]


@pytest.fixture
def falha_antes_do_commit(monkeypatch):
    """O evento é escrito no outbox e a seguir a escrita falha, ainda dentro da transação."""
    original = repositorio._depois_de_alterar_rede

    def escrever_e_falhar(*args, **kwargs):
        original(*args, **kwargs)
        raise RuntimeError("falha simulada antes do commit")

    monkeypatch.setattr(repositorio, "_depois_de_alterar_rede", escrever_e_falhar)


# ---- RF-15: paragens ----


def test_rf15_criar_paragem_igual_nos_dois_modos(dois_modos, base):
    memoria, bd = dois_modos(repositorio.criar_paragem, {"id": "P10", "nome": "Mercado"})
    assert memoria == bd == {"id": "P10", "nome": "Mercado", "ativa": True}
    memoria, bd = dois_modos(repositorio.obter_paragem, "P10")
    assert memoria == bd == {"id": "P10", "nome": "Mercado", "linhas": []}
    esperado = {"acao": "paragem_criada", "paragem_id": "P10", "linha_id": None, "campos": ["nome"]}
    assert _outbox(base) == _outbox_em_memoria() == [esperado]


def test_rf15_criar_paragem_com_id_repetido_nao_escreve(dois_modos, base):
    memoria, bd = dois_modos(
        _resultado, repositorio.criar_paragem, {"id": "P01", "nome": "Outra"}
    )
    assert memoria == bd == "Conflito"
    assert _paragem_na_base(base, "P01") == [("P01", "Estação Central", True)]
    assert _outbox(base) == _outbox_em_memoria() == []


def test_rf15_alterar_paragem_igual_nos_dois_modos(dois_modos, base):
    memoria, bd = dois_modos(repositorio.alterar_paragem, "P02", {"nome": "Praça Nova"})
    assert memoria == bd == ({"id": "P02", "nome": "Praça Nova", "ativa": True}, True)
    for linha_id in ("L1", "L2"):
        memoria, bd = dois_modos(repositorio.obter_paragens, linha_id)
        assert [dict(p) for p in bd] == memoria
        assert {p["id"]: p["nome"] for p in bd}["P02"] == "Praça Nova"
    # O mesmo nome: nada muda e não há evento
    memoria, bd = dois_modos(repositorio.alterar_paragem, "P02", {"nome": "Praça Nova"})
    assert memoria == bd == ({"id": "P02", "nome": "Praça Nova", "ativa": True}, False)
    esperado = {
        "acao": "paragem_alterada",
        "paragem_id": "P02",
        "linha_id": None,
        "campos": ["nome"],
    }
    assert _outbox(base) == _outbox_em_memoria() == [esperado]


def test_rf15_alterar_paragem_inexistente_nos_dois_modos(dois_modos, base):
    memoria, bd = dois_modos(_resultado, repositorio.alterar_paragem, "P99", {"nome": "X"})
    assert memoria == bd == "RecursoNaoEncontrado"
    memoria, bd = dois_modos(_resultado, repositorio.desativar_paragem, "P99")
    assert memoria == bd == "RecursoNaoEncontrado"
    assert _outbox(base) == []


def test_rf15_desativar_paragem_numa_linha_ativa_da_conflito_nos_dois_modos(dois_modos, base):
    memoria, bd = dois_modos(_resultado, repositorio.desativar_paragem, "P01")
    assert memoria == bd == "Conflito"
    assert _paragem_na_base(base, "P01") == [("P01", "Estação Central", True)]
    assert _outbox(base) == _outbox_em_memoria() == []


def test_rf15_desativar_paragem_so_de_linhas_inativas_nos_dois_modos(dois_modos, base):
    _desativar_linha_nos_dois_modos(base, "L1")
    memoria, bd = dois_modos(repositorio.desativar_paragem, "P01")
    assert memoria == bd == ({"id": "P01", "nome": "Estação Central", "ativa": False}, True)
    # Idempotente: a segunda não escreve nem gera evento
    memoria, bd = dois_modos(repositorio.desativar_paragem, "P01")
    assert memoria == bd == ({"id": "P01", "nome": "Estação Central", "ativa": False}, False)
    memoria, bd = dois_modos(repositorio.obter_paragem, "P01")
    assert memoria == bd == {"id": "P01", "nome": "Estação Central", "linhas": []}
    # A P02 também está na L2, que continua ativa
    memoria, bd = dois_modos(_resultado, repositorio.desativar_paragem, "P02")
    assert memoria == bd == "Conflito"
    esperado = {
        "acao": "paragem_desativada",
        "paragem_id": "P01",
        "linha_id": None,
        "campos": ["ativa"],
    }
    assert _outbox(base) == _outbox_em_memoria() == [esperado]


def test_rf15_perturbacao_nova_numa_paragem_inativa_da_422_na_base(base):
    _desativar_linha_nos_dois_modos(base, "L1")
    repositorio.desativar_paragem("P03")
    nova = {
        "tipo": "outro",
        "ambito": "paragem",
        "elemento_id": "P03",
        "descricao": "Abrigo partido",
        "inicio": repositorio._agora_utc(),
        "fim_previsto": None,
        "atraso_min": None,
        "paragens_nao_servidas": [],
    }
    with pytest.raises(DadosInvalidos, match="A paragem do âmbito não existe"):
        repositorio.registar_perturbacao(nova)
    periodo = {**nova, "tipo": "desvio", "ambito": "periodo", "elemento_id": None}
    with pytest.raises(DadosInvalidos, match="paragens existentes"):
        repositorio.registar_perturbacao({**periodo, "paragens_nao_servidas": ["P03"]})
    # A perturbação de exemplo da P03 (id 4) continua lá, com o mesmo elemento
    assert base.valor("SELECT elemento_id FROM perturbacoes WHERE id = 4") == "P03"


def test_rf15_falha_antes_do_commit_nao_deixa_nada(base, falha_antes_do_commit):
    with pytest.raises(RuntimeError):
        repositorio.criar_paragem({"id": "P10", "nome": "Mercado"})
    with pytest.raises(RuntimeError):
        repositorio.alterar_paragem("P02", {"nome": "Praça Nova"})
    assert _paragem_na_base(base, "P10") == []
    assert _paragem_na_base(base, "P02") == [("P02", "Praça da República", True)]
    assert base.valor("SELECT count(*) FROM outbox") == 0


def test_rnf03_criar_a_mesma_paragem_ao_mesmo_tempo_da_conflito_sem_erro(base):
    resultado = _contra_outra_transacao(
        base,
        [("INSERT INTO paragens (id, nome) VALUES (%s, %s)", ("P10", "Da outra"))],
        lambda: repositorio.criar_paragem({"id": "P10", "nome": "Mercado"}),
    )
    assert resultado == "Conflito"
    assert _paragem_na_base(base, "P10") == [("P10", "Da outra", True)]
    assert _outbox(base) == []


# ---- RF-16: linhas e sequência ----

L9 = {"id": "L9", "nome": "Circular", "paragens": ["P01", "P04", "P05"]}
SEQUENCIA_L9 = [
    {"id": "P01", "nome": "Estação Central", "ordem": 1},
    {"id": "P04", "nome": "Universidade", "ordem": 2},
    {"id": "P05", "nome": "Praia", "ordem": 3},
]


def _sequencia_na_base(base, linha_id):
    return base.sql(
        "SELECT paragem_id, ordem FROM linha_paragens WHERE linha_id = %s ORDER BY ordem",
        (linha_id,),
    )


def _evento(acao, linha_id, *campos):
    return {"acao": acao, "paragem_id": None, "linha_id": linha_id, "campos": list(campos)}


def _normalizar(resultado):
    """(linha, mudou) ou linha, com as linhas da base (dict_row) como dicionários simples."""
    if isinstance(resultado, tuple):
        linha, mudou = resultado
        return _normalizar(linha), mudou
    if isinstance(resultado, dict):
        return {**resultado, "paragens": [dict(p) for p in resultado["paragens"]]}
    return resultado


def test_rf16_criar_linha_igual_nos_dois_modos(dois_modos, base):
    memoria, bd = dois_modos(repositorio.criar_linha, L9)
    assert _normalizar(memoria) == _normalizar(bd)
    assert _normalizar(bd) == {
        "id": "L9",
        "nome": "Circular",
        "ativa": True,
        "paragens": SEQUENCIA_L9,
    }
    assert _sequencia_na_base(base, "L9") == [("P01", 1), ("P04", 2), ("P05", 3)]
    memoria, bd = dois_modos(repositorio.obter_paragens, "L9")
    assert memoria == [dict(p) for p in bd] == SEQUENCIA_L9
    memoria, bd = dois_modos(repositorio.obter_linhas)
    assert memoria == bd
    assert _outbox(base) == _outbox_em_memoria() == [
        _evento("linha_criada", "L9", "nome", "paragens")
    ]


@pytest.mark.parametrize(
    ("nova", "erro"),
    [
        ({**L9, "id": "L1"}, "Conflito"),
        ({**L9, "paragens": ["P01", "P99"]}, "DadosInvalidos"),
    ],
)
def test_rf16_criar_linha_invalida_nao_escreve_nos_dois_modos(dois_modos, base, nova, erro):
    memoria, bd = dois_modos(_resultado, repositorio.criar_linha, nova)
    assert memoria == bd == erro
    assert base.valor("SELECT count(*) FROM linhas") == 2
    assert _sequencia_na_base(base, "L1") == [("P01", 1), ("P02", 2), ("P03", 3)]
    assert _outbox(base) == _outbox_em_memoria() == []


def test_rf16_criar_linha_com_paragem_inativa_nos_dois_modos(dois_modos, base):
    dois_modos(repositorio.criar_paragem, {"id": "P10", "nome": "Mercado"})
    dois_modos(repositorio.desativar_paragem, "P10")
    nova = {**L9, "paragens": ["P01", "P10"]}
    memoria, bd = dois_modos(_resultado, repositorio.criar_linha, nova)
    assert memoria == bd == "DadosInvalidos"
    assert _sequencia_na_base(base, "L9") == []


def test_rf16_alterar_e_desativar_linha_iguais_nos_dois_modos(dois_modos, base):
    memoria, bd = dois_modos(repositorio.alterar_linha, "L2", {"nome": "Universidade - Mar"})
    assert _normalizar(memoria) == _normalizar(bd)
    assert bd[0]["nome"] == "Universidade - Mar"
    assert bd[1] is True
    memoria, bd = dois_modos(repositorio.alterar_linha, "L2", {"nome": "Universidade - Mar"})
    assert memoria[1] is bd[1] is False
    memoria, bd = dois_modos(repositorio.desativar_linha, "L2")
    assert _normalizar(memoria) == _normalizar(bd)
    assert (bd[0]["ativa"], bd[1]) == (False, True)
    memoria, bd = dois_modos(repositorio.desativar_linha, "L2")
    assert (memoria[1], bd[1]) == (False, False)
    # A linha inativa sai das consultas, mas as viagens continuam na base
    memoria, bd = dois_modos(repositorio.obter_horario, "L2", date(2099, 1, 7))
    assert memoria is bd is None
    assert base.valor("SELECT count(*) FROM viagens WHERE linha_id = 'L2' AND ativa") == 6
    assert _outbox(base) == _outbox_em_memoria() == [
        _evento("linha_alterada", "L2", "nome"),
        _evento("linha_desativada", "L2", "ativa"),
    ]


def test_rf16_linha_inexistente_nos_dois_modos(dois_modos, base):
    for funcao, args in (
        (repositorio.alterar_linha, ("L99", {"nome": "X"})),
        (repositorio.desativar_linha, ("L99",)),
        (repositorio.substituir_sequencia, ("L99", ["P01", "P02"])),
    ):
        memoria, bd = dois_modos(_resultado, funcao, *args)
        assert memoria == bd == "RecursoNaoEncontrado"
    assert _outbox(base) == []


def test_rf16_substituir_sequencia_igual_nos_dois_modos(dois_modos, base):
    dois_modos(repositorio.criar_linha, L9)
    memoria, bd = dois_modos(repositorio.substituir_sequencia, "L9", ["P05", "P02", "P03"])
    assert _normalizar(memoria) == _normalizar(bd)
    assert bd[1] is True
    assert _sequencia_na_base(base, "L9") == [("P05", 1), ("P02", 2), ("P03", 3)]
    memoria, bd = dois_modos(repositorio.obter_paragem, "P01")
    assert memoria == bd
    assert [li["id"] for li in bd["linhas"]] == ["L1"]
    # A mesma sequência: nada muda e não há evento
    memoria, bd = dois_modos(repositorio.substituir_sequencia, "L9", ["P05", "P02", "P03"])
    assert (memoria[1], bd[1]) == (False, False)
    assert _outbox(base) == _outbox_em_memoria() == [
        _evento("linha_criada", "L9", "nome", "paragens"),
        _evento("sequencia_alterada", "L9", "paragens"),
    ]


def test_rf16_sequencia_de_linha_com_viagens_da_conflito_nos_dois_modos(dois_modos, base):
    memoria, bd = dois_modos(_resultado, repositorio.substituir_sequencia, "L1", ["P01", "P03"])
    assert memoria == bd == "Conflito"
    assert _sequencia_na_base(base, "L1") == [("P01", 1), ("P02", 2), ("P03", 3)]
    # Também só com viagens inativas
    base.sql("UPDATE viagens SET ativa = FALSE WHERE linha_id = 'L2'")
    with pytest.raises(Conflito):
        repositorio.substituir_sequencia("L2", ["P04", "P05"])
    assert _outbox(base) == []


def test_rf16_falha_antes_do_commit_nao_deixa_nada(base, falha_antes_do_commit):
    with pytest.raises(RuntimeError):
        repositorio.criar_linha(L9)
    assert base.valor("SELECT count(*) FROM linhas WHERE id = 'L9'") == 0
    assert _sequencia_na_base(base, "L9") == []
    base.sql("INSERT INTO linhas (id, nome) VALUES ('L9', 'Circular')")
    base.sql(
        "INSERT INTO linha_paragens (linha_id, paragem_id, ordem)"
        " VALUES ('L9', 'P01', 1), ('L9', 'P04', 2)"
    )
    with pytest.raises(RuntimeError):
        repositorio.substituir_sequencia("L9", ["P02", "P03", "P05"])
    assert _sequencia_na_base(base, "L9") == [("P01", 1), ("P04", 2)]
    assert base.valor("SELECT count(*) FROM outbox") == 0


# ---- Trincos entre a desativação de uma paragem e as sequências ----


def test_rf15_rf16_criar_linha_espera_pela_desativacao_e_ve_a_paragem_inativa(base):
    repositorio.criar_paragem({"id": "P10", "nome": "Mercado"})
    resultado = _contra_outra_transacao(
        base,
        [
            ("SELECT id FROM paragens WHERE id = %s FOR UPDATE", ("P10",)),
            ("UPDATE paragens SET ativa = FALSE WHERE id = %s", ("P10",)),
        ],
        lambda: repositorio.criar_linha({**L9, "paragens": ["P01", "P10"]}),
    )
    assert resultado == "DadosInvalidos"
    assert _sequencia_na_base(base, "L9") == []


def test_rf15_rf16_desativar_paragem_espera_pela_linha_nova_e_ve_a_sequencia(base):
    repositorio.criar_paragem({"id": "P10", "nome": "Mercado"})
    resultado = _contra_outra_transacao(
        base,
        [
            # O que o criar_linha faz: lê as paragens com FOR SHARE e escreve a sequência
            ("SELECT id FROM paragens WHERE id = ANY(%s) FOR SHARE", (["P01", "P10"],)),
            ("INSERT INTO linhas (id, nome) VALUES (%s, %s)", ("L9", "Circular")),
            (
                "INSERT INTO linha_paragens (linha_id, paragem_id, ordem)"
                " VALUES (%s, %s, 1), (%s, %s, 2)",
                ("L9", "P01", "L9", "P10"),
            ),
        ],
        lambda: repositorio.desativar_paragem("P10"),
    )
    assert resultado == "Conflito"
    assert _paragem_na_base(base, "P10") == [("P10", "Mercado", True)]


def test_rf16_substituir_sequencia_espera_por_outra_substituicao(base):
    repositorio.criar_linha(L9)
    resultado = _contra_outra_transacao(
        base,
        [("SELECT id FROM linhas WHERE id = %s FOR UPDATE", ("L9",))],
        lambda: repositorio.substituir_sequencia("L9", ["P02", "P03"]),
    )
    linha, mudou = resultado
    assert mudou is True
    assert _sequencia_na_base(base, "L9") == [("P02", 1), ("P03", 2)]
    assert [p["id"] for p in linha["paragens"]] == ["P02", "P03"]
