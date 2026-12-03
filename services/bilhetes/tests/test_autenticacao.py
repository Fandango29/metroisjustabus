"""RNF-09: validação do token do Keycloak e do papel, numa app de teste com uma rota protegida.

Cópia idêntica nos três serviços, como o app/autenticacao.py que testa (ver
scripts/verificar-copias.sh). Os papéis de cada serviço testam-se nos testes do próprio
serviço: no Core, nas rotas do staff (test_rf10_rf11_perturbacoes.py); no Bilhetes e nas
Notificações, em test_rf51_papeis.py.
"""

import base64
import hashlib
import hmac
import json
import logging
import time
from typing import Annotated

import pytest
from cryptography.hazmat.primitives import serialization
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from app import autenticacao
from app.autenticacao import Utilizador, exigir_papel
from app.observabilidade import MiddlewareCorrelacao
from tests.tokens import EMISSOR, KID, SEM, SUB_STAFF, URL_JWKS, jwk_publico, nova_chave

app_teste = FastAPI()
app_teste.add_middleware(MiddlewareCorrelacao)


@app_teste.get("/protegido")
def protegido(utilizador: Annotated[Utilizador, Depends(exigir_papel("staff"))]):
    return {"sub": utilizador.sub}


@app_teste.get("/so-validador")
def so_validador(utilizador: Annotated[Utilizador, Depends(exigir_papel("validador"))]):
    return {"sub": utilizador.sub}


cliente = TestClient(app_teste)
NAO_AUTENTICADO = {"detail": "Autenticação necessária"}


def _pedir(token=None, cabecalhos=None, caminho="/protegido"):
    if token is not None:
        cabecalhos = {"Authorization": f"Bearer {token}"}
    return cliente.get(caminho, headers=cabecalhos or {})


def _b64(dados: bytes) -> str:
    return base64.urlsafe_b64encode(dados).rstrip(b"=").decode("ascii")


def _token_a_mao(cabecalho, conteudo, assinar):
    """Token montado sem o PyJWT, que se recusa a gerar alg none ou HS256 com chave PEM."""
    entrada = f"{_b64(json.dumps(cabecalho).encode())}.{_b64(json.dumps(conteudo).encode())}"
    return f"{entrada}.{_b64(assinar(entrada.encode('ascii')))}"


def _conteudo_valido():
    agora = int(time.time())
    return {
        "iss": EMISSOR,
        "sub": SUB_STAFF,
        "azp": "web",
        "typ": "Bearer",
        "iat": agora,
        "exp": agora + 300,
        "realm_access": {"roles": ["staff"]},
    }


def _assert_401(resposta):
    assert resposta.status_code == 401
    assert resposta.json() == NAO_AUTENTICADO
    assert resposta.headers["www-authenticate"] == "Bearer"


# Com o papel


def test_rnf09_token_valido_com_staff_da_200(emissor):
    resposta = _pedir(emissor.token())
    assert resposta.status_code == 200
    assert resposta.json() == {"sub": SUB_STAFF}


def test_rnf09_token_valido_sem_staff_da_403(emissor):
    resposta = _pedir(emissor.token(papeis=("passageiro",)))
    assert resposta.status_code == 403
    assert resposta.json() == {"detail": "Sem permissão para esta operação"}


@pytest.mark.parametrize("realm_access", [SEM, None, "staff", {"roles": "staff"}, {}])
def test_rnf09_papeis_ausentes_ou_mal_formados_dao_403(emissor, realm_access):
    resposta = _pedir(emissor.token(realm_access=realm_access))
    assert resposta.status_code == 403


def test_rnf09_papel_de_cliente_com_o_nome_staff_nao_conta(emissor):
    token = emissor.token(papeis=(), resource_access={"web": {"roles": ["staff"]}})
    assert _pedir(token).status_code == 403


# Sem token ou com token inválido: 401, sempre com a mesma resposta


def test_rnf09_sem_token_da_401(jwks):
    _assert_401(_pedir())
    assert jwks.pedidos == []


@pytest.mark.parametrize(
    "autorizacao", ["Basic dXRpbGl6YWRvcjpwYXNzd29yZA==", "Bearer", "Bearer ", "Token abc"]
)
def test_rnf09_cabecalho_sem_bearer_da_401(jwks, autorizacao):
    _assert_401(_pedir(cabecalhos={"Authorization": autorizacao}))


@pytest.mark.parametrize("token", ["abc", "a.b.c", "a.b", "...", "eyJhbGciOiJSUzI1NiJ9.e30."])
def test_rnf09_token_mal_formado_da_401(jwks, token):
    _assert_401(_pedir(token))


