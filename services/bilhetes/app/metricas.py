"""RNF-12: métricas HTTP para o Prometheus (pedidos, erros e duração).

Cópia idêntica em services/{core,bilhetes,notificacoes}/app/metricas.py: alterar as três
(o scripts/verificar-copias.sh confirma-o). O nome do serviço é passado ao MiddlewareMetricas
no main.py de cada serviço.

O /metrics é servido numa porta própria (METRICAS_PORTA, 9000 nas imagens), nunca publicada nem
encaminhada pelo nginx: não existe na porta da API. Só o Prometheus o lê, pela rede interna do
compose.

Pressuposto: um só processo uvicorn por contentor (sem --workers). Com mais processos, cada um
teria os seus contadores e seria preciso o modo multiprocesso do prometheus_client.

Etiquetas: só o serviço, o método (lista fechada), o MODELO da rota (p. ex.
/bilhetes/{bilhete_id}) e o código de estado. Nunca o caminho real, a query string nem os
cabeçalhos: sem IDs, códigos de bilhete nem tokens nas etiquetas (RNF-10, RNF-11).
"""

import logging
import time

from prometheus_client import Counter, Histogram, disable_created_metrics, start_http_server

# Etiqueta única de todos os pedidos que não correspondem a nenhuma rota (404 do router)
ROTA_INEXISTENTE = "sem_rota"
# Métodos fora da lista ficam juntos: um cliente não cria séries novas com métodos inventados
METODO_OUTRO = "OUTRO"
_METODOS = frozenset({"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"})
_ETIQUETAS = ("servico", "metodo", "rota", "codigo")

_logger = logging.getLogger(__name__)

# Sem as séries *_created: não são usadas nos painéis nem nas regras
disable_created_metrics()

PEDIDOS = Counter("metro_http_pedidos", "Pedidos HTTP recebidos", _ETIQUETAS)
ERROS = Counter(
    "metro_http_erros",
    "Respostas HTTP de erro, com a classe 4xx ou 5xx",
    (*_ETIQUETAS, "classe"),
)
DURACAO = Histogram(
    "metro_http_duracao_segundos",
    "Duração dos pedidos HTTP em segundos (para o p95)",
    _ETIQUETAS,
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
)


class MiddlewareMetricas:
    """RNF-12: conta cada pedido HTTP, os erros (4xx e 5xx) e a duração.

    Adicionado depois do MiddlewareCorrelacao, fica por fora dele e vê o 500 que ele devolve
    quando há uma exceção.
    """

    def __init__(self, app, servico: str):
        self.app = app
        self.servico = servico

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        inicio = time.perf_counter()
        estado = 500

        async def enviar(mensagem):
            nonlocal estado
            if mensagem["type"] == "http.response.start":
                estado = mensagem["status"]
            await send(mensagem)

        try:
            await self.app(scope, receive, enviar)
        finally:
            _registar(self.servico, scope, estado, time.perf_counter() - inicio)


def _registar(servico: str, scope, estado: int, duracao: float) -> None:
    metodo = scope.get("method", "")
    etiquetas = {
        "servico": servico,
        "metodo": metodo if metodo in _METODOS else METODO_OUTRO,
        "rota": _modelo_da_rota(scope),
        "codigo": str(estado),
    }
    PEDIDOS.labels(**etiquetas).inc()
    DURACAO.labels(**etiquetas).observe(duracao)
    if 400 <= estado < 500:
        ERROS.labels(**etiquetas, classe="4xx").inc()
    elif estado >= 500:
        ERROS.labels(**etiquetas, classe="5xx").inc()


def _modelo_da_rota(scope) -> str:
    """O modelo da rota que o router escolheu (p. ex. /algo/{item_id}), nunca o caminho real.

    O router do FastAPI escreve a rota em scope["route"] quando encontra uma; sem rota, a
    etiqueta é sempre a mesma.
    """
    modelo = getattr(scope.get("route"), "path", None)
    return modelo if isinstance(modelo, str) and modelo else ROTA_INEXISTENTE


def arrancar_servidor(porta, endereco: str = "0.0.0.0"):
    """RNF-12: serve o /metrics numa thread, na porta dada. Devolve (servidor, thread).

    Sem porta, com uma porta inválida ou ocupada, devolve None e o serviço arranca na mesma
    (RNF-01): as métricas não estão no caminho dos pedidos.
    """
    if porta is None or not str(porta).strip():
        return None
    try:
        numero = int(str(porta).strip())
    except ValueError:
        numero = -1
    if not 0 <= numero <= 65535:
        _logger.warning("porta das métricas inválida; servidor de métricas desligado")
        return None
    try:
        return start_http_server(numero, addr=endereco)
    except OSError as erro:
        _logger.warning(
            "servidor de métricas não arrancou",
            extra={"dados": {"erro": type(erro).__name__}},
        )
        return None


def parar_servidor(instancia) -> None:
    """Para o servidor devolvido por arrancar_servidor e espera pela thread (None não faz nada)."""
    if instancia is None:
        return
    servidor, thread = instancia
    servidor.shutdown()
    servidor.server_close()
    thread.join(timeout=15)
