"""RF-36: simulador de validador.

Faz o mesmo que um validador real: obtém um token do cliente `validador` (client credentials) e
chama POST /validacoes do Bilhetes. Nunca escreve na base. Só biblioteca padrão.

- O segredo do cliente vem só da variável VALIDADOR_CLIENT_SECRET e nunca é escrito (nem nas
  mensagens de erro: do Keycloak só se usa o estado HTTP).
- Os códigos dos bilhetes vêm de um ficheiro local e nunca são escritos na saída (RNF-10, RF-26).
- Só corre contra localhost ou IPs privados, salvo com --permitir-producao.
"""

import argparse
import ipaddress
import json
import os
import random
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections import Counter
from datetime import UTC, datetime

VARIAVEL_SEGREDO = "VALIDADOR_CLIENT_SECRET"
CLIENTE = "validador"
REALM = "metroisjustabus"
RITMO_MAXIMO = 20.0
TEMPO_LIMITE = 10
TENTATIVAS = 3
FOLGA_TOKEN = 30  # segundos antes de expirar em que se renova

_FORMATO_ID = re.compile(r"[A-Za-z0-9_-]{1,20}", re.ASCII)
_FORMATO_CODIGO = re.compile(r"[A-Za-z0-9_-]{1,64}", re.ASCII)
_ALFABETO = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-"


class ErroSimulador(Exception):
    """Erro de configuração ou de arranque; a mensagem é segura de mostrar."""


class ErroRede(Exception):
    """Falha de rede ou tempo limite (sem detalhes: podem trazer URLs)."""


def url_permitida(url: str) -> bool:
    """Só localhost ou IP privado/loopback (sem resolver nomes), por http ou https."""
    partes = urllib.parse.urlsplit(url)
    if partes.scheme not in ("http", "https") or not partes.hostname:
        return False
    if partes.hostname == "localhost":
        return True
    try:
        endereco = ipaddress.ip_address(partes.hostname)
    except ValueError:
        return False
    return endereco.is_private or endereco.is_loopback


def pedir(metodo, url, cabecalhos=None, corpo=None, tempo=TEMPO_LIMITE):
    """Um pedido HTTP: (estado, JSON ou None). Falhas de rede dão ErroRede."""
    pedido = urllib.request.Request(url, data=corpo, headers=cabecalhos or {}, method=metodo)
    try:
        with urllib.request.urlopen(pedido, timeout=tempo) as resposta:  # noqa: S310
            estado, texto = resposta.status, resposta.read()
    except urllib.error.HTTPError as erro:
        estado, texto = erro.code, erro.read()
    except (urllib.error.URLError, TimeoutError, OSError):
        raise ErroRede from None
    try:
        return estado, json.loads(texto)
    except ValueError:
        return estado, None


def ler_codigos(caminho: str) -> list[str]:
    """Os códigos válidos do ficheiro (um por linha); as linhas fora do formato ignoram-se."""
    try:
        with open(caminho, encoding="utf-8") as ficheiro:
            linhas = [linha.strip() for linha in ficheiro]
    except OSError:
        raise ErroSimulador("não foi possível ler o ficheiro dos códigos") from None
    return [linha for linha in linhas if _FORMATO_CODIGO.fullmatch(linha)]


def codigo_inexistente(aleatorio: random.Random) -> str:
    return "".join(aleatorio.choice(_ALFABETO) for _ in range(22))


