"""RF-36: simulador de validador, com o HTTP simulado (sem rede nem Keycloak)."""

import json
from urllib.parse import parse_qs

import pytest

from simulador import nucleo
from simulador.nucleo import ErroRede, Simulador, main

SEGREDO = "segredo-super-secreto-123"
CODIGOS = ["CODIGOAAAAAAAAAAAAAAAA", "CODIGOBBBBBBBBBBBBBBBB"]
HORARIO = {
    "linha_id": "L1",
    "data": "2026-12-03",
    "viagens": [
        {
            "id": "V1",
            "estado": "prevista",
            "passagens": [{"paragem_id": "P1"}, {"paragem_id": "P2", "servida": False}],
        },
        {"id": "V2", "estado": "cancelada", "passagens": [{"paragem_id": "P1"}]},
    ],
}


class Rede:
    """HTTP falso: regista os pedidos e responde conforme a rota."""

    def __init__(self, validacoes=None):
        self.pedidos = []
        self.validacoes = list(validacoes or [])
        self.tokens = 0

    def __call__(self, metodo, url, cabecalhos=None, corpo=None, tempo=10):
        self.pedidos.append((metodo, url, cabecalhos or {}, corpo))
        if url.endswith("/token"):
            self.tokens += 1
            return 200, {"access_token": f"tok{self.tokens}", "expires_in": 300}
        if url.endswith("/linhas"):
            return 200, [{"id": "L1", "nome": "x"}]
        if url.endswith("/horario"):
            return 200, HORARIO
        resposta = self.validacoes.pop(0) if self.validacoes else (
            200, {"resultado": "aceite", "motivo": None, "revalidacao": False}
        )
        if isinstance(resposta, Exception):
            raise resposta
        return resposta

    def validacoes_enviadas(self):
        return [p for p in self.pedidos if p[1].endswith("/validacoes")]


class Relogio:
    def __init__(self):
        self.t = 0.0
        self.esperas = []

    def __call__(self):
        return self.t

    def dormir(self, segundos):
        self.esperas.append(segundos)
        self.t += segundos


def montar(rede, linhas=None, **opcoes):
    saida = [] if linhas is None else linhas
    relogio = Relogio()
    padrao = dict(
        url_bilhetes="http://localhost:8001",
        url_core="http://localhost:8000",
        url_keycloak="http://localhost:8080",
        segredo=SEGREDO,
        codigos=CODIGOS,
        ritmo=2.0,
        duracao=3.0,
        semente=1,
        http=rede,
        relogio=relogio,
        dormir=relogio.dormir,
        saida=saida.append,
    )
    padrao.update(opcoes)
    return Simulador(**padrao), saida, relogio


def test_rf36_cada_pedido_leva_chave_nova_e_so_o_post_validacoes():
    rede = Rede()
    sim, saida, _ = montar(rede)
    sim.correr(sim.carregar_viagens())
    enviados = rede.validacoes_enviadas()
    assert len(enviados) == 6  # 2 pedidos/s durante 3 s
    chaves = [p[2]["Idempotency-Key"] for p in enviados]
    assert len(set(chaves)) == 6
    assert all(p[0] == "POST" and p[2]["Authorization"].startswith("Bearer ") for p in enviados)
    corpo = json.loads(enviados[0][3])
    assert set(corpo) == {
        "codigo", "linha_id", "viagem_id", "data_servico", "paragem_id", "instante"
    }
    assert (corpo["viagem_id"], corpo["paragem_id"]) == ("V1", "P1")
    assert corpo["data_servico"] == "2026-12-03"
    assert corpo["instante"].endswith("Z")


def test_rf36_token_por_client_credentials_no_cliente_validador():
    rede = Rede()
    sim, _, _ = montar(rede)
    sim.correr(sim.carregar_viagens())
    pedido = next(p for p in rede.pedidos if p[1].endswith("/token"))
    assert pedido[1] == "http://localhost:8080/realms/metroisjustabus/protocol/openid-connect/token"
    campos = parse_qs(pedido[3].decode())
    assert campos["grant_type"] == ["client_credentials"]
    assert campos["client_id"] == ["validador"]


def test_rf36_repeticao_por_rede_usa_a_mesma_chave():
    rede = Rede(validacoes=[ErroRede(), (503, None)])
    sim, saida, _ = montar(rede, duracao=0.5)
    sim.correr(sim.carregar_viagens())
    enviados = rede.validacoes_enviadas()
    assert len(enviados) == 3
    assert len({p[2]["Idempotency-Key"] for p in enviados}) == 1
    assert sim.aceites == 1 and not sim.erros


def test_rf36_falha_persistente_conta_como_erro_e_continua():
    rede = Rede(validacoes=[ErroRede()] * 3)
    sim, saida, _ = montar(rede, duracao=1.0)
    sim.correr(sim.carregar_viagens())
    assert sim.erros["rede"] == 1
    assert sim.aceites == 1
    assert any("resultado=erro motivo=rede" in linha for linha in saida)


def test_rf36_401_renova_o_token_uma_vez():
    rede = Rede(validacoes=[(401, None)])
    sim, _, _ = montar(rede, duracao=0.5)
    sim.correr(sim.carregar_viagens())
    assert rede.tokens == 2
    assert sim.aceites == 1


def test_rf36_ritmo_respeitado_pelo_relogio():
    rede = Rede()
    sim, _, relogio = montar(rede, ritmo=20.0, duracao=1.0)
    sim.correr(sim.carregar_viagens())
    assert len(rede.validacoes_enviadas()) == 20
    assert relogio.t == pytest.approx(0.95)


