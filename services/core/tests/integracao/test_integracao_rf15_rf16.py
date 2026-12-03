"""RF-15, RF-16: escrita da rede pelo staff no PostgreSQL (A-15, RNF-03).

Cada escrita numa transação, com o RedeAlterada no outbox; o mesmo resultado em memória e na
base (fixture dois_modos); os trincos entre escritas concorrentes; e nada escrito quando algo
falha antes do commit.
"""

import threading
import time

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
    esperado = {"acao": "paragem_alterada", "paragem_id": "P02", "linha_id": None, "campos": ["nome"]}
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