class Simulador:
    def __init__(
        self,
        *,
        url_bilhetes,
        url_core,
        url_keycloak,
        segredo,
        codigos,
        recusadas=0.0,
        ritmo=1.0,
        duracao=60.0,
        semente=None,
        http=pedir,
        relogio=time.monotonic,
        dormir=time.sleep,
        agora=lambda: datetime.now(UTC),
        saida=print,
    ):
        self.bilhetes = url_bilhetes.rstrip("/")
        self.core = url_core.rstrip("/")
        self.keycloak = url_keycloak.rstrip("/")
        self._segredo = segredo
        self.codigos = codigos
        self.recusadas = recusadas
        self.ritmo = ritmo
        self.duracao = duracao
        self.aleatorio = random.Random(semente)
        self.http = http
        self.relogio = relogio
        self.dormir = dormir
        self.agora = agora
        self.saida = saida
        self._token = None
        self._token_ate = 0.0
        self.aceites = 0
        self.revalidacoes = 0
        self.recusadas_por_motivo = Counter()
        self.erros = Counter()

    # --- autenticação (a mesma de um validador real) ---

    def _obter_token(self):
        corpo = urllib.parse.urlencode(
            {
                "grant_type": "client_credentials",
                "client_id": CLIENTE,
                "client_secret": self._segredo,
            }
        ).encode()
        url = f"{self.keycloak}/realms/{REALM}/protocol/openid-connect/token"
        try:
            estado, dados = self.http(
                "POST", url, {"Content-Type": "application/x-www-form-urlencoded"}, corpo
            )
        except ErroRede:
            raise ErroRede from None
        if estado != 200 or not isinstance(dados, dict) or "access_token" not in dados:
            raise ErroSimulador(f"não foi possível obter o token (estado {estado})")
        self._token = dados["access_token"]
        self._token_ate = self.relogio() + float(dados.get("expires_in", 60)) - FOLGA_TOKEN

    def _cabecalho_token(self):
        if self._token is None or self.relogio() >= self._token_ate:
            self._obter_token()
        return self._token

    # --- viagens de hoje, do Core público ---

    def carregar_viagens(self):
        """(linha, viagem, data de serviço, paragem) de cada paragem servida das viagens de hoje."""
        try:
            estado, linhas = self.http("GET", f"{self.core}/linhas")
        except ErroRede:
            raise ErroSimulador("não foi possível ler as linhas do Core") from None
        if estado != 200 or not isinstance(linhas, list):
            raise ErroSimulador(f"não foi possível ler as linhas do Core (estado {estado})")
        viagens = []
        for linha in linhas:
            linha_id = linha.get("id") if isinstance(linha, dict) else None
            if not isinstance(linha_id, str) or not _FORMATO_ID.fullmatch(linha_id):
                continue
            caminho = urllib.parse.quote(linha_id, safe="")
            try:
                estado, horario = self.http("GET", f"{self.core}/linhas/{caminho}/horario")
            except ErroRede:
                continue
            if estado != 200 or not isinstance(horario, dict):
                continue
            data = horario.get("data")
            for viagem in horario.get("viagens", []):
                if viagem.get("estado") == "cancelada":
                    continue
                viagem_id = viagem.get("id")
                if not isinstance(viagem_id, str) or not _FORMATO_ID.fullmatch(viagem_id):
                    continue
                for passagem in viagem.get("passagens", []):
                    paragem = passagem.get("paragem_id")
                    if passagem.get("servida", True) and isinstance(paragem, str):
                        viagens.append((linha_id, viagem_id, data, paragem))
        if not viagens:
            raise ErroSimulador("o Core não devolveu viagens para hoje")
        return viagens

    # --- um pedido ---

    def _codigo(self):
        if not self.codigos or self.aleatorio.random() * 100 < self.recusadas:
            return codigo_inexistente(self.aleatorio)
        return self.aleatorio.choice(self.codigos)

    def _chave_nova(self):
        return str(uuid.UUID(int=self.aleatorio.getrandbits(128), version=4))

    def _enviar(self, corpo, chave):
        """POST /validacoes. A mesma chave em todas as tentativas; só se repete por falha de
        rede ou 5xx. Um 401 renova o token uma vez."""
        renovou = False
        ultimo = None
        for tentativa in range(TENTATIVAS):
            try:
                cabecalhos = {
                    "Authorization": f"Bearer {self._cabecalho_token()}",
                    "Content-Type": "application/json",
                    "Idempotency-Key": chave,
                }
                estado, dados = self.http(
                    "POST", f"{self.bilhetes}/validacoes", cabecalhos, json.dumps(corpo).encode()
                )
            except ErroRede:
                ultimo = (None, None)
            else:
                if estado == 401 and not renovou:
                    renovou = True
                    self._token = None
                    ultimo = (estado, dados)
                    continue
                if estado < 500:
                    return estado, dados
                ultimo = (estado, dados)
            if tentativa < TENTATIVAS - 1:
                self.dormir(0.5 * (tentativa + 1))
        return ultimo

    def um_pedido(self, viagens):
        linha, viagem, data, paragem = self.aleatorio.choice(viagens)
        corpo = {
            "codigo": self._codigo(),
            "linha_id": linha,
            "viagem_id": viagem,
            "data_servico": data,
            "paragem_id": paragem,
            "instante": self.agora().astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        estado, dados = self._enviar(corpo, self._chave_nova())
        if estado in (200, 201) and isinstance(dados, dict):
            resultado, motivo = dados.get("resultado"), dados.get("motivo")
            revalidacao = bool(dados.get("revalidacao"))
            if resultado == "aceite":
                self.aceites += 1
                self.revalidacoes += revalidacao
            else:
                self.recusadas_por_motivo[motivo or "desconhecido"] += 1
            self.saida(
                f"resultado={resultado} motivo={motivo or '-'} "
                f"revalidacao={'sim' if revalidacao else 'nao'} viagem={viagem} linha={linha}"
            )
        else:
            erro = "rede" if estado is None else f"http_{estado}"
            self.erros[erro] += 1
            self.saida(f"resultado=erro motivo={erro} viagem={viagem} linha={linha}")

    # --- ciclo e resumo ---

    def correr(self, viagens):
        inicio = self.relogio()
        intervalo = 1.0 / self.ritmo
        n = 0
        try:
            while inicio + n * intervalo < inicio + self.duracao:
                espera = inicio + n * intervalo - self.relogio()
                if espera > 0:
                    self.dormir(espera)
                self.um_pedido(viagens)
                n += 1
        except KeyboardInterrupt:
            pass
        self.resumo()

    def resumo(self):
        recusadas = sum(self.recusadas_por_motivo.values())
        erros = sum(self.erros.values())
        self.saida("--- resumo ---")
        self.saida(f"aceites: {self.aceites} (revalidações: {self.revalidacoes})")
        self.saida(f"recusadas: {recusadas}")
        for motivo, total in sorted(self.recusadas_por_motivo.items()):
            self.saida(f"  {motivo}: {total}")
        self.saida(f"erros: {erros}")
        for erro, total in sorted(self.erros.items()):
            self.saida(f"  {erro}: {total}")


def _analisar(argumentos):
    p = argparse.ArgumentParser(
        prog="python -m simulador",
        description="RF-36: simulador de validador (só dev). O segredo do cliente validador "
        f"vem da variável de ambiente {VARIAVEL_SEGREDO}.",
    )
    p.add_argument("--codigos", help="ficheiro local com um código de bilhete por linha")
    p.add_argument(
        "--recusadas", type=float, default=0.0, help="percentagem de códigos inexistentes"
    )
    p.add_argument("--url-bilhetes", default="http://localhost:8001")
    p.add_argument("--url-core", default="http://localhost:8000")
    p.add_argument("--url-keycloak", default="http://localhost:8080")
    p.add_argument("--ritmo", type=float, default=1.0, help="pedidos por segundo (máx. 20)")
    p.add_argument("--duracao", type=float, default=60.0, help="segundos")
    p.add_argument("--semente", type=int, default=None)
    p.add_argument("--permitir-producao", action="store_true", help="aceita URLs públicos")
    return p.parse_args(argumentos)


def main(argumentos=None, ambiente=None, **dependencias):
    args = _analisar(argumentos)
    ambiente = os.environ if ambiente is None else ambiente
    try:
        if not 0 < args.ritmo <= RITMO_MAXIMO:
            raise ErroSimulador(f"--ritmo tem de estar entre 0 e {RITMO_MAXIMO:g} pedidos/s")
        if args.duracao <= 0:
            raise ErroSimulador("--duracao tem de ser positiva")
        if not 0 <= args.recusadas <= 100:
            raise ErroSimulador("--recusadas tem de estar entre 0 e 100")
        if not args.permitir_producao:
            for url in (args.url_bilhetes, args.url_core, args.url_keycloak):
                if not url_permitida(url):
                    raise ErroSimulador(
                        "URL recusado: só localhost ou IPs privados "
                        "(use --permitir-producao para outros)"
                    )
        segredo = ambiente.get(VARIAVEL_SEGREDO, "")
        if not segredo:
            raise ErroSimulador(
                f"falta o segredo do cliente validador na variável {VARIAVEL_SEGREDO}"
            )
        codigos = ler_codigos(args.codigos) if args.codigos else []
        if not codigos and args.recusadas < 100:
            raise ErroSimulador("sem códigos válidos: dar --codigos ou usar --recusadas 100")
        simulador = Simulador(
            url_bilhetes=args.url_bilhetes,
            url_core=args.url_core,
            url_keycloak=args.url_keycloak,
            segredo=segredo,
            codigos=codigos,
            recusadas=args.recusadas,
            ritmo=args.ritmo,
            duracao=args.duracao,
            semente=args.semente,
            **dependencias,
        )
        viagens = simulador.carregar_viagens()
        simulador._cabecalho_token()  # falha cedo, antes do ciclo
        simulador.correr(viagens)
    except ErroRede:
        print("erro: falha de rede", file=sys.stderr)
        return 2
    except ErroSimulador as erro:
        print(f"erro: {erro}", file=sys.stderr)
        return 2
    return 0
