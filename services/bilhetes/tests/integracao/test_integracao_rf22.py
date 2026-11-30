"""RF-22, RF-23, RNF-03 contra um PostgreSQL real: compra, idempotência e concorrência.

Cada teste começa com o esquema recriado pelos scripts de deploy/dev/init-db-bilhetes. Os testes
de concorrência têm tempo máximo (LIMITE_S) no Barrier, nas esperas e nos join: falham, nunca
ficam pendurados. A espera por um bloqueio usa o pg_stat_activity, e a ligação que bloqueia
fecha-se sempre num finally.
"""

import threading
from datetime import timedelta

import psycopg
import pytest
from fastapi.testclient import TestClient

from app import bilhetes, pagamento, repositorio
from app.main import app
from app.pagamento import PagamentoRecusado
from app.repositorio import ChaveReutilizada, TipoInativo, TipoNaoEncontrado
from tests.conftest import SUB_PASSAGEIRO
from tests.integracao.base_testes import LIMITE_S

cliente = TestClient(app)

CHAVE = "3f2b9c1e-7d4a-4b8e-9f00-123456789abc"
COLUNAS = (
    "codigo, tipo_id, passageiro_id, estado, viagens_restantes, preco_pago_centimos,"
    " chave_idempotencia"
)


@pytest.fixture
def emissoes(monkeypatch):
    """Espião do ponto do outbox; chama o original (dentro da transação)."""
    chamadas = []
    original = repositorio._depois_de_emitir

    def espiao(ligacao, bilhete):
        chamadas.append(dict(bilhete))
        original(ligacao, bilhete)

    monkeypatch.setattr(repositorio, "_depois_de_emitir", espiao)
    return chamadas


def _comprar(tipo_id="SIMPLES", chave=CHAVE, passageiro_id=SUB_PASSAGEIRO, falha=False):
    return repositorio.comprar_bilhete(passageiro_id, chave, tipo_id, falha)


def _pedido(cabecalhos, corpo=None, chave=CHAVE):
    corpo = {"tipo_id": "SIMPLES"} if corpo is None else corpo
    return cliente.post("/bilhetes", json=corpo, headers={**cabecalhos, "Idempotency-Key": chave})


def _contar(base):
    return base.valor("SELECT count(*) FROM bilhetes")


# Pela API


def test_rf22_compra_pela_api_escreve_o_bilhete(base, passageiro, emissoes, relogio):
    resposta = _pedido(passageiro, {"tipo_id": "DEZ_VIAGENS"})
    assert resposta.status_code == 201, resposta.text
    bilhete = resposta.json()
    linha = base.sql(f"SELECT {COLUNAS} FROM bilhetes WHERE id = %s", (bilhete["id"],))
    assert linha == [
        (bilhete["codigo"], "DEZ_VIAGENS", SUB_PASSAGEIRO, "emitido", 10, 1200, CHAVE)
    ]
    # RF-25, A-01: nos bilhetes com viagens, a validade (30 dias) começa na compra (#27)
    assert base.sql(
        "SELECT comprado_em, inicio_validade, fim_validade, primeira_validacao_em"
        " FROM bilhetes WHERE id = %s",
        (bilhete["id"],),
    ) == [(relogio.agora, relogio.agora, relogio.agora + timedelta(days=30), None)]
    assert [e["id"] for e in emissoes] == [bilhete["id"]]


def test_rnf03_cinco_pedidos_iguais_um_bilhete_na_base(base, passageiro, emissoes):
    respostas = [_pedido(passageiro) for _ in range(5)]
    assert [r.status_code for r in respostas] == [201, 200, 200, 200, 200]
    assert len({r.json()["id"] for r in respostas}) == 1
    assert _contar(base) == 1
    assert len(emissoes) == 1