def test_rnf09_assinatura_de_outra_chave_da_401(emissor):
    _assert_401(_pedir(emissor.token(chave=nova_chave())))


def test_rnf09_conteudo_alterado_depois_de_assinado_da_401(emissor):
    cabecalho, _, assinatura = emissor.token(papeis=("passageiro",)).split(".")
    conteudo = _b64(json.dumps(_conteudo_valido()).encode())
    _assert_401(_pedir(f"{cabecalho}.{conteudo}.{assinatura}"))


def test_rnf09_alg_none_da_401(jwks):
    cabecalho = {"alg": "none", "typ": "JWT", "kid": KID}
    token = _token_a_mao(cabecalho, _conteudo_valido(), lambda _: b"")
    _assert_401(_pedir(token))
    assert jwks.pedidos == []  # recusado antes de ir buscar chaves


def test_rnf09_hs256_assinado_com_a_chave_publica_da_401(jwks, chave_privada):
    # Ataque de confusão de algoritmo: a chave pública (conhecida) usada como segredo HMAC
    pem = chave_privada.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    for segredo in (pem, json.dumps(jwk_publico(chave_privada)).encode()):
        token = _token_a_mao(
            {"alg": "HS256", "typ": "JWT", "kid": KID},
            _conteudo_valido(),
            lambda entrada, s=segredo: hmac.new(s, entrada, hashlib.sha256).digest(),
        )
        _assert_401(_pedir(token))


def test_rnf09_expirado_da_401(emissor):
    agora = int(time.time())
    _assert_401(_pedir(emissor.token(iat=agora - 600, exp=agora - 60)))


def test_rnf09_expirado_dentro_da_tolerancia_ainda_serve(emissor):
    agora = int(time.time())
    assert _pedir(emissor.token(iat=agora - 600, exp=agora - 10)).status_code == 200


def test_rnf09_nbf_no_futuro_da_401(emissor):
    _assert_401(_pedir(emissor.token(nbf=int(time.time()) + 120)))


def test_rnf09_iat_no_futuro_da_401(emissor):
    agora = int(time.time())
    _assert_401(_pedir(emissor.token(iat=agora + 120, exp=agora + 600)))


@pytest.mark.parametrize("campo", ["exp", "iat", "iss", "sub", "typ", "azp"])
def test_rnf09_sem_campo_obrigatorio_da_401(emissor, campo):
    _assert_401(_pedir(emissor.token(**{campo: SEM})))


@pytest.mark.parametrize(
    "issuer",
    [
        "http://outro.teste/realms/metroisjustabus",
        EMISSOR + "/",
        "http://keycloak.teste/realms/master",
        URL_JWKS,
    ],
)
def test_rnf09_issuer_errado_da_401(emissor, issuer):
    _assert_401(_pedir(emissor.token(iss=issuer)))


def test_rnf09_cliente_azp_errado_da_401(emissor):
    _assert_401(_pedir(emissor.token(azp="outro-cliente")))


def test_rnf09_audiencia_nao_substitui_o_azp(emissor):
    # aud com o cliente certo não chega: quem pediu o token (azp) tem de ser o cliente web
    _assert_401(_pedir(emissor.token(azp="outro-cliente", aud="web")))


def test_rnf09_cliente_configuravel(emissor, monkeypatch):
    monkeypatch.setenv("KEYCLOAK_CLIENTE", "backoffice")
    _assert_401(_pedir(emissor.token()))
    assert _pedir(emissor.token(azp="backoffice")).status_code == 200


# Cliente dos validadores (#86): cada cliente só traz os seus papéis


def test_rnf09_token_do_validador_com_o_papel_validador_da_200(emissor):
    token = emissor.token(papeis=("validador",), azp="validador")
    assert _pedir(token, caminho="/so-validador").status_code == 200


def test_rnf09_token_da_web_com_o_papel_validador_nao_valida(emissor):
    token = emissor.token(papeis=("validador", "staff"), azp="web")
    assert _pedir(token, caminho="/so-validador").status_code == 403
    assert _pedir(token).status_code == 200  # o staff continua a valer na Web App


def test_rnf09_token_do_validador_nao_serve_nas_rotas_do_staff(emissor):
    # A conta de serviço recebe os papéis por omissão (passageiro); um staff a mais não conta
    token = emissor.token(papeis=("validador", "staff", "passageiro"), azp="validador")
    assert _pedir(token).status_code == 403
    assert _pedir(token, caminho="/so-validador").status_code == 200


def test_rnf09_token_do_validador_sem_o_papel_da_403(emissor):
    token = emissor.token(papeis=("staff",), azp="validador")
    assert _pedir(token, caminho="/so-validador").status_code == 403


