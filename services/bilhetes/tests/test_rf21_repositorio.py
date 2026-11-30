"""RF-21: escrita dos tipos de bilhete no repositório (memória e PostgreSQL).

O ramo PostgreSQL usa uma ligação falsa que regista o SQL, os parâmetros e a transação. A
escrita numa base real é testada em tests/integracao (com TESTES_DATABASE_URL).
"""

from contextlib import contextmanager

import pytest

from app import dados, repositorio
from app.repositorio import DadosInvalidos, TipoJaExiste, TipoNaoEncontrado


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


# Regras entre campos


@pytest.mark.parametrize(
    ("campos", "mensagem"),
    [
        ({"validade_minutos": None}, "Falta validade_minutos"),
        ({"validade_tipo": "mes_civil"}, "só se usa com validade_tipo minutos"),
        ({"viagens": None}, "Viagens ilimitadas só nos passes"),
        ({"viagens": None, "validade_minutos": 1439}, "Viagens ilimitadas só nos passes"),
    ],
)
def test_rf21_regras_entre_campos(campos, mensagem):
    with pytest.raises(DadosInvalidos, match=mensagem):
        repositorio._validar_coerencia(_novo(**campos))


@pytest.mark.parametrize(
    "campos",
    [
        {},
        {"viagens": None, "validade_minutos": 1440},
        {"viagens": None, "validade_tipo": "mes_civil", "validade_minutos": None},
        {"viagens": 1, "validade_tipo": "mes_civil", "validade_minutos": None},
    ],
)
def test_rf21_regras_entre_campos_aceita_tipos_validos(campos):
    repositorio._validar_coerencia(_novo(**campos))


def test_rf21_tipos_do_a01_cumprem_as_regras():
    for tipo in dados.TIPOS_BILHETE:
        repositorio._validar_coerencia(tipo)


# Memória


@pytest.fixture
def memoria(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)


def test_rf21_criar_em_memoria_acrescenta_ativo(memoria):
    tipo = repositorio.criar_tipo_bilhete(_novo())
    assert tipo == {**_novo(), "ativo": True}
    assert [t["id"] for t in dados.TIPOS_BILHETE][-1] == "NOTURNO"


def test_rf21_criar_em_memoria_repetido_ou_invalido_nao_escreve(memoria):
    antes = list(dados.TIPOS_BILHETE)
    with pytest.raises(TipoJaExiste):
        repositorio.criar_tipo_bilhete(_novo(id="SIMPLES"))
    with pytest.raises(DadosInvalidos):
        repositorio.criar_tipo_bilhete(_novo(viagens=None))
    assert dados.TIPOS_BILHETE == antes


def test_rf21_alterar_e_desativar_em_memoria_nao_mexem_nos_dicionarios(memoria):
    originais = [dict(t) for t in dados.TIPOS_BILHETE]
    lista = dados.TIPOS_BILHETE
    repositorio.alterar_tipo_bilhete("SIMPLES", {"preco_centimos": 180})
    repositorio.desativar_tipo_bilhete("DIARIO")
    assert [dict(t) for t in lista] == originais
    assert repositorio._em_memoria("SIMPLES")["preco_centimos"] == 180
    assert repositorio._em_memoria("DIARIO")["ativo"] is False


def test_rf21_em_memoria_inexistente_e_desativar_idempotente(memoria):
    with pytest.raises(TipoNaoEncontrado):
        repositorio.alterar_tipo_bilhete("NAO_EXISTE", {"preco_centimos": 1})
    with pytest.raises(TipoNaoEncontrado):
        repositorio.desativar_tipo_bilhete("NAO_EXISTE")
    primeiro, mudou = repositorio.desativar_tipo_bilhete("MENSAL")
    assert mudou is True
    segundo, mudou = repositorio.desativar_tipo_bilhete("MENSAL")
    assert mudou is False
    assert segundo == primeiro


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


_LINHA_BD = {**_novo(), "ativo": True}


@pytest.fixture
def base(monkeypatch):
    """Põe o repositório a usar uma ligação falsa, criada com as respostas do teste."""
    estado = {}

    def criar(respostas):
        estado["base"] = _BaseFalsa(respostas)
        return estado["base"]

    monkeypatch.setattr(repositorio, "_url_base_dados", lambda: "postgresql://falso")
    monkeypatch.setattr(repositorio.psycopg, "connect", lambda url, **_: estado["base"])
    return criar