@pytest.mark.parametrize("ritmo", ["21", "0", "-1"])
def test_rf36_ritmo_acima_do_maximo_ou_invalido_e_recusado(ritmo, capsys):
    codigo = main(["--ritmo", ritmo, "--recusadas", "100"], {nucleo.VARIAVEL_SEGREDO: SEGREDO})
    assert codigo == 2
    assert "--ritmo" in capsys.readouterr().err


@pytest.mark.parametrize(
    "opcao,url",
    [
        ("--url-bilhetes", "https://metro.exemplo.pt"),
        ("--url-core", "http://8.8.8.8:8000"),
        ("--url-keycloak", "http://keycloak.publico.pt"),
    ],
)
def test_rf36_recusa_urls_publicos(opcao, url, capsys):
    codigo = main([opcao, url, "--recusadas", "100"], {nucleo.VARIAVEL_SEGREDO: SEGREDO})
    assert codigo == 2
    assert "URL recusado" in capsys.readouterr().err


def test_rf36_aceita_localhost_e_ips_privados_e_so_com_flag_os_publicos():
    for url in ("http://localhost:8001", "http://127.0.0.1", "http://10.17.0.206:8001",
                "http://192.168.1.5"):
        assert nucleo.url_permitida(url)
    for url in ("https://metro.exemplo.pt", "http://8.8.8.8", "ftp://localhost", "localhost"):
        assert not nucleo.url_permitida(url)


def test_rf36_permitir_producao_deixa_passar_o_url_publico(monkeypatch):
    rede = Rede()
    saida = []
    codigo = main(
        ["--url-bilhetes", "https://metro.exemplo.pt", "--permitir-producao",
         "--recusadas", "100", "--duracao", "1", "--ritmo", "1"],
        {nucleo.VARIAVEL_SEGREDO: SEGREDO},
        http=rede, saida=saida.append,
    )
    assert codigo == 0
    assert rede.validacoes_enviadas()[0][1] == "https://metro.exemplo.pt/validacoes"


def test_rf36_sem_segredo_termina_com_mensagem_clara(capsys):
    codigo = main(["--recusadas", "100"], {})
    assert codigo == 2
    assert nucleo.VARIAVEL_SEGREDO in capsys.readouterr().err


def test_rf36_segredo_e_codigos_nunca_na_saida(tmp_path, capsys):
    ficheiro = tmp_path / "bilhetes.codigos"
    ficheiro.write_text("\n".join(CODIGOS) + "\nnao e um codigo!\n", encoding="utf-8")
    recusa = (200, {"resultado": "recusada", "motivo": "expirado"})
    rede = Rede(validacoes=[recusa, (500, None)] * 2)
    saida = []
    main(
        ["--codigos", str(ficheiro), "--duracao", "2", "--ritmo", "2", "--semente", "3"],
        {nucleo.VARIAVEL_SEGREDO: SEGREDO},
        http=rede, saida=saida.append, dormir=lambda s: None,
    )
    texto = "\n".join(saida) + capsys.readouterr().out + capsys.readouterr().err
    assert SEGREDO not in texto
    assert not any(c in texto for c in CODIGOS)
    enviados = [json.loads(p[3])["codigo"] for p in rede.validacoes_enviadas()]
    assert set(enviados) <= set(CODIGOS)
    assert "expirado" in texto and "resumo" in texto


def test_rf36_erro_do_token_nao_mostra_o_segredo(capsys):
    def http(metodo, url, cabecalhos=None, corpo=None, tempo=10):
        return 401, {"error": "unauthorized_client", "eco": SEGREDO}

    codigo = main(["--recusadas", "100"], {nucleo.VARIAVEL_SEGREDO: SEGREDO}, http=http)
    saida = capsys.readouterr()
    assert codigo == 2
    assert SEGREDO not in saida.out + saida.err
    assert "estado 401" in saida.err


def test_rf36_recusadas_gera_codigos_inexistentes_e_resume_por_motivo():
    rede = Rede()
    sim, saida, _ = montar(rede, recusadas=100.0, duracao=2.0)
    sim.correr(sim.carregar_viagens())
    usados = {json.loads(p[3])["codigo"] for p in rede.validacoes_enviadas()}
    assert usados.isdisjoint(CODIGOS) and all(len(c) == 22 for c in usados)
    sim2, saida2, _ = montar(
        Rede(validacoes=[(200, {"resultado": "recusada", "motivo": "inexistente"})] * 4),
        recusadas=100.0, duracao=2.0,
    )
    sim2.correr(sim2.carregar_viagens())
    assert sim2.recusadas_por_motivo["inexistente"] == 4
    assert "  inexistente: 4" in saida2 and "recusadas: 4" in saida2


def test_rf36_mesma_semente_repete_a_sequencia():
    def corrida():
        rede = Rede()
        sim, _, _ = montar(rede, semente=42)
        sim.correr(sim.carregar_viagens())
        return [(json.loads(p[3])["codigo"], p[2]["Idempotency-Key"])
                for p in rede.validacoes_enviadas()]

    assert corrida() == corrida()


def test_rf36_so_viagens_nao_canceladas_e_paragens_servidas():
    sim, _, _ = montar(Rede())
    assert sim.carregar_viagens() == [("L1", "V1", "2026-12-03", "P1")]


def test_rf36_sem_viagens_hoje_termina_com_mensagem():
    def http(metodo, url, cabecalhos=None, corpo=None, tempo=10):
        return (200, []) if url.endswith("/linhas") else (200, {})

    sim, _, _ = montar(http)
    with pytest.raises(nucleo.ErroSimulador):
        sim.carregar_viagens()