def test_rnf09_cliente_do_validador_configuravel(emissor, monkeypatch):
    monkeypatch.setenv("KEYCLOAK_CLIENTE_VALIDADOR", "simulador")
    _assert_401(_pedir(emissor.token(papeis=("validador",), azp="validador")))
    token = emissor.token(papeis=("validador",), azp="simulador")
    assert _pedir(token, caminho="/so-validador").status_code == 200


def test_rnf09_clientes_iguais_falha_fechada_com_503(emissor, monkeypatch):
    monkeypatch.setenv("KEYCLOAK_CLIENTE_VALIDADOR", "web")
    resposta = _pedir(emissor.token())
    assert resposta.status_code == 503
    assert resposta.json() == {"detail": "Autenticação indisponível"}


def test_rnf09_id_token_nao_serve(emissor):
    _assert_401(_pedir(emissor.token(typ="ID", aud="web")))


@pytest.mark.parametrize("sub", ["", 123])
def test_rnf09_sub_invalido_da_401(emissor, sub):
    _assert_401(_pedir(emissor.token(sub=sub)))


def test_rnf09_sem_kid_da_401(emissor):
    _assert_401(_pedir(emissor.token(kid=SEM)))


def test_rnf09_todas_as_recusas_tem_a_mesma_resposta(emissor):
    agora = int(time.time())
    respostas = [
        _pedir(),
        _pedir("abc"),
        _pedir(emissor.token(chave=nova_chave())),
        _pedir(emissor.token(exp=agora - 600)),
        _pedir(emissor.token(iss="http://outro")),
    ]
    assert len({(r.status_code, r.text) for r in respostas}) == 1
    _assert_401(respostas[0])


# Chaves do JWKS: cache e renovação


def test_rnf09_jwks_lido_do_url_interno_uma_vez(emissor, jwks):
    for _ in range(3):
        assert _pedir(emissor.token()).status_code == 200
    assert jwks.pedidos == [URL_JWKS]


def test_rnf09_kid_desconhecido_renova_o_jwks(emissor, jwks):
    assert _pedir(emissor.token()).status_code == 200
    # O Keycloak rodou a chave: a nova aparece no JWKS e o token novo traz o kid novo
    chave_nova = nova_chave()
    jwks.conjunto = {"keys": [jwk_publico(chave_nova, "chave-nova")]}
    jwks.relogio.agora += autenticacao.INTERVALO_RENOVACAO_S
    assert _pedir(emissor.token(chave=chave_nova, kid="chave-nova")).status_code == 200
    assert len(jwks.pedidos) == 2


def test_rnf09_kid_desconhecido_logo_a_seguir_a_uma_leitura_nao_renova(emissor, jwks):
    assert _pedir(emissor.token()).status_code == 200
    jwks.relogio.agora += autenticacao.INTERVALO_RENOVACAO_S - 1
    _assert_401(_pedir(emissor.token(kid="inventado")))
    assert len(jwks.pedidos) == 1


def test_rnf09_kid_inventado_nao_martela_o_keycloak(emissor, jwks):
    assert _pedir(emissor.token()).status_code == 200
    jwks.relogio.agora += 40
    for _ in range(5):
        _assert_401(_pedir(emissor.token(kid="inventado")))
    # Só uma renovação no intervalo de 30 s
    assert len(jwks.pedidos) == 2
    jwks.relogio.agora += autenticacao.INTERVALO_RENOVACAO_S
    _assert_401(_pedir(emissor.token(kid="inventado")))
    assert len(jwks.pedidos) == 3


def test_rnf09_cache_expira_e_renova(emissor, jwks):
    assert _pedir(emissor.token()).status_code == 200
    jwks.relogio.agora += autenticacao.VALIDADE_JWKS_S - 1
    assert _pedir(emissor.token()).status_code == 200
    assert len(jwks.pedidos) == 1
    jwks.relogio.agora += 1
    assert _pedir(emissor.token()).status_code == 200
    assert len(jwks.pedidos) == 2


def test_rnf09_jwks_indisponivel_da_503_sem_repetir_pedidos(emissor, jwks):
    relogio = jwks.relogio
    jwks.conjunto = OSError("ligação recusada")
    for _ in range(3):
        resposta = _pedir(emissor.token())
        assert resposta.status_code == 503
        assert resposta.json() == {"detail": "Autenticação indisponível"}
    assert len(jwks.pedidos) == 1
    # O Keycloak volta: depois do intervalo, as chaves são lidas e o token passa
    jwks.conjunto = {"keys": [jwk_publico(emissor.chave)]}
    relogio.agora += autenticacao.INTERVALO_RENOVACAO_S
    assert _pedir(emissor.token()).status_code == 200


