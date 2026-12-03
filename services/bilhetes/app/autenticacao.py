"""RNF-09: autenticação pelo token JWT do Keycloak e autorização por papel do realm.

Cópia idêntica no Core, no Bilhetes e nas Notificações (o build de cada serviço só vê a sua
pasta): quem a alterar altera as três; o scripts/verificar-copias.sh falha se divergirem.

Uso num endpoint protegido:

    @app.post("/recurso")
    def criar(utilizador: Annotated[Utilizador, Depends(exigir_papel("staff"))]): ...

O token vem no cabeçalho `Authorization: Bearer <token>`. Só se aceita RS256, com a chave do
JWKS do realm escolhida pelo `kid` do cabeçalho. As chaves ficam em cache e são renovadas
quando expiram ou quando aparece um `kid` desconhecido, no máximo uma vez a cada
INTERVALO_RENOVACAO_S. Valida-se `exp`, `iat` e `nbf` (com TOLERANCIA_S), `iss`, `typ` (só
access tokens) e `azp` (o cliente que pediu o token). O `aud` não se valida, porque o realm não
tem mapper de audiência (ver deploy/dev/keycloak/README.md).

Clientes aceites no `azp` (#86): o da Web App (KEYCLOAK_CLIENTE) e o dos validadores
(KEYCLOAK_CLIENTE_VALIDADOR, client credentials). Cada um só traz os seus papéis: num token do
cliente dos validadores só conta o papel `validador`; num token da Web App conta tudo menos o
`validador`. Assim um token da Web App nunca valida bilhetes, e um token de um validador nunca
serve nas rotas do passageiro nem do staff (mesmo que a conta de serviço tenha esses papéis).

Configuração (variáveis de ambiente, lidas em cada pedido):
- KEYCLOAK_ISSUER: o issuer tal como vem nos tokens, isto é, o URL público do realm;
- KEYCLOAK_JWKS_URL: de onde o serviço lê as chaves (o URL interno, na rede do Docker);
- KEYCLOAK_CLIENTE: o cliente da Web App aceite no `azp` (por omissão `web`);
- KEYCLOAK_CLIENTE_VALIDADOR: o cliente dos validadores (por omissão `validador`).
Sem KEYCLOAK_ISSUER ou KEYCLOAK_JWKS_URL, ou com os dois clientes iguais, as rotas protegidas
respondem 503 (falha fechada).

Respostas: sem token, ou com um token inválido por qualquer motivo, 401 sempre com a mesma
mensagem (não se diz porque falhou); token válido sem o papel, 403. Nunca se regista o token
nem os cabeçalhos (RNF-10, RNF-11): nos logs só fica a classe do erro e o `sub`.
"""

import json
import logging
import os
import threading
import time
import urllib.request
from dataclasses import dataclass
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

logger = logging.getLogger(__name__)

ALGORITMO = "RS256"
TOLERANCIA_S = 30
VALIDADE_JWKS_S = 600
INTERVALO_RENOVACAO_S = 30
TIMEOUT_JWKS_S = 3
CLIENTE_POR_OMISSAO = "web"
CLIENTE_VALIDADOR_POR_OMISSAO = "validador"
PAPEL_VALIDADOR = "validador"
_OBRIGATORIOS = ["exp", "iat", "iss", "sub"]

MENSAGEM_401 = "Autenticação necessária"
MENSAGEM_403 = "Sem permissão para esta operação"
MENSAGEM_503 = "Autenticação indisponível"


@dataclass(frozen=True)
class Utilizador:
    """Utilizador autenticado: o `sub` (id no Keycloak) e os papéis do realm."""

    sub: str
    papeis: frozenset[str]


@dataclass(frozen=True)
class _Configuracao:
    issuer: str
    jwks_url: str
    cliente: str
    cliente_validador: str


class TokenInvalido(Exception):
    """O token não é aceite; `motivo` é só para os logs, nunca para a resposta."""

    def __init__(self, motivo: str):
        super().__init__(motivo)
        self.motivo = motivo


