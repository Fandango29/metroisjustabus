"""RF-07: pesquisa de paragens e linhas por parte do nome, sem distinguir maiúsculas nem acentos.

A regra é uma só, usada em memória (str.translate) e no PostgreSQL (translate), sem a extensão
unaccent e sem migração: as letras acentuadas do português passam à letra sem acento e depois
a minúsculas. No SQL o translate vem antes do lower, para o lower só ver ASCII nestas letras
(não depende do locale da base).
"""

# Pares (com acento, sem acento), maiúsculas e minúsculas; a única fonte das duas strings
_PARES = {
    "A": "ÁÀÂÃÄ",
    "C": "Ç",
    "E": "ÉÈÊË",
    "I": "ÍÌÎÏ",
    "N": "Ñ",
    "O": "ÓÒÔÕÖ",
    "U": "ÚÙÛÜ",
}
ACENTOS = "".join(com for com in _PARES.values()) + "".join(
    com.lower() for com in _PARES.values()
)
SEM_ACENTOS = "".join(sem * len(com) for sem, com in _PARES.items()) + "".join(
    sem.lower() * len(com) for sem, com in _PARES.items()
)
_TABELA = str.maketrans(ACENTOS, SEM_ACENTOS)

TAMANHO_MAXIMO = 60
MENSAGEM_INVALIDA = f"Pesquisa inválida: usar de 1 a {TAMANHO_MAXIMO} caracteres"

# Fragmento SQL sobre uma coluna de nome; 3 parâmetros (ACENTOS, SEM_ACENTOS, padrão LIKE)
SQL_NOME_CONTEM = "lower(translate({coluna}, %s, %s)) LIKE %s ESCAPE '\\'"


def ler_q(texto: str) -> str | None:
    """O texto da pesquisa sem espaços nas pontas, ou None se ficar vazio ou passar do máximo."""
    q = texto.strip()
    if not 1 <= len(q) <= TAMANHO_MAXIMO:
        return None
    return q


def normalizar(texto: str) -> str:
    """Sem acentos e em minúsculas, como o SQL_NOME_CONTEM faz à coluna."""
    return texto.translate(_TABELA).lower()


def contem(nome: str, q: str) -> bool:
    """Em memória: o nome contém o texto da pesquisa, com a regra de normalizar."""
    return normalizar(q) in normalizar(nome)


def parametros_sql(q: str) -> tuple[str, str, str]:
    """Os 3 parâmetros do SQL_NOME_CONTEM: % e _ (e a barra) são texto, não curingas."""
    escapado = (
        normalizar(q).replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    )
    return ACENTOS, SEM_ACENTOS, f"%{escapado}%"
