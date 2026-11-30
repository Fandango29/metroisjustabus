"""Escritas do staff no PostgreSQL (RF-10, RF-11, RNF-03, RNF-09, A-15).

Registar, alterar e encerrar numa transação: validação das referências na base, paragens não
servidas, FOR UPDATE contra escritas concorrentes, idempotência do encerrar e rollback quando
algo falha antes do commit.
"""

import threading
import time
from datetime import UTC, datetime, timedelta

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.rows import dict_row

from app import perturbacoes, repositorio
from app.main import app

cliente = TestClient(app)

# Tempo máximo de cada espera nos testes de concorrência: passado este tempo o teste falha
LIMITE_S = 15
# Quarta-feira longínqua: o encerramento (agora) fica sempre antes das partidas desse dia
QUARTA_LONGE = "2099-01-07"


def _utc(*partes):
    return datetime(*partes, tzinfo=UTC)


def _nova(tipo, ambito, elemento_id, atraso_min=None, paragens=(), **outros):
    return {
        "tipo": tipo,
        "ambito": ambito,
        "elemento_id": elemento_id,
        "descricao": "Perturbação de teste",
        "inicio": _utc(2026, 11, 1),
        "fim_previsto": None,
        "atraso_min": atraso_min,
        "paragens_nao_servidas": list(paragens),
        **outros,
    }


def _contagens(base):
    return (
        base.valor("SELECT count(*) FROM perturbacoes"),
        base.valor("SELECT count(*) FROM perturbacao_paragens_nao_servidas"),
    )


def _paragens(base, perturbacao_id):
    return [
        linha[0]
        for linha in base.sql(
            "SELECT paragem_id FROM perturbacao_paragens_nao_servidas"
            " WHERE perturbacao_id = %s ORDER BY paragem_id",
            (perturbacao_id,),
        )
    ]


def _linha(base, perturbacao_id):
    """A linha da perturbação na base, com a versão (xmin) para saber se foi reescrita."""
    with psycopg.connect(base.url, row_factory=dict_row) as ligacao:
        return ligacao.execute(
            "SELECT *, xmin::text AS versao FROM perturbacoes WHERE id = %s", (perturbacao_id,)
        ).fetchone()


def _versoes_das_paragens(base, perturbacao_id):
    return base.sql(
        "SELECT paragem_id, xmin::text FROM perturbacao_paragens_nao_servidas"
        " WHERE perturbacao_id = %s ORDER BY paragem_id",
        (perturbacao_id,),
    )


def _sem_datas_de_registo(perturbacao):
    return {
        campo: valor
        for campo, valor in perturbacoes.representacao(perturbacao).items()
        if campo not in ("criada_em", "alterada_em", "encerrada_em")
    }


# ---- RF-10: registar ----


def test_rf10_registar_escreve_a_perturbacao_e_as_paragens(base):
    antes = datetime.now(UTC)
    perturbacao = repositorio.registar_perturbacao(
        _nova("desvio", "linha", "L2", paragens=["P05", "P02"])
    )
    assert perturbacao["id"] == 6
    assert perturbacao["encerrada_em"] is None
    assert perturbacao["criada_em"] == perturbacao["alterada_em"]
    assert abs(perturbacao["criada_em"] - antes) < timedelta(minutes=5)
    assert _paragens(base, 6) == ["P02", "P05"]
    guardada = _linha(base, 6)
    assert (guardada["tipo"], guardada["ambito"], guardada["elemento_id"]) == (
        "desvio",
        "linha",
        "L2",
    )
    assert guardada["criada_em"] == perturbacao["criada_em"]


@pytest.mark.parametrize(
    "nova",
    [
        _nova("atraso", "viagem", "L2-U-0730", atraso_min=4),
        _nova("desvio", "periodo", None, paragens=["P01", "P05"]),
        _nova("desvio", "viagem", "L2-U-0730", paragens=["P04", "P05"]),
        _nova("desvio", "paragem", "P03", paragens=["P03"]),
        _nova("cancelamento", "linha", "L1", fim_previsto=_utc(2026, 12, 31)),
    ],
)
def test_rf10_registar_da_o_mesmo_nos_dois_modos(dois_modos, nova):
    em_memoria, na_base = dois_modos(repositorio.registar_perturbacao, nova)
    assert _sem_datas_de_registo(na_base) == _sem_datas_de_registo(em_memoria)


