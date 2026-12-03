"""Preparação da base de testes de integração das Notificações (#92, como a #25 do Bilhetes).

Importar como tests.integracao. A base chama-se sempre metro_testes (a pipeline e o script
local criam-na assim) e é a única onde se apaga o esquema: noutra base, o teste falha antes
de apagar seja o que for.
"""

import os
import time
from pathlib import Path

import psycopg
import pytest

VARIAVEL_URL = "TESTES_DATABASE_URL"
VARIAVEL_INIT_DB = "TESTES_INIT_DB"
BASE_TESTES = "metro_testes"
# Tempo máximo de qualquer espera nos testes de concorrência: falham, nunca ficam pendurados
LIMITE_S = 15

PASTA = Path(__file__).resolve().parent


def _pasta_init_db() -> Path:
    """TESTES_INIT_DB ou, fora do contentor de testes, a pasta do próprio repositório."""
    if os.getenv(VARIAVEL_INIT_DB):
        return Path(os.environ[VARIAVEL_INIT_DB])
    # services/notificacoes/tests/integracao -> raiz do repositório
    return PASTA.parent.parent.parent.parent / "deploy" / "dev" / "init-db-notificacoes"


def scripts_init_db() -> list[Path]:
    """Os scripts NN-*.sql por ordem do nome; sem scripts o teste falha (nunca é saltado)."""
    pasta = _pasta_init_db()
    scripts = sorted(pasta.glob("[0-9][0-9]-*.sql"))
    if not scripts:
        pytest.fail(
            f"Não há scripts NN-*.sql em {pasta}: definir {VARIAVEL_INIT_DB}", pytrace=False
        )
    return scripts


def confirmar_base_de_testes(ligacao) -> None:
    """Falha o teste, sem apagar nada, se a ligação não for à base metro_testes."""
    nome = ligacao.execute("SELECT current_database()").fetchone()[0]
    if nome != BASE_TESTES:
        pytest.fail(
            f"Recuso apagar o esquema: a base é {nome!r}, e os testes de integração só correm "
            f"na base {BASE_TESTES!r}",
            pytrace=False,
        )


def correr_script(ligacao, script: Path) -> None:
    """Corre um script inteiro (sem parâmetros, o psycopg aceita vários comandos)."""
    ligacao.execute(script.read_text(encoding="utf-8"))


def preparar_esquema(url: str) -> None:
    """Confirma a base, apaga o esquema public e corre os scripts por ordem."""
    scripts = scripts_init_db()
    with psycopg.connect(url, autocommit=True) as ligacao:
        confirmar_base_de_testes(ligacao)
        ligacao.execute("DROP SCHEMA public CASCADE")
        ligacao.execute("CREATE SCHEMA public")
        for script in scripts:
            correr_script(ligacao, script)


class Base:
    """A base de testes já preparada; `sql` corre um comando em autocommit."""

    def __init__(self, url: str):
        self.url = url

    def sql(self, texto: str, parametros=()):
        with psycopg.connect(self.url, autocommit=True) as ligacao:
            cursor = ligacao.execute(texto, parametros)
            return cursor.fetchall() if cursor.description else None

    def valor(self, texto: str, parametros=()):
        """O primeiro valor da primeira linha."""
        return self.sql(texto, parametros)[0][0]

    def esperar_que_fique_bloqueada(self, pid_que_bloqueia: int) -> None:
        """Espera, no máximo LIMITE_S, que uma ligação fique à espera de um bloqueio do pid
        dado (pg_stat_activity, como no Core, #52); senão o teste falha."""
        limite = time.monotonic() + LIMITE_S
        while time.monotonic() < limite:
            bloqueadas = self.valor(
                "SELECT count(*) FROM pg_stat_activity"
                " WHERE wait_event_type = 'Lock' AND %s = ANY(pg_blocking_pids(pid))",
                (pid_que_bloqueia,),
            )
            if bloqueadas:
                return
            time.sleep(0.05)
        pytest.fail(f"Nenhuma ligação ficou à espera do bloqueio em {LIMITE_S} s", pytrace=False)
