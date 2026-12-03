"""RF-30 a RF-34, A-03 contra um PostgreSQL real: validação, bilhete atualizado e outbox.

Cada teste começa com o esquema recriado pelos scripts de deploy/dev/init-db-bilhetes (o 05 cria a
tabela validacoes). A concorrência está em test_integracao_rf33_concorrencia.py.
"""

from datetime import UTC, timedelta

import pytest

from app import bilhetes, repositorio
from tests.apoio_validacao import CHAVE, comprar, corpo, pedido_lido, validar
from tests.conftest import SUB_VALIDADOR


def _contar(base, tabela):
    return base.valor(f"SELECT count(*) FROM {tabela}")


def _validados(base):
    return base.sql(
        "SELECT conteudo FROM outbox WHERE tipo = 'BilheteValidado' ORDER BY criado_em"
    )


def _bilhete(base, bilhete_id):
    [linha] = base.sql(
        "SELECT viagens_restantes, primeira_validacao_em, inicio_validade, fim_validade, estado"
        " FROM bilhetes WHERE id = %s",
        (bilhete_id,),
    )
    return linha


def test_rf34_validacao_pela_api_escreve_validacao_bilhete_e_evento(base, validador, relogio):
    bilhete = comprar("DEZ_VIAGENS")
    instante = relogio.agora = relogio.agora + timedelta(minutes=3)
    resposta = validar(validador, corpo(bilhete["codigo"], instante))
    assert resposta.status_code == 201, resposta.text
    validacao_id = resposta.json()["validacao_id"]
    [linha] = base.sql(
        "SELECT id::text, bilhete_id, tipo_bilhete_id, validador_id, chave_idempotencia,"
        " linha_id, viagem_id, data_servico::text, paragem_id, validado_em, consumiu_viagem"
        " FROM validacoes"
    )
    assert linha == (
        validacao_id,
        bilhete["id"],
        "DEZ_VIAGENS",
        SUB_VALIDADOR,
        CHAVE,
        "L1",
        "L1-U-0700",
        "2026-12-01",
        "P01",
        instante,
        True,
    )
    assert _bilhete(base, bilhete["id"])[:2] == (9, instante)
    assert _bilhete(base, bilhete["id"])[4] == "emitido"  # a coluna estado não se toca
    [(evento,)] = _validados(base)
    assert evento["dados"]["validacao_id"] == validacao_id
    assert evento["ocorrido_em"] == "2026-12-01T09:03:00Z"
    assert "bilhete_id" not in evento["dados"]


def test_rf34_passe_ativado_na_base(base, validador, relogio):
    passe = comprar("MENSAL")
    instante = relogio.agora = relogio.agora + timedelta(days=3)
    assert validar(validador, corpo(passe["codigo"], instante)).status_code == 201
    viagens, primeira, inicio, fim, _ = _bilhete(base, passe["id"])
    assert (viagens, primeira, inicio) == (None, instante, instante)
    assert fim == bilhetes.fim_da_validade("mes_civil", None, instante)
    assert base.valor("SELECT consumiu_viagem FROM validacoes") is False


def test_rf31_a03_revalidar_simples_esgotado_na_mesma_viagem_e_aceite(base, validador, relogio):
    bilhete = comprar("SIMPLES")
    instante = relogio.agora = relogio.agora + timedelta(minutes=10)
    assert validar(validador, corpo(bilhete["codigo"], instante)).status_code == 201
    assert _bilhete(base, bilhete["id"])[0] == 0
    outbox_antes = _contar(base, "outbox")
    resposta = validar(
        validador, corpo(bilhete["codigo"], instante + timedelta(minutes=1)), chave="outra"
    )
    assert resposta.status_code == 200
    assert (resposta.json()["resultado"], resposta.json()["revalidacao"]) == ("aceite", True)
    assert _bilhete(base, bilhete["id"])[0] == 0
    assert _contar(base, "validacoes") == 1
    assert _contar(base, "outbox") == outbox_antes


@pytest.mark.parametrize(
    ("minutos", "motivo"), [(-1, "antes_da_compra"), (60, "expirado")]
)
def test_rf33_recusadas_nao_escrevem_na_base(base, validador, relogio, minutos, motivo):
    bilhete = comprar("SIMPLES")
    instante = bilhete["comprado_em"] + timedelta(minutes=minutos)
    relogio.agora = max(relogio.agora, instante)
    resposta = validar(validador, corpo(bilhete["codigo"], instante))
    assert resposta.json()["motivo"] == motivo
    assert _contar(base, "validacoes") == 0
    assert _validados(base) == []
    assert _bilhete(base, bilhete["id"])[:2] == (1, None)


def test_rf33_inexistente_e_esgotado_na_base(base, validador, relogio):
    bilhete = comprar("SIMPLES")
    assert validar(validador, corpo("nao-existe", relogio.agora)).json()["motivo"] == "inexistente"
    valida = validar(validador, corpo(bilhete["codigo"], relogio.agora), chave="k2")
    assert valida.status_code == 201
    noutra = corpo(bilhete["codigo"], relogio.agora, viagem_id="L1-U-0800")
    assert validar(validador, noutra, chave="k3").json()["motivo"] == "esgotado"
    assert _contar(base, "validacoes") == 1


