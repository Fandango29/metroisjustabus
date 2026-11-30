"""RF-10, RF-11: escrita das perturbações no repositório (memória e PostgreSQL).

O ramo PostgreSQL usa uma ligação falsa que regista o SQL, os parâmetros e a transação. A
escrita real numa base é verificada no e2e (Core + core-db).
"""

from contextlib import contextmanager
from datetime import UTC, datetime

import pytest

from app import dados, repositorio
from app.repositorio import DadosInvalidos, PerturbacaoEncerrada, PerturbacaoNaoEncontrada

INICIO = datetime(2026, 12, 2, 8, 0, tzinfo=UTC)
FIM = datetime(2026, 12, 2, 10, 0, tzinfo=UTC)
DESCRICAO = "Descrição só deste teste"


def _nova(tipo="atraso", ambito="linha", elemento_id="L1", **campos):
    return {
        "tipo": tipo,
        "ambito": ambito,
        "elemento_id": elemento_id,
        "descricao": DESCRICAO,
        "inicio": INICIO,
        "fim_previsto": None,
        "atraso_min": 10 if tipo == "atraso" else None,
        "paragens_nao_servidas": [],
        **campos,
    }


@pytest.fixture
def escritas(monkeypatch):
    """Isola dados.PERTURBACOES e regista as chamadas ao ponto único do outbox."""
    monkeypatch.setattr(dados, "PERTURBACOES", list(dados.PERTURBACOES))
    chamadas = []

    def registar(ligacao, acao, perturbacao):
        chamadas.append((ligacao, acao, perturbacao["id"]))

    monkeypatch.setattr(repositorio, "_depois_de_escrever", registar)
    return chamadas


# Regras entre campos


@pytest.mark.parametrize(
    ("campos", "mensagem"),
    [
        ({"ambito": "periodo", "elemento_id": "L1"}, "não leva elemento_id"),
        ({"elemento_id": None}, "Falta elemento_id"),
        ({"fim_previsto": INICIO}, "fim previsto tem de ser depois do início"),
        ({"fim_previsto": datetime(2026, 12, 2, 7, 59, tzinfo=UTC)}, "depois do início"),
        ({"atraso_min": None}, "Falta atraso_minutos"),
        ({"tipo": "cancelamento", "atraso_min": 10}, "atraso_minutos só se usa nos atrasos"),
        ({"paragens_nao_servidas": ["P02"]}, "só se usa nos desvios"),
    ],
)
def test_rf10_regras_entre_campos(campos, mensagem):
    with pytest.raises(DadosInvalidos, match=mensagem):
        repositorio._validar_coerencia(_nova(**campos))


def test_rf10_regras_entre_campos_aceita_perturbacoes_validas():
    repositorio._validar_coerencia(_nova(fim_previsto=FIM))
    repositorio._validar_coerencia(_nova("cancelamento", "periodo", None))
    repositorio._validar_coerencia(_nova("desvio", paragens_nao_servidas=["P02"]))
    repositorio._validar_coerencia(_nova("outro", "paragem", "P03"))


# Referências à rede (em memória)


@pytest.mark.parametrize(
    ("ambito", "elemento_id", "existe"),
    [
        ("linha", "L1", True),
        ("linha", "L9", False),
        ("paragem", "P05", True),
        ("paragem", "L1", False),
        ("viagem", "L2-U-1300", True),
        ("viagem", "L2-U-9999", False),
    ],
)
def test_rf10_elemento_do_ambito_tem_de_existir(ambito, elemento_id, existe):
    perturbacao = _nova("outro", ambito, elemento_id)
    if existe:
        repositorio._validar_referencias(perturbacao)
    else:
        with pytest.raises(DadosInvalidos, match="não existe"):
            repositorio._validar_referencias(perturbacao)


@pytest.mark.parametrize(
    ("ambito", "elemento_id", "paragens", "pertencem"),
    [
        ("linha", "L1", ["P01", "P03"], True),
        ("linha", "L1", ["P04"], False),  # só da L2
        ("viagem", "L2-U-0730", ["P02"], True),
        ("viagem", "L2-U-0730", ["P02", "P03"], False),  # P03 não está no percurso da L2
        ("paragem", "P02", ["P02"], True),
        ("paragem", "P02", ["P01"], False),  # só a própria paragem
        ("periodo", None, ["P01", "P05"], True),
        ("periodo", None, ["P99"], False),
    ],
)
def test_rf10_paragens_nao_servidas_pertencem_ao_ambito(ambito, elemento_id, paragens, pertencem):
    perturbacao = _nova("desvio", ambito, elemento_id, paragens_nao_servidas=paragens)
    if pertencem:
        repositorio._validar_referencias(perturbacao)
    else:
        with pytest.raises(DadosInvalidos, match="paragens não servidas|paragem não servida"):
            repositorio._validar_referencias(perturbacao)