class AutenticacaoIndisponivel(Exception):
    """Sem configuração ou sem chaves do Keycloak: não é possível validar tokens."""


def _configuracao() -> _Configuracao:
    issuer = os.getenv("KEYCLOAK_ISSUER")
    jwks_url = os.getenv("KEYCLOAK_JWKS_URL")
    if not issuer or not jwks_url:
        logger.error("autenticação sem configuração: faltam KEYCLOAK_ISSUER ou KEYCLOAK_JWKS_URL")
        raise AutenticacaoIndisponivel
    cliente = os.getenv("KEYCLOAK_CLIENTE") or CLIENTE_POR_OMISSAO
    validador = os.getenv("KEYCLOAK_CLIENTE_VALIDADOR") or CLIENTE_VALIDADOR_POR_OMISSAO
    if cliente == validador:
        # Não se saberia que papéis contam: falha fechada
        logger.error("autenticação mal configurada: KEYCLOAK_CLIENTE igual ao do validador")
        raise AutenticacaoIndisponivel
    return _Configuracao(issuer, jwks_url, cliente, validador)


def _papeis_do_cliente(papeis: frozenset[str], azp: str, configuracao: _Configuracao):
    """#86: só os papéis que o cliente do token pode usar (o validador só no seu cliente)."""
    if azp == configuracao.cliente_validador:
        return papeis & {PAPEL_VALIDADOR}
    return papeis - {PAPEL_VALIDADOR}


def _obter_jwks(url: str) -> dict:
    """Lê o JWKS do Keycloak (a biblioteca padrão chega, sem outra dependência HTTP)."""
    with urllib.request.urlopen(url, timeout=TIMEOUT_JWKS_S) as resposta:
        return json.load(resposta)


def _chaves_de_assinatura(conjunto) -> dict:
    """Chaves RSA de assinatura do JWKS, por `kid`. As outras (p. ex. a RSA-OAEP de cifra que
    o Keycloak também publica) ficam de fora."""
    chaves = {}
    for jwk in conjunto.get("keys", []) if isinstance(conjunto, dict) else []:
        if not isinstance(jwk, dict) or jwk.get("kty") != "RSA" or not jwk.get("kid"):
            continue
        if jwk.get("use", "sig") != "sig" or jwk.get("alg", ALGORITMO) != ALGORITMO:
            continue
        try:
            chaves[jwk["kid"]] = jwt.PyJWK.from_dict(jwk, algorithm=ALGORITMO)
        except jwt.PyJWTError:
            continue
    return chaves


class ChavesJWKS:
    """Cache das chaves públicas do realm.

    Renova quando a cache tem mais de VALIDADE_JWKS_S ou quando o `kid` não está lá, mas
    nunca mais do que uma tentativa a cada INTERVALO_RENOVACAO_S: um `kid` inventado não põe
    o serviço a fazer pedidos ao Keycloak. Sem chaves válidas (nunca obtidas, ou expiradas e o
    Keycloak não responde), lança AutenticacaoIndisponivel.
    """

    def __init__(self, obter=_obter_jwks, relogio=time.monotonic):
        self._obter = obter
        self._relogio = relogio
        self._trinco = threading.Lock()
        self._url = None
        self._chaves = {}
        self._obtidas_em = None
        self._tentativa_em = None

    def _validas(self, agora: float) -> bool:
        return self._obtidas_em is not None and agora - self._obtidas_em < VALIDADE_JWKS_S

    def chave(self, url: str, kid: str):
        with self._trinco:
            agora = self._relogio()
            if url != self._url:
                self._url, self._chaves, self._obtidas_em, self._tentativa_em = url, {}, None, None
            pode_tentar = (
                self._tentativa_em is None or agora - self._tentativa_em >= INTERVALO_RENOVACAO_S
            )
            if (not self._validas(agora) or kid not in self._chaves) and pode_tentar:
                self._renovar(url, agora)
            if not self._validas(agora):
                raise AutenticacaoIndisponivel
            chave = self._chaves.get(kid)
        if chave is None:
            raise TokenInvalido("kid desconhecido")
        return chave

    def _renovar(self, url: str, agora: float) -> None:
        self._tentativa_em = agora
        try:
            chaves = _chaves_de_assinatura(self._obter(url))
        except Exception as erro:  # rede, JSON, timeout: o Keycloak não deu as chaves
            logger.warning(
                "chaves do Keycloak indisponíveis", extra={"dados": {"erro": type(erro).__name__}}
            )
            return
        self._chaves, self._obtidas_em = chaves, agora
        logger.info("chaves do Keycloak obtidas", extra={"dados": {"chaves": len(chaves)}})