REFERENCIAS_INVALIDAS = {
    "linha_inexistente": (_nova("outro", "linha", "L9"), "A linha do âmbito não existe"),
    "paragem_inexistente": (_nova("outro", "paragem", "P99"), "A paragem do âmbito não existe"),
    "viagem_inexistente": (_nova("outro", "viagem", "L9-X"), "A viagem do âmbito não existe"),
    "paragem_fora_da_linha": (
        _nova("desvio", "linha", "L1", paragens=["P05"]),
        "As paragens não servidas têm de ser paragens da linha do âmbito",
    ),
    "paragem_fora_do_percurso": (
        _nova("desvio", "viagem", "L1-U-0700", paragens=["P02", "P04"]),
        "As paragens não servidas têm de ser paragens do percurso da viagem do âmbito",
    ),
    "outra_paragem_no_ambito_paragem": (
        _nova("desvio", "paragem", "P01", paragens=["P02"]),
        "Com âmbito paragem, a única paragem não servida possível é a própria paragem",
    ),
    "paragem_inexistente_no_periodo": (
        _nova("desvio", "periodo", None, paragens=["P01", "P99"]),
        "As paragens não servidas têm de ser paragens existentes",
    ),
}


@pytest.mark.parametrize("caso", list(REFERENCIAS_INVALIDAS))
def test_rf10_referencias_invalidas_nao_escrevem_nada(base, dois_modos, caso):
    nova, mensagem = REFERENCIAS_INVALIDAS[caso]
    antes = _contagens(base)
    mensagens = []

    def registar():
        with pytest.raises(repositorio.DadosInvalidos) as erro:
            repositorio.registar_perturbacao(nova)
        mensagens.append(erro.value.mensagem)

    dois_modos(registar)
    assert mensagens == [mensagem, mensagem]
    assert _contagens(base) == antes


# ---- RF-11: alterar ----


def test_rf11_alterar_muda_os_campos_e_a_data_de_alteracao(base):
    antes = _linha(base, 1)
    alterada = repositorio.alterar_perturbacao(1, {"atraso_min": 20, "descricao": "Nova"})
    guardada = _linha(base, 1)
    assert (alterada["atraso_min"], alterada["descricao"]) == (20, "Nova")
    assert (guardada["atraso_min"], guardada["descricao"]) == (20, "Nova")
    assert guardada["alterada_em"] > antes["alterada_em"]
    assert guardada["criada_em"] == antes["criada_em"]
    assert alterada["paragens_nao_servidas"] == []


@pytest.mark.parametrize(
    ("perturbacao_id", "alteracoes"),
    [
        (1, {"atraso_min": 25}),
        (3, {"paragens_nao_servidas": ["P04", "P05"]}),
        (3, {"tipo": "atraso", "atraso_min": 5, "paragens_nao_servidas": []}),
        (4, {"ambito": "periodo", "elemento_id": None}),
        (2, {"fim_previsto": _utc(2026, 12, 31)}),
    ],
)
def test_rf11_alterar_da_o_mesmo_nos_dois_modos(dois_modos, perturbacao_id, alteracoes):
    em_memoria, na_base = dois_modos(repositorio.alterar_perturbacao, perturbacao_id, alteracoes)
    assert _sem_datas_de_registo(na_base) == _sem_datas_de_registo(em_memoria)


def test_rf11_alterar_substitui_e_limpa_as_paragens_nao_servidas(base):
    repositorio.alterar_perturbacao(3, {"paragens_nao_servidas": ["P05", "P04"]})
    assert _paragens(base, 3) == ["P04", "P05"]
    repositorio.alterar_perturbacao(
        3, {"tipo": "atraso", "atraso_min": 5, "paragens_nao_servidas": []}
    )
    assert _paragens(base, 3) == []


@pytest.mark.parametrize(
    "alteracoes", [{"descricao": "Só a descrição"}, {"paragens_nao_servidas": ["P02"]}]
)
def test_rf11_alterar_sem_mudar_as_paragens_nao_as_reescreve(base, alteracoes):
    antes = _versoes_das_paragens(base, 3)
    repositorio.alterar_perturbacao(3, alteracoes)
    assert _versoes_das_paragens(base, 3) == antes


def test_rf11_alterar_encerrada_da_erro_e_nao_escreve(base):
    base.sql("UPDATE perturbacoes SET encerrada_em = now() WHERE id = 4")
    antes = _linha(base, 4)
    with pytest.raises(repositorio.PerturbacaoEncerrada):
        repositorio.alterar_perturbacao(4, {"descricao": "Não pode"})
    assert _linha(base, 4) == antes


