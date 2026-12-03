"""Subscrições e preferências sem base de dados (testes e pipeline).

Começam vazias, como as tabelas; os testes isolam-nas com fixtures autouse.
"""

import threading

# Subscrições (RF-52): dicionários com id, passageiro_id, tipo, alvo_id, ativa e criada_em
SUBSCRICOES = []
# Preferências (RF-54): passageiro_id -> {"canais": [...], "tipos_evento": [...]}
PREFERENCIAS = {}
# Trinco das escritas em memória (a base usa o UNIQUE e um bloqueio por passageiro)
TRINCO = threading.Lock()