def test_rf23_mesma_chave_outro_tipo_da_409_na_base(base, passageiro, emissoes):
    assert _pedido(passageiro).status_code == 201
    assert _pedido(passageiro, {"tipo_id": "MENSAL"}).status_code == 409
    assert base.sql("SELECT tipo_id FROM bilhetes") == [("SIMPLES",)]
    assert len(emissoes) == 1


def test_rf23_dois_passageiros_com_a_mesma_chave_dois_bilhetes(base, passageiro, emissor):
    outro = emissor.cabecalhos(papeis=("passageiro",), sub="outro-passageiro")
    assert _pedido(passageiro).status_code == 201
    assert _pedido(outro).status_code == 201
    linhas = base.sql("SELECT passageiro_id, chave_idempotencia FROM bilhetes ORDER BY id")
    assert linhas == [(SUB_PASSAGEIRO, CHAVE), ("outro-passageiro", CHAVE)]


def test_rf22_tipo_inativo_e_inexistente_nao_escrevem(base, passageiro, staff, emissoes):
    assert cliente.post("/tipos-bilhete/DIARIO/desativar", headers=staff).status_code == 200
    assert _pedido(passageiro, {"tipo_id": "DIARIO"}).status_code == 409
    assert _pedido(passageiro, {"tipo_id": "NAO_EXISTE"}).status_code == 404
    assert _contar(base) == 0
    assert emissoes == []


def test_a10_pagamento_recusado_nao_escreve(base, passageiro, monkeypatch, emissoes):
    monkeypatch.setenv(pagamento.VARIAVEL_FALHA, "1")
    corpo = {"tipo_id": "SIMPLES", "simular_falha_pagamento": True}
    assert _pedido(passageiro, corpo).status_code == 402
    assert _contar(base) == 0
    assert emissoes == []
    assert _pedido(passageiro).status_code == 201
    assert _contar(base) == 1


def test_rf22_preco_pago_congelado_na_base(base, passageiro, staff):
    primeiro = _pedido(passageiro).json()
    resposta = cliente.patch("/tipos-bilhete/SIMPLES", json={"preco_centimos": 200}, headers=staff)
    assert resposta.status_code == 200
    assert _pedido(passageiro).json()["preco_pago_centimos"] == 150
    novo = _pedido(passageiro, chave="outra-chave").json()
    assert novo["preco_pago_centimos"] == 200
    assert base.valor(
        "SELECT preco_pago_centimos FROM bilhetes WHERE id = %s", (primeiro["id"],)
    ) == 150


# Transação e código


def test_rf22_ponto_do_outbox_esta_dentro_da_transacao(base, monkeypatch):
    def falha(_ligacao, _bilhete):
        raise RuntimeError("outbox em baixo")

    monkeypatch.setattr(repositorio, "_depois_de_emitir", falha)
    with pytest.raises(RuntimeError):
        _comprar()
    assert _contar(base) == 0


def test_rf26_codigo_repetido_na_base_gera_outro(base, monkeypatch, emissoes):
    codigos = iter(["repetido", "repetido", "novo"])
    monkeypatch.setattr(bilhetes, "gerar_codigo", lambda: next(codigos))
    _comprar(chave="chave-1")
    bilhete, criado = _comprar(chave="chave-2")
    assert criado is True
    assert bilhete["codigo"] == "novo"
    assert base.sql("SELECT codigo FROM bilhetes ORDER BY id") == [("repetido",), ("novo",)]
    assert len(emissoes) == 2


def test_rf26_sem_codigo_livre_nao_escreve(base, monkeypatch):
    monkeypatch.setattr(bilhetes, "gerar_codigo", lambda: "sempre-o-mesmo")
    _comprar(chave="chave-1")
    with pytest.raises(repositorio.CodigoIndisponivel):
        _comprar(chave="chave-2")
    assert _contar(base) == 1


# Concorrência