def test_rf11_alterar_inexistente_da_erro(base):
    with pytest.raises(repositorio.PerturbacaoNaoEncontrada):
        repositorio.alterar_perturbacao(999, {"descricao": "Não existe"})


@pytest.mark.parametrize(
    "alteracoes",
    [
        {"elemento_id": "L9-X"},  # referência: a viagem não existe
        {"atraso_min": None},  # coerência: um atraso precisa dos minutos
        {"tipo": "desvio", "atraso_min": None, "paragens_nao_servidas": ["P04"]},  # percurso
    ],
)
def test_rf11_alterar_invalido_nao_muda_a_base(base, alteracoes):
    antes = _linha(base, 1)
    with pytest.raises(repositorio.DadosInvalidos):
        repositorio.alterar_perturbacao(1, alteracoes)
    assert _linha(base, 1) == antes
    assert _paragens(base, 1) == []


# ---- RF-11: encerrar (idempotente, RNF-03; nunca se apaga, A-15) ----


def test_rf11_encerrar_preenche_o_encerramento_e_mantem_as_paragens(base):
    perturbacao, mudou = repositorio.encerrar_perturbacao(3)
    assert mudou is True
    assert perturbacao["encerrada_em"] is not None
    assert perturbacao["encerrada_em"] == perturbacao["alterada_em"]
    assert perturbacao["paragens_nao_servidas"] == ["P02"]
    assert _linha(base, 3)["encerrada_em"] == perturbacao["encerrada_em"]
    assert _paragens(base, 3) == ["P02"]
    assert _contagens(base) == (5, 1)


def test_rnf03_encerrar_duas_vezes_nao_escreve_a_segunda(base):
    primeira, mudou = repositorio.encerrar_perturbacao(1)
    assert mudou is True
    versao = _linha(base, 1)["versao"]
    segunda, mudou = repositorio.encerrar_perturbacao(1)
    assert mudou is False
    assert segunda["encerrada_em"] == primeira["encerrada_em"]
    assert segunda["alterada_em"] == primeira["alterada_em"]
    assert _linha(base, 1)["versao"] == versao


def test_rf11_encerrar_inexistente_da_erro(base):
    with pytest.raises(repositorio.PerturbacaoNaoEncontrada):
        repositorio.encerrar_perturbacao(999)


def test_rf12_encerrada_sai_da_consulta_publica(base):
    agora = datetime.now(UTC)
    ids = [p["id"] for p, _ in repositorio.obter_perturbacoes_publicas(agora)]
    assert 4 in ids
    repositorio.encerrar_perturbacao(4)
    ids = [p["id"] for p, _ in repositorio.obter_perturbacoes_publicas(datetime.now(UTC))]
    assert 4 not in ids


# ---- FOR UPDATE: uma escrita espera pela outra e vê o resultado dela ----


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


def _com_a_linha_bloqueada(base, perturbacao_id, escrita):
    """Bloqueia a perturbação, corre `escrita` numa thread e encerra-a antes de libertar.

    Devolve o resultado (ou a exceção) da escrita e o encerramento feito pela outra ligação.
    A ligação que bloqueia fecha-se sempre (o rollback liberta a thread), mesmo se o teste
    falhar a meio.
    """
    resultado = {}

    def correr():
        try:
            resultado["valor"] = escrita()
        except Exception as erro:  # o teste decide o que esperava
            resultado["erro"] = erro

    ligacao = psycopg.connect(base.url)
    try:
        ligacao.execute("SELECT id FROM perturbacoes WHERE id = %s FOR UPDATE", (perturbacao_id,))
        fio = threading.Thread(target=correr, daemon=True)
        fio.start()
        _esperar_que_fique_bloqueada(base, ligacao.info.backend_pid)
        encerrada_em = ligacao.execute(
            "UPDATE perturbacoes SET encerrada_em = now(), alterada_em = now()"
            " WHERE id = %s RETURNING encerrada_em",
            (perturbacao_id,),
        ).fetchone()[0]
        ligacao.commit()
        fio.join(LIMITE_S)
        if fio.is_alive():
            pytest.fail(f"A escrita não terminou em {LIMITE_S} s", pytrace=False)
    finally:
        ligacao.close()
    return resultado, encerrada_em


def test_rf11_alterar_espera_pelo_bloqueio_e_ve_o_encerramento(base):
    descricao = _linha(base, 1)["descricao"]
    resultado, _ = _com_a_linha_bloqueada(
        base, 1, lambda: repositorio.alterar_perturbacao(1, {"descricao": "Em concorrência"})
    )
    assert isinstance(resultado.get("erro"), repositorio.PerturbacaoEncerrada), resultado
    assert _linha(base, 1)["descricao"] == descricao