def test_rnf09_falha_ao_renovar_mantem_as_chaves_ainda_validas(emissor, jwks):
    assert _pedir(emissor.token()).status_code == 200
    jwks.conjunto = OSError("ligação recusada")
    jwks.relogio.agora += 60
    _assert_401(_pedir(emissor.token(kid="inventado")))
    assert _pedir(emissor.token()).status_code == 200


def test_rnf09_cache_expirada_e_keycloak_em_baixo_da_503(emissor, jwks):
    assert _pedir(emissor.token()).status_code == 200
    jwks.conjunto = OSError("ligação recusada")
    jwks.relogio.agora += autenticacao.VALIDADE_JWKS_S
    assert _pedir(emissor.token()).status_code == 503


def test_rnf09_jwks_so_aceita_chaves_rsa_de_assinatura(emissor, jwks, chave_privada):
    jwk = jwk_publico(chave_privada)
    jwks.conjunto = {
        "keys": [
            {**jwk, "use": "enc", "alg": "RSA-OAEP"},  # a chave de cifra que o Keycloak publica
            {"kty": "oct", "kid": KID, "k": "c2VncmVkbw"},
            "lixo",
            {**jwk, "kid": "sem-alg-valido", "alg": "RS999"},
        ]
    }
    _assert_401(_pedir(emissor.token()))
    jwks.conjunto = {"keys": [{**jwk, "use": "enc"}, jwk]}
    jwks.relogio.agora += autenticacao.INTERVALO_RENOVACAO_S
    assert _pedir(emissor.token()).status_code == 200


def test_rnf09_jwks_mal_formado_nao_tem_chaves(emissor, jwks):
    jwks.conjunto = ["não é um objeto"]
    _assert_401(_pedir(emissor.token()))


def test_rnf09_mudanca_de_url_do_jwks_descarta_a_cache(emissor, jwks, monkeypatch):
    assert _pedir(emissor.token()).status_code == 200
    monkeypatch.setenv("KEYCLOAK_JWKS_URL", "http://outro-interno.teste/certs")
    assert _pedir(emissor.token()).status_code == 200
    assert jwks.pedidos == [URL_JWKS, "http://outro-interno.teste/certs"]


def test_rnf09_leitura_real_do_jwks_usa_timeout(monkeypatch):
    pedidos = []

    class _Resposta:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def read(self, *_):
            return b'{"keys": []}'

    def abrir(url, timeout):
        pedidos.append((url, timeout))
        return _Resposta()

    monkeypatch.setattr(autenticacao.urllib.request, "urlopen", abrir)
    assert autenticacao._obter_jwks(URL_JWKS) == {"keys": []}
    assert pedidos == [(URL_JWKS, autenticacao.TIMEOUT_JWKS_S)]


# Configuração


@pytest.mark.parametrize("variavel", ["KEYCLOAK_ISSUER", "KEYCLOAK_JWKS_URL"])
def test_rnf09_sem_configuracao_falha_fechada_com_503(emissor, monkeypatch, variavel):
    monkeypatch.delenv(variavel)
    resposta = _pedir(emissor.token())
    assert resposta.status_code == 503
    assert resposta.json() == {"detail": "Autenticação indisponível"}


# Logs (RNF-10, RNF-11)


def test_rnf09_token_e_cabecalhos_nunca_vao_para_os_logs(emissor, caplog):
    valido = emissor.token()
    sem_papel = emissor.token(papeis=("passageiro",))
    invalido = emissor.token(chave=nova_chave())
    expirado = emissor.token(exp=int(time.time()) - 600)
    with caplog.at_level(logging.DEBUG):
        for token in (valido, sem_papel, invalido, expirado, "abc.def.ghi"):
            _pedir(token)
    assert caplog.records
    texto = "\n".join(str(vars(r)) for r in caplog.records)
    for token in (valido, sem_papel, invalido, expirado):
        for parte in token.split("."):
            assert parte not in texto
    assert "abc.def.ghi" not in texto
    assert "Bearer" not in texto
    assert "Authorization" not in texto and "authorization" not in texto


def test_rnf09_recusa_regista_so_o_motivo_e_403_so_o_sub(emissor, caplog):
    with caplog.at_level(logging.INFO, logger="app.autenticacao"):
        _pedir(emissor.token(exp=int(time.time()) - 600))
        _pedir(emissor.token(papeis=()))
    [recusado] = [r for r in caplog.records if r.getMessage() == "token recusado"]
    assert recusado.dados == {"motivo": "ExpiredSignatureError"}
    [sem_papel] = [r for r in caplog.records if r.getMessage() == "acesso recusado"]
    assert sem_papel.dados == {"sub": SUB_STAFF, "papel": "staff"}