chaves = ChavesJWKS()


def validar_token(token: str) -> Utilizador:
    """RNF-09: valida o access token e devolve o utilizador; lança TokenInvalido se não serve."""
    configuracao = _configuracao()
    try:
        cabecalho = jwt.get_unverified_header(token)
    except jwt.PyJWTError as erro:
        raise TokenInvalido(type(erro).__name__) from None
    # Antes de procurar a chave: recusa alg none, HS256 e outros sem ir ao JWKS
    if cabecalho.get("alg") != ALGORITMO:
        raise TokenInvalido("algoritmo")
    kid = cabecalho.get("kid")
    if not isinstance(kid, str) or not kid:
        raise TokenInvalido("sem kid")
    chave = chaves.chave(configuracao.jwks_url, kid)
    try:
        conteudo = jwt.decode(
            token,
            chave,
            algorithms=[ALGORITMO],
            issuer=configuracao.issuer,
            leeway=TOLERANCIA_S,
            options={"require": _OBRIGATORIOS, "verify_aud": False},
        )
    except jwt.PyJWTError as erro:
        raise TokenInvalido(type(erro).__name__) from None
    # Só access tokens (o ID token tem typ "ID") pedidos por um dos clientes configurados
    if conteudo.get("typ") != "Bearer":
        raise TokenInvalido("typ")
    azp = conteudo.get("azp")
    if azp not in (configuracao.cliente, configuracao.cliente_validador):
        raise TokenInvalido("azp")
    sub = conteudo.get("sub")
    if not isinstance(sub, str) or not sub:
        raise TokenInvalido("sub")
    acesso = conteudo.get("realm_access")
    papeis = acesso.get("roles") if isinstance(acesso, dict) else None
    if not isinstance(papeis, list):
        papeis = []
    lidos = frozenset(p for p in papeis if isinstance(p, str))
    return Utilizador(sub=sub, papeis=_papeis_do_cliente(lidos, azp, configuracao))


_portador = HTTPBearer(
    auto_error=False, description="Access token do Keycloak (realm metroisjustabus)"
)


def utilizador_autenticado(
    credenciais: Annotated[HTTPAuthorizationCredentials | None, Depends(_portador)],
) -> Utilizador:
    """RNF-09: dependência que exige um token válido; 401 sem token ou com token inválido."""
    if credenciais is None:  # sem cabeçalho, ou com um esquema que não é Bearer
        raise _nao_autenticado()
    try:
        return validar_token(credenciais.credentials)
    except TokenInvalido as erro:
        logger.info("token recusado", extra={"dados": {"motivo": erro.motivo}})
        raise _nao_autenticado() from None
    except AutenticacaoIndisponivel:
        raise HTTPException(status_code=503, detail=MENSAGEM_503) from None


def exigir_papel(papel: str):
    """RNF-09: dependência que exige um token válido com o papel do realm; 403 sem o papel."""

    def dependencia(
        utilizador: Annotated[Utilizador, Depends(utilizador_autenticado)],
    ) -> Utilizador:
        if papel not in utilizador.papeis:
            logger.info("acesso recusado", extra={"dados": {"sub": utilizador.sub, "papel": papel}})
            raise HTTPException(status_code=403, detail=MENSAGEM_403)
        return utilizador

    return dependencia


def _nao_autenticado() -> HTTPException:
    return HTTPException(
        status_code=401, detail=MENSAGEM_401, headers={"WWW-Authenticate": "Bearer"}
    )