# Em memória


def test_rf10_registar_em_memoria_da_o_id_seguinte_e_chama_o_ponto_do_outbox(escritas):
    perturbacao = repositorio.registar_perturbacao(_nova())
    assert perturbacao["id"] == 6  # os dados de exemplo vão até 5
    assert perturbacao["encerrada_em"] is None
    assert perturbacao["criada_em"] == perturbacao["alterada_em"]
    assert dados.PERTURBACOES[-1] == perturbacao
    assert escritas == [(None, "registada", 6)]


def test_rf10_registar_invalido_nao_escreve(escritas):
    antes = list(dados.PERTURBACOES)
    with pytest.raises(DadosInvalidos):
        repositorio.registar_perturbacao(_nova(elemento_id="L9"))
    assert dados.PERTURBACOES == antes
    assert escritas == []


def test_rf11_alterar_em_memoria_nao_mexe_nos_dados_de_exemplo(escritas):
    exemplo = dados.PERTURBACOES[0]  # o próprio dicionário dos dados de exemplo
    alterada = repositorio.alterar_perturbacao(1, {"atraso_min": 25})
    assert alterada["atraso_min"] == 25
    assert alterada["alterada_em"] > exemplo["alterada_em"]
    assert alterada["criada_em"] == exemplo["criada_em"]
    assert repositorio._em_memoria(1) is alterada
    # O dicionário dos dados de exemplo ficou como estava
    assert exemplo["atraso_min"] == 10
    assert escritas == [(None, "alterada", 1)]


def test_rf11_alterar_inexistente_e_encerrada(escritas):
    with pytest.raises(PerturbacaoNaoEncontrada):
        repositorio.alterar_perturbacao(999, {"descricao": "x"})
    repositorio.encerrar_perturbacao(1)
    with pytest.raises(PerturbacaoEncerrada):
        repositorio.alterar_perturbacao(1, {"descricao": "x"})
    assert [acao for _, acao, _ in escritas] == ["encerrada"]


def test_rf11_alterar_valida_a_perturbacao_junta(escritas):
    # A 1 é um atraso: passar a desvio sem limpar o atraso não é coerente
    with pytest.raises(DadosInvalidos, match="atraso_minutos só se usa nos atrasos"):
        repositorio.alterar_perturbacao(1, {"tipo": "desvio"})
    alterada = repositorio.alterar_perturbacao(1, {"tipo": "desvio", "atraso_min": None})
    assert alterada["tipo"] == "desvio"
    # As referências também se validam depois de juntar
    with pytest.raises(DadosInvalidos, match="percurso da viagem"):
        repositorio.alterar_perturbacao(1, {"paragens_nao_servidas": ["P04"]})


def test_rf11_encerrar_em_memoria_e_idempotente(escritas):
    primeira, mudou = repositorio.encerrar_perturbacao(2)
    assert mudou is True
    assert primeira["encerrada_em"] is not None
    segunda, mudou = repositorio.encerrar_perturbacao(2)
    assert mudou is False
    assert segunda["encerrada_em"] == primeira["encerrada_em"]
    assert escritas == [(None, "encerrada", 2)]
    with pytest.raises(PerturbacaoNaoEncontrada):
        repositorio.encerrar_perturbacao(999)


def test_rf10_nunca_apaga_perturbacoes(escritas):
    ids = [p["id"] for p in dados.PERTURBACOES]
    repositorio.registar_perturbacao(_nova())
    repositorio.alterar_perturbacao(3, {"paragens_nao_servidas": []})
    repositorio.encerrar_perturbacao(4)
    assert [p["id"] for p in dados.PERTURBACOES] == [*ids, 6]


# PostgreSQL (ligação falsa)


class _Resultado:
    def __init__(self, linhas):
        self.linhas = [dict(linha) for linha in linhas]

    def fetchone(self):
        return self.linhas[0] if self.linhas else None

    def fetchall(self):
        return self.linhas