def test_rnf03_pedidos_iguais_em_paralelo_criam_um_bilhete(base, emissoes):
    fios_n = 8
    barreira = threading.Barrier(fios_n, timeout=LIMITE_S)
    resultados = [None] * fios_n

    def correr(indice):
        try:
            barreira.wait()
            resultados[indice] = _comprar()
        except Exception as erro:  # o teste decide (inclui BrokenBarrierError)
            resultados[indice] = erro

    fios = [threading.Thread(target=correr, args=(i,), daemon=True) for i in range(fios_n)]
    for fio in fios:
        fio.start()
    for fio in fios:
        fio.join(LIMITE_S)
    if any(fio.is_alive() for fio in fios):
        pytest.fail(f"Uma compra não terminou em {LIMITE_S} s", pytrace=False)
    assert all(isinstance(r, tuple) for r in resultados), resultados
    assert len({r[0]["id"] for r in resultados}) == 1
    assert sorted(r[1] for r in resultados) == [False] * (fios_n - 1) + [True]
    assert _contar(base) == 1
    assert len(emissoes) == 1


def _compra_com_bloqueio(base, bloquear, libertar, compra=_comprar):
    """Corre `compra` numa thread enquanto outra ligação segura um bloqueio.

    `bloquear(ligacao)` prepara o bloqueio; quando a compra fica à espera dele (pg_stat_activity),
    `libertar(ligacao)` faz o commit ou o rollback. Devolve {"valor": ...} ou {"erro": ...}. A
    ligação que bloqueia fecha-se sempre (o rollback liberta a thread), mesmo se o teste falhar.
    """
    resultado = {}

    def correr():
        try:
            resultado["valor"] = compra()
        except Exception as erro:  # o teste decide o que esperava
            resultado["erro"] = erro

    ligacao = psycopg.connect(base.url)
    try:
        bloqueio = bloquear(ligacao)
        fio = threading.Thread(target=correr, daemon=True)
        fio.start()
        base.esperar_que_fique_bloqueada(ligacao.info.backend_pid)
        libertar(ligacao)
        fio.join(LIMITE_S)
        if fio.is_alive():
            pytest.fail(f"A compra não terminou em {LIMITE_S} s", pytrace=False)
    finally:
        ligacao.close()
    return resultado, bloqueio


def _inserir_sem_commit(ligacao):
    """Um pedido igual (mesmo passageiro e chave) a meio da transação: a linha não está visível."""
    return ligacao.execute(
        f"INSERT INTO bilhetes ({COLUNAS}) VALUES (%s, %s, %s, 'emitido', 1, 150, %s)"
        " RETURNING id",
        ("codigo-do-outro-pedido", "SIMPLES", SUB_PASSAGEIRO, CHAVE),
    ).fetchone()[0]


def test_rf23_on_conflict_espera_pelo_pedido_igual_e_devolve_o_bilhete_dele(base, emissoes):
    """A primeira leitura não vê a linha por confirmar: quem evita o segundo bilhete é a
    restrição UNIQUE com o ON CONFLICT, que espera pelo commit do outro pedido."""
    resultado, outro_id = _compra_com_bloqueio(base, _inserir_sem_commit, lambda li: li.commit())
    assert "erro" not in resultado, resultado
    bilhete, criado = resultado["valor"]
    assert criado is False
    assert bilhete["id"] == outro_id
    assert bilhete["codigo"] == "codigo-do-outro-pedido"
    assert _contar(base) == 1
    assert emissoes == []


def test_rf23_on_conflict_com_o_outro_pedido_desfeito_cria_o_bilhete(base, emissoes):
    resultado, _ = _compra_com_bloqueio(base, _inserir_sem_commit, lambda li: li.rollback())
    assert "erro" not in resultado, resultado
    bilhete, criado = resultado["valor"]
    assert criado is True
    assert bilhete["codigo"] != "codigo-do-outro-pedido"
    assert _contar(base) == 1
    assert len(emissoes) == 1