def test_rnf03_encerrar_concorrente_nao_muda_o_encerramento_da_outra(base):
    resultado, encerrada_em = _com_a_linha_bloqueada(
        base, 1, lambda: repositorio.encerrar_perturbacao(1)
    )
    perturbacao, mudou = resultado["valor"]
    assert mudou is False
    assert perturbacao["encerrada_em"] == encerrada_em
    assert _linha(base, 1)["encerrada_em"] == encerrada_em


# ---- Atomicidade: uma falha antes do commit não deixa nada escrito ----


@pytest.fixture
def falha_antes_do_commit(monkeypatch):
    def falhar(*_argumentos):
        raise RuntimeError("falha simulada antes do commit")

    monkeypatch.setattr(repositorio, "_depois_de_escrever", falhar)


def test_rf10_falha_antes_do_commit_nao_regista(base, falha_antes_do_commit):
    with pytest.raises(RuntimeError):
        repositorio.registar_perturbacao(_nova("desvio", "periodo", None, paragens=["P01"]))
    assert _contagens(base) == (5, 1)


def test_rf11_falha_antes_do_commit_nao_altera(base, falha_antes_do_commit):
    antes = _linha(base, 3)
    with pytest.raises(RuntimeError):
        repositorio.alterar_perturbacao(3, {"descricao": "x", "paragens_nao_servidas": ["P04"]})
    assert _linha(base, 3) == antes
    assert _paragens(base, 3) == ["P02"]


def test_rf11_falha_antes_do_commit_nao_encerra(base, falha_antes_do_commit):
    with pytest.raises(RuntimeError):
        repositorio.encerrar_perturbacao(1)
    assert _linha(base, 1)["encerrada_em"] is None


# ---- API: o staff regista, altera e encerra, e as consultas refletem logo ----


def _viagem_do_horario(viagem_id):
    resposta = cliente.get(f"/linhas/L1/horario?data={QUARTA_LONGE}")
    assert resposta.status_code == 200
    return next(v for v in resposta.json()["viagens"] if v["id"] == viagem_id)


def _ids_publicos():
    return [p["id"] for p in cliente.get("/perturbacoes").json()]


def test_rf10_rf11_fluxo_do_staff_na_api_com_a_base(base, staff):
    corpo = {
        "tipo": "atraso",
        "ambito": "linha",
        "elemento_id": "L1",
        "descricao": "Trânsito intenso",
        "inicio": "2026-11-01T00:00",
        "atraso_minutos": 7,
    }
    registada = cliente.post("/perturbacoes", json=corpo, headers=staff)
    assert registada.status_code == 201, registada.text
    assert registada.json()["id"] == 6
    assert _viagem_do_horario("L1-U-1230")["atraso_minutos"] == 7
    assert 6 in _ids_publicos()

    alterada = cliente.patch("/perturbacoes/6", json={"atraso_minutos": 12}, headers=staff)
    assert alterada.status_code == 200, alterada.text
    assert _viagem_do_horario("L1-U-1230")["atraso_minutos"] == 12

    encerrada = cliente.post("/perturbacoes/6/encerrar", headers=staff)
    assert encerrada.status_code == 200
    assert encerrada.json()["encerrada_em"] is not None
    assert _viagem_do_horario("L1-U-1230")["estado"] == "normal"
    assert 6 not in _ids_publicos()

    outra_vez = cliente.post("/perturbacoes/6/encerrar", headers=staff)
    assert outra_vez.status_code == 200
    assert outra_vez.json()["encerrada_em"] == encerrada.json()["encerrada_em"]
    depois_de_encerrada = cliente.patch("/perturbacoes/6", json={"descricao": "x"}, headers=staff)
    assert depois_de_encerrada.status_code == 409
    assert base.valor("SELECT count(*) FROM perturbacoes") == 6  # nunca se apaga


def test_rnf09_sem_token_nao_escreve_na_base(base, jwks):
    corpo = {
        "tipo": "outro",
        "ambito": "periodo",
        "descricao": "Sem token",
        "inicio": "2026-11-01T00:00",
    }
    assert cliente.post("/perturbacoes", json=corpo).status_code == 401
    assert cliente.post("/perturbacoes/1/encerrar").status_code == 401
    assert _contagens(base) == (5, 1)
    assert _linha(base, 1)["encerrada_em"] is None