def test_rf33_repeticao_e_chave_reutilizada_na_base(base, validador, relogio):
    um = comprar("DEZ_VIAGENS", chave="c1")
    outro = comprar("DEZ_VIAGENS", chave="c2")
    pedido = corpo(um["codigo"], relogio.agora)
    primeira = validar(validador, pedido)
    repetida = validar(validador, pedido)
    assert (primeira.status_code, repetida.status_code) == (201, 200)
    assert primeira.json()["validacao_id"] == repetida.json()["validacao_id"]
    assert validar(validador, corpo(outro["codigo"], relogio.agora)).status_code == 409
    assert validar(validador, {**pedido, "paragem_id": "P02"}).status_code == 409
    assert _contar(base, "validacoes") == 1
    assert len(_validados(base)) == 1
    assert _bilhete(base, outro["id"])[0] == 10


def test_rf34_ponto_do_outbox_esta_dentro_da_transacao(base, relogio, monkeypatch):
    bilhete = comprar("SIMPLES")

    def falha(_ligacao, _validacao):
        raise RuntimeError("outbox em baixo")

    monkeypatch.setattr(repositorio, "_depois_de_validar", falha)
    pedido = pedido_lido(bilhete["codigo"], relogio.agora)
    with pytest.raises(RuntimeError):
        repositorio.validar_bilhete(SUB_VALIDADOR, "k", pedido)
    assert _contar(base, "validacoes") == 0
    assert _bilhete(base, bilhete["id"])[:2] == (1, None)


def test_rf33_unique_por_viagem_e_a_segunda_barreira(base, relogio):
    bilhete = comprar("DEZ_VIAGENS")
    repositorio.validar_bilhete(SUB_VALIDADOR, "k1", pedido_lido(bilhete["codigo"], relogio.agora))
    with pytest.raises(Exception, match="validacoes_uma_por_viagem"):
        base.sql(
            "INSERT INTO validacoes (bilhete_id, tipo_bilhete_id, validador_id,"
            " chave_idempotencia, linha_id, viagem_id, data_servico, paragem_id, validado_em,"
            " consumiu_viagem) VALUES (%s, 'DEZ_VIAGENS', 'outro', 'k9', 'L1', 'L1-U-0700',"
            " '2026-12-01', 'P01', now(), TRUE)",
            (bilhete["id"],),
        )


# As mesmas regras nos dois modos


def _normalizado(resultado):
    """Sem os ids gerados (uuid da validação); os instantes comparados em UTC."""
    if not isinstance(resultado, repositorio.ResultadoValidacao):
        return resultado
    validacao = None
    if resultado.validacao is not None:
        validacao = {k: v for k, v in resultado.validacao.items() if k != "id"}
        validacao["validado_em"] = validacao["validado_em"].astimezone(UTC)
    bilhete = None
    if resultado.bilhete is not None:
        bilhete = {
            k: (v.astimezone(UTC) if hasattr(v, "astimezone") else v)
            for k, v in resultado.bilhete.items()
        }
    return (resultado.decisao, validacao, bilhete, resultado.nova)


def test_rf31_mesmo_resultado_em_memoria_e_na_base(dois_modos, relogio, monkeypatch):
    codigos = {"SIMPLES": "codigo-simples", "DIARIO": "codigo-diario"}
    for tipo_id, codigo in codigos.items():
        monkeypatch.setattr(bilhetes, "gerar_codigo", lambda c=codigo: c)
        dois_modos(repositorio.comprar_bilhete, "p1", f"compra-{tipo_id}", tipo_id)
    agora = relogio.agora
    casos = [
        ("k1", pedido_lido("codigo-simples", agora)),  # aceite nova
        ("k1", pedido_lido("codigo-simples", agora)),  # repetição
        ("k2", pedido_lido("codigo-simples", agora)),  # revalidação (A-03)
        ("k3", pedido_lido("codigo-simples", agora, viagem_id="V2")),  # esgotado
        ("k1", pedido_lido("codigo-simples", agora, paragem_id="P9")),  # chave reutilizada
        ("k4", pedido_lido("nao-existe", agora)),  # inexistente
        ("k5", pedido_lido("codigo-diario", agora - timedelta(minutes=1))),  # antes da compra
        ("k6", pedido_lido("codigo-diario", agora + timedelta(hours=1))),  # passe ativado
        ("k7", pedido_lido("codigo-diario", agora + timedelta(hours=25), viagem_id="V3")),
        ("k8", pedido_lido(None, agora)),  # código fora do formato
    ]
    esperados = [
        ("aceite", True),
        ("aceite", False),
        ("aceite", False),
        ("recusada", False),
        repositorio.ChaveValidacaoReutilizada,
        ("recusada", False),
        ("recusada", False),
        ("aceite", True),
        ("recusada", False),
        ("recusada", False),
    ]
    for (chave, pedido), esperado in zip(casos, esperados, strict=True):
        em_memoria, na_base = dois_modos(repositorio.validar_bilhete, SUB_VALIDADOR, chave, pedido)
        assert _normalizado(em_memoria) == _normalizado(na_base), (chave, pedido)
        if isinstance(esperado, tuple):
            assert (na_base.decisao.resultado, na_base.nova) == esperado
        else:
            assert na_base[0] is esperado