def test_rf23_on_conflict_com_o_outro_pedido_de_outro_tipo_da_409(base, emissoes):
    resultado, _ = _compra_com_bloqueio(
        base, _inserir_sem_commit, lambda li: li.commit(), compra=lambda: _comprar("DIARIO")
    )
    assert isinstance(resultado.get("erro"), ChaveReutilizada), resultado
    assert base.sql("SELECT tipo_id FROM bilhetes") == [("SIMPLES",)]
    assert emissoes == []


def _bloquear_tipo(ligacao):
    """Um PATCH ou um desativar do staff a meio (os dois usam FOR UPDATE)."""
    ligacao.execute("SELECT id FROM tipos_bilhete WHERE id = 'SIMPLES' FOR UPDATE")


def _commit_depois_de(sql):
    def libertar(ligacao):
        ligacao.execute(sql)
        ligacao.commit()

    return libertar


def test_rf22_compra_espera_pela_alteracao_do_preco_e_paga_o_novo(base):
    resultado, _ = _compra_com_bloqueio(
        base,
        _bloquear_tipo,
        _commit_depois_de("UPDATE tipos_bilhete SET preco_centimos = 170 WHERE id = 'SIMPLES'"),
    )
    assert "erro" not in resultado, resultado
    assert resultado["valor"][0]["preco_pago_centimos"] == 170


def test_rf22_compra_espera_pelo_desativar_e_e_recusada(base, emissoes):
    resultado, _ = _compra_com_bloqueio(
        base,
        _bloquear_tipo,
        _commit_depois_de("UPDATE tipos_bilhete SET ativo = FALSE WHERE id = 'SIMPLES'"),
    )
    assert isinstance(resultado.get("erro"), TipoInativo), resultado
    assert _contar(base) == 0
    assert emissoes == []


# As mesmas regras nos dois modos


def _sem_id_nem_codigo(resultado):
    """Os ids e os códigos diferem entre memória e base; o resto tem de ser igual."""
    if isinstance(resultado, tuple) and isinstance(resultado[0], dict):
        bilhete, criado = resultado
        return {k: v for k, v in bilhete.items() if k not in ("id", "codigo")}, criado
    return resultado


def test_rf23_mesmo_resultado_em_memoria_e_na_base(dois_modos, relogio):
    # relogio: o mesmo comprado_em e a mesma validade nos dois modos (RF-25)
    dois_modos(repositorio.desativar_tipo_bilhete, "DIARIO")
    casos = [
        ("SIMPLES", CHAVE, SUB_PASSAGEIRO, False),  # nova
        ("SIMPLES", CHAVE, SUB_PASSAGEIRO, False),  # repetida
        ("MENSAL", CHAVE, SUB_PASSAGEIRO, False),  # mesma chave, outro tipo
        ("SIMPLES", CHAVE, "outro-passageiro", False),  # outro passageiro
        ("MENSAL", "chave-2", SUB_PASSAGEIRO, False),  # passe: viagens ilimitadas
        ("NAO_EXISTE", "chave-3", SUB_PASSAGEIRO, False),
        ("DIARIO", "chave-4", SUB_PASSAGEIRO, False),  # desativado
        ("SIMPLES", "chave-5", SUB_PASSAGEIRO, True),  # pagamento recusado
    ]
    esperados = [
        (True,),
        (False,),
        ChaveReutilizada,
        (True,),
        (True,),
        TipoNaoEncontrado,
        TipoInativo,
        PagamentoRecusado,
    ]
    for (tipo_id, chave, passageiro_id, falha), esperado in zip(casos, esperados, strict=True):
        em_memoria, na_base = dois_modos(
            repositorio.comprar_bilhete, passageiro_id, chave, tipo_id, falha
        )
        assert _sem_id_nem_codigo(em_memoria) == _sem_id_nem_codigo(na_base)
        if isinstance(esperado, tuple):
            assert na_base[1] is esperado[0]
        else:
            assert na_base[0] is esperado