class _BaseFalsa:
    """Responde a cada SQL pelo primeiro pedaço de `respostas` que lá aparece; regista tudo,
    incluindo o início e o fim da transação."""

    def __init__(self, respostas):
        self.respostas = respostas
        self.consultas = []
        self.eventos = []
        self.em_transacao = False

    def execute(self, sql, parametros):
        assert self.em_transacao, "SQL fora da transação"
        self.consultas.append((sql, parametros))
        self.eventos.append(sql.split()[0])
        for pedaco, resposta in self.respostas.items():
            if pedaco in sql:
                return _Resultado(resposta)
        return _Resultado([])

    @contextmanager
    def transaction(self):
        self.em_transacao = True
        self.eventos.append("BEGIN")
        try:
            yield
        except BaseException:
            self.eventos.append("ROLLBACK")
            raise
        else:
            self.eventos.append("COMMIT")
        finally:
            self.em_transacao = False

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


_LINHA_BD = {
    "id": 42,
    "tipo": "atraso",
    "ambito": "linha",
    "elemento_id": "L1",
    "descricao": DESCRICAO,
    "inicio": INICIO,
    "fim_previsto": None,
    "encerrada_em": None,
    "atraso_min": 10,
    "criada_em": INICIO,
    "alterada_em": INICIO,
}


@pytest.fixture
def base(monkeypatch):
    """Põe o repositório a usar uma ligação falsa; o hook regista se correu na transação."""
    estado = {"base": None, "hook": []}

    def criar(respostas):
        estado["base"] = _BaseFalsa(respostas)
        return estado["base"]

    def ligar(url, **_):
        return estado["base"]

    def hook(ligacao, acao, perturbacao):
        estado["hook"].append((acao, perturbacao["id"], ligacao.em_transacao))

    monkeypatch.setattr(repositorio, "_url_base_dados", lambda: "postgresql://falso")
    monkeypatch.setattr(repositorio.psycopg, "connect", ligar)
    monkeypatch.setattr(repositorio, "_depois_de_escrever", hook)
    estado["criar"] = criar
    return estado


def _sql_seguro(consultas):
    """Todos os valores vão em parâmetros: nenhum texto recebido aparece no SQL."""
    for sql, parametros in consultas:
        assert sql.count("%s") == len(parametros)
        for valor in parametros:
            if isinstance(valor, str) and valor not in ("atraso", "linha", "desvio", "viagem"):
                assert valor not in sql
        assert "DELETE FROM perturbacoes" not in sql


def test_rf10_registar_na_base_numa_transacao_com_parametros(base):
    bd = base["criar"](
        {
            "FROM linhas": [{"existe": 1}],
            "FROM linha_paragens": [{"paragem_id": "P02"}],
            "INSERT INTO perturbacoes": [{**_LINHA_BD, "tipo": "desvio", "atraso_min": None}],
        }
    )
    nova = _nova("desvio", paragens_nao_servidas=["P02"])
    perturbacao = repositorio.registar_perturbacao(nova)
    assert perturbacao["id"] == 42
    assert perturbacao["paragens_nao_servidas"] == ["P02"]
    assert bd.eventos == ["BEGIN", "SELECT", "SELECT", "INSERT", "INSERT", "COMMIT"]
    [insercao] = [p for s, p in bd.consultas if s.startswith("INSERT INTO perturbacoes ")]
    assert insercao == ("desvio", "linha", "L1", DESCRICAO, INICIO, None, None)
    assert bd.consultas[-1][1] == (42, "P02")
    assert base["hook"] == [("registada", 42, True)]
    _sql_seguro(bd.consultas)


def test_rf10_registar_na_base_com_elemento_inexistente_nao_insere(base):
    bd = base["criar"]({})  # o SELECT 1 não encontra a linha
    with pytest.raises(DadosInvalidos, match="linha do âmbito não existe"):
        repositorio.registar_perturbacao(_nova(elemento_id="L9"))
    assert bd.eventos == ["BEGIN", "SELECT", "ROLLBACK"]
    assert base["hook"] == []


@pytest.mark.parametrize(
    ("ambito", "elemento_id", "pedaco"),
    [
        ("viagem", "L2-U-0730", "FROM viagem_horas"),
        ("periodo", None, "FROM paragens WHERE id = ANY"),
    ],
)
def test_rf10_paragens_do_ambito_na_base(base, ambito, elemento_id, pedaco):
    bd = base["criar"]({"SELECT 1": [{"existe": 1}], pedaco: [{"paragem_id": "P02"}]})
    nova = _nova("desvio", ambito, elemento_id, paragens_nao_servidas=["P02", "P05"])
    with pytest.raises(DadosInvalidos):
        repositorio.registar_perturbacao(nova)
    [(_, parametros)] = [(s, p) for s, p in bd.consultas if pedaco in s]
    assert ["P02", "P05"] in list(parametros)
    _sql_seguro(bd.consultas)


