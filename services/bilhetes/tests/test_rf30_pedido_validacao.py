"""RF-30: formato do pedido de validação (app/validacao.py) e as respostas 400 e 422.

A janela do instante: no máximo 24 h antes e 5 min depois da receção do pedido, com os limites
aceites. A receção é o bilhetes.agora() (fixture relogio).
"""

from datetime import date, datetime, timedelta

import pytest

from app import bilhetes, dados, validacao
from app.repositorio import DadosInvalidos
from tests.apoio_validacao import comprar, corpo, validar

CHEGADA = datetime(2026, 12, 1, 9, 30, tzinfo=bilhetes.FUSO)


@pytest.fixture(autouse=True)
def sem_base_de_dados(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)


def _ler(**campos):
    return validacao.ler_pedido(corpo("codigo-valido", CHEGADA, **campos), CHEGADA)


def _mensagem(**campos):
    with pytest.raises(DadosInvalidos) as erro:
        _ler(**campos)
    return erro.value.mensagem


def test_rf30_pedido_completo_e_convertido():
    lido = _ler(instante="2026-12-01T09:29:00Z")
    assert lido == {
        "codigo": "codigo-valido",
        "linha_id": "L1",
        "viagem_id": "L1-U-0700",
        "data_servico": date(2026, 12, 1),
        "paragem_id": "P01",
        "instante": datetime(2026, 12, 1, 9, 29, tzinfo=bilhetes.FUSO),
    }
    assert lido["instante"].tzinfo == bilhetes.FUSO


@pytest.mark.parametrize("campo", validacao.CAMPOS)
def test_rf30_campo_em_falta_da_422(campo):
    pedido = corpo("codigo-valido", CHEGADA)
    del pedido[campo]
    with pytest.raises(DadosInvalidos, match=campo):
        validacao.ler_pedido(pedido, CHEGADA)


@pytest.mark.parametrize("campo", ["validador_id", "passageiro_id", "sub", "resultado"])
def test_rf30_campos_a_mais_dao_422(campo):
    assert "não são permitidos" in _mensagem(**{campo: "x"})


@pytest.mark.parametrize("codigo", [123, ["a"], {"a": 1}, True])
def test_rf30_codigo_que_nao_e_texto_da_422(codigo):
    assert "codigo" in _mensagem(codigo=codigo)


@pytest.mark.parametrize("codigo", ["", "a" * 65, "com espaço", "ç", "a/b", "a.b"])
def test_rf30_codigo_fora_do_formato_fica_inexistente_sem_ir_a_base(codigo):
    assert _ler(codigo=codigo)["codigo"] is None


@pytest.mark.parametrize(
    ("campo", "valor"),
    [
        ("linha_id", "L" * 11),
        ("linha_id", "L 1"),
        ("linha_id", 1),
        ("viagem_id", "V" * 21),
        ("viagem_id", "V;1"),
        ("paragem_id", ""),
        ("paragem_id", "P" * 11),
    ],
)
def test_rf30_ids_da_rede_fora_do_formato_dao_422(campo, valor):
    assert campo in _mensagem(**{campo: valor})


@pytest.mark.parametrize(
    "valor", ["2026-12-1", "01-12-2026", "2026-02-30", "2026-12-01T00:00:00", 20261201]
)
def test_rf30_data_servico_invalida_da_422(valor):
    assert "data_servico" in _mensagem(data_servico=valor)


@pytest.mark.parametrize(
    "valor",
    [
        "2026-12-01T09:29:00",  # sem fuso
        "2026-12-01T09:29+00:00",  # sem segundos
        "2026-12-01 09:29:00Z",
        "2026-12-01T25:00:00Z",
        "ontem",
        1764581340,
    ],
)
def test_rf30_instante_invalido_da_422(valor):
    assert "instante inválido" in _mensagem(instante=valor)


# Janela do instante


@pytest.mark.parametrize(
    "deslocamento",
    [-validacao.MAX_ATRASO_INSTANTE, timedelta(0), validacao.MAX_AVANCO_INSTANTE],
)
def test_rf30_instante_nos_limites_da_janela_e_aceite(deslocamento):
    instante = CHEGADA + deslocamento
    assert _ler(instante=instante.isoformat())["instante"] == instante


@pytest.mark.parametrize(
    "deslocamento",
    [
        -validacao.MAX_ATRASO_INSTANTE - timedelta(seconds=1),
        validacao.MAX_AVANCO_INSTANTE + timedelta(seconds=1),
    ],
)
def test_rf30_instante_um_segundo_fora_da_janela_da_422_com_a_mesma_mensagem(deslocamento):
    instante = CHEGADA + deslocamento
    assert _mensagem(instante=instante.isoformat()) == validacao.MENSAGEM_JANELA


def test_rf30_janela_compara_em_utc_noutro_fuso():
    # 09:35:00 em Lisboa (inverno) escrito como 10:35:00+01:00: 5 min depois, ainda aceite
    assert _ler(instante="2026-12-01T10:35:00+01:00")["instante"] == CHEGADA + timedelta(minutes=5)
    assert _mensagem(instante="2026-12-01T10:35:01+01:00") == validacao.MENSAGEM_JANELA


def test_rf30_limites_sao_24_horas_e_5_minutos():
    assert validacao.MAX_ATRASO_INSTANTE == timedelta(hours=24)
    assert validacao.MAX_AVANCO_INSTANTE == timedelta(minutes=5)


# Pela API


def test_rf30_instante_fora_da_janela_pela_api_da_422_e_nao_valida(validador, relogio):
    bilhete = comprar()
    for deslocamento in (timedelta(hours=-24, seconds=-1), timedelta(minutes=5, seconds=1)):
        resposta = validar(validador, corpo(bilhete["codigo"], relogio.agora + deslocamento))
        assert resposta.status_code == 422
        assert resposta.json() == {"detail": validacao.MENSAGEM_JANELA}
    assert dados.VALIDACOES == []


def test_rf30_instante_nos_limites_pela_api_e_aceite(validador, relogio):
    bilhete = comprar("DEZ_VIAGENS")
    relogio.agora += timedelta(hours=24)
    resposta = validar(validador, corpo(bilhete["codigo"], relogio.agora - timedelta(hours=24)))
    assert resposta.status_code == 201, resposta.text


def test_rf30_corpo_que_nao_e_objeto_da_422(validador, relogio):
    resposta = validar(validador, ["não", "é", "objeto"])
    assert resposta.status_code == 422


@pytest.mark.parametrize("chave", [None, "", "com espaco", "a/b", "a" * 101])
def test_rf33_sem_chave_ou_chave_invalida_da_400(validador, relogio, chave):
    bilhete = comprar()
    cabecalhos = dict(validador)
    if chave is not None:
        cabecalhos["Idempotency-Key"] = chave
    resposta = validar(cabecalhos, corpo(bilhete["codigo"], relogio.agora), chave=None)
    assert resposta.status_code == 400
    assert dados.VALIDACOES == []


def test_rf30_mensagens_nao_repetem_os_valores(validador, relogio):
    resposta = validar(validador, corpo("x", relogio.agora, linha_id="LINHA-SECRETA-123"))
    assert resposta.status_code == 422
    assert "LINHA-SECRETA-123" not in resposta.text