def _sql_seguro(consultas):
    """Todos os valores vão em parâmetros; nunca se apaga um tipo nem se toca nos bilhetes."""
    for sql, parametros in consultas:
        assert sql.count("%s") == len(parametros)
        for valor in parametros:
            if isinstance(valor, str) and valor not in ("minutos", "mes_civil"):
                assert valor not in sql
        assert "DELETE" not in sql.upper()
        assert " bilhetes" not in sql


def test_rf21_criar_na_base_numa_transacao_com_parametros(base):
    bd = base({"INSERT INTO tipos_bilhete": [_LINHA_BD]})
    tipo = repositorio.criar_tipo_bilhete(_novo())
    assert tipo == _LINHA_BD
    assert bd.eventos == ["BEGIN", "INSERT", "COMMIT"]
    sql, parametros = bd.consultas[0]
    assert "ON CONFLICT (id) DO NOTHING" in sql
    assert parametros == ("NOTURNO", "Noturno", 200, "minutos", 90, 2, "Só à noite.")
    _sql_seguro(bd.consultas)


def test_rf21_criar_na_base_com_id_repetido_da_409(base):
    bd = base({"INSERT INTO tipos_bilhete": []})  # ON CONFLICT: sem linha devolvida
    with pytest.raises(TipoJaExiste):
        repositorio.criar_tipo_bilhete(_novo(id="SIMPLES"))
    assert bd.eventos == ["BEGIN", "INSERT", "ROLLBACK"]


def test_rf21_criar_na_base_invalido_nao_liga_a_base(base):
    bd = base({})
    with pytest.raises(DadosInvalidos):
        repositorio.criar_tipo_bilhete(_novo(viagens=None))
    assert bd.eventos == []


def test_rf21_alterar_na_base_bloqueia_valida_e_atualiza(base):
    alterado = {**_LINHA_BD, "preco_centimos": 250}
    bd = base({"FOR UPDATE": [_LINHA_BD], "UPDATE tipos_bilhete": [alterado]})
    tipo = repositorio.alterar_tipo_bilhete("NOTURNO", {"preco_centimos": 250})
    assert tipo == alterado
    assert bd.eventos == ["BEGIN", "SELECT", "UPDATE", "COMMIT"]
    assert bd.consultas[0][0].endswith("FOR UPDATE")
    sql, parametros = bd.consultas[1]
    assert "alterado_em = now()" in sql
    assert "ativo" not in sql.split("RETURNING")[0]
    assert parametros == ("Noturno", 250, "minutos", 90, 2, "Só à noite.", "NOTURNO")
    _sql_seguro(bd.consultas)


def test_rf21_alterar_na_base_aplica_as_regras_ao_tipo_junto(base):
    bd = base({"FOR UPDATE": [_LINHA_BD]})
    with pytest.raises(DadosInvalidos, match="Viagens ilimitadas"):
        repositorio.alterar_tipo_bilhete("NOTURNO", {"viagens": None})
    assert bd.eventos == ["BEGIN", "SELECT", "ROLLBACK"]


def test_rf21_alterar_na_base_inexistente_da_404(base):
    bd = base({"FOR UPDATE": []})
    with pytest.raises(TipoNaoEncontrado):
        repositorio.alterar_tipo_bilhete("NAO_EXISTE", {"preco_centimos": 1})
    assert "UPDATE" not in bd.eventos


def test_rf21_desativar_na_base_bloqueia_e_desativa(base):
    desativado = {**_LINHA_BD, "ativo": False}
    bd = base({"FOR UPDATE": [_LINHA_BD], "UPDATE tipos_bilhete": [desativado]})
    tipo, mudou = repositorio.desativar_tipo_bilhete("NOTURNO")
    assert (tipo, mudou) == (desativado, True)
    assert bd.eventos == ["BEGIN", "SELECT", "UPDATE", "COMMIT"]
    assert "SET ativo = FALSE" in bd.consultas[1][0]
    _sql_seguro(bd.consultas)


def test_rf21_desativar_na_base_ja_desativado_nao_escreve(base):
    desativado = {**_LINHA_BD, "ativo": False}
    bd = base({"FOR UPDATE": [desativado]})
    assert repositorio.desativar_tipo_bilhete("NOTURNO") == (desativado, False)
    assert bd.eventos == ["BEGIN", "SELECT", "COMMIT"]


def test_rf21_desativar_na_base_inexistente_da_404(base):
    base({"FOR UPDATE": []})
    with pytest.raises(TipoNaoEncontrado):
        repositorio.desativar_tipo_bilhete("NAO_EXISTE")