def test_rf11_alterar_na_base_bloqueia_e_atualiza(base):
    bd = base["criar"](
        {
            "FOR UPDATE": [_LINHA_BD],
            "FROM perturbacao_paragens_nao_servidas": [],
            "FROM linhas": [{"existe": 1}],
            "UPDATE perturbacoes": [{**_LINHA_BD, "atraso_min": 30}],
        }
    )
    alterada = repositorio.alterar_perturbacao(42, {"atraso_min": 30})
    assert alterada["atraso_min"] == 30
    assert alterada["paragens_nao_servidas"] == []
    assert "FOR UPDATE" in bd.consultas[0][0]
    [atualizacao] = [p for s, p in bd.consultas if s.startswith("UPDATE")]
    assert atualizacao == ("atraso", "linha", "L1", DESCRICAO, INICIO, None, 30, 42)
    # As paragens não mudaram: não se reescrevem
    assert not any("perturbacao_paragens_nao_servidas (" in s for s, _ in bd.consultas)
    assert not any(s.startswith("DELETE") for s, _ in bd.consultas)
    assert bd.eventos[-1] == "COMMIT"
    assert base["hook"] == [("alterada", 42, True)]
    _sql_seguro(bd.consultas)


def test_rf11_alterar_na_base_substitui_as_paragens_quando_mudam(base):
    desvio = {**_LINHA_BD, "tipo": "desvio", "atraso_min": None}
    bd = base["criar"](
        {
            "FOR UPDATE": [desvio],
            "SELECT paragem_id FROM perturbacao_paragens_nao_servidas": [{"paragem_id": "P01"}],
            "FROM linhas": [{"existe": 1}],
            "FROM linha_paragens": [{"paragem_id": "P02"}, {"paragem_id": "P03"}],
            "UPDATE perturbacoes": [desvio],
        }
    )
    alterada = repositorio.alterar_perturbacao(42, {"paragens_nao_servidas": ["P02", "P03"]})
    assert alterada["paragens_nao_servidas"] == ["P02", "P03"]
    escritas = [(s.split()[0], p) for s, p in bd.consultas if s.split()[0] in ("DELETE", "INSERT")]
    assert escritas == [("DELETE", (42,)), ("INSERT", (42, "P02")), ("INSERT", (42, "P03"))]
    _sql_seguro(bd.consultas)


def test_rf11_alterar_na_base_inexistente_da_404_e_encerrada_409(base):
    base["criar"]({})
    with pytest.raises(PerturbacaoNaoEncontrada):
        repositorio.alterar_perturbacao(42, {"atraso_min": 30})
    bd = base["criar"]({"FOR UPDATE": [{**_LINHA_BD, "encerrada_em": FIM}]})
    with pytest.raises(PerturbacaoEncerrada):
        repositorio.alterar_perturbacao(42, {"atraso_min": 30})
    assert not any(s.startswith("UPDATE") for s, _ in bd.consultas)
    assert bd.eventos[-1] == "ROLLBACK"
    assert base["hook"] == []


def test_rf11_encerrar_na_base_e_idempotente(base):
    bd = base["criar"](
        {"FOR UPDATE": [_LINHA_BD], "UPDATE perturbacoes": [{**_LINHA_BD, "encerrada_em": FIM}]}
    )
    perturbacao, mudou = repositorio.encerrar_perturbacao(42)
    assert mudou is True
    assert perturbacao["encerrada_em"] == FIM
    [(sql, parametros)] = [(s, p) for s, p in bd.consultas if s.startswith("UPDATE")]
    assert "encerrada_em = now()" in sql and parametros == (42,)
    assert base["hook"] == [("encerrada", 42, True)]

    bd = base["criar"]({"FOR UPDATE": [{**_LINHA_BD, "encerrada_em": FIM}]})
    perturbacao, mudou = repositorio.encerrar_perturbacao(42)
    assert mudou is False
    assert perturbacao["encerrada_em"] == FIM
    assert not any(s.startswith("UPDATE") for s, _ in bd.consultas)
    assert len(base["hook"]) == 1  # a segunda não chama o ponto do outbox
    base["criar"]({})
    with pytest.raises(PerturbacaoNaoEncontrada):
        repositorio.encerrar_perturbacao(42)
