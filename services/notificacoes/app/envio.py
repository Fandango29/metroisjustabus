"""Canais de envio das notificações (RF-61, #96): uma interface, um canal por classe.

`Canal.enviar` é chamado só para as notificações novas (RF-62), dentro da transação que as
regista: se lançar uma exceção, a transação desfaz-se e a mensagem do evento volta a ser
entregue (pelo menos uma vez). `app` grava na caixa de entrada; `email` é simulado (sem enviar
nada nem guardar endereços). Um envio real acrescenta-se com uma classe nova e uma entrada em
CANAIS, sem mexer no resto.
"""

from abc import ABC, abstractmethod


class Canal(ABC):
    nome: str
    estado: str  # o estado que fica registado: 'entregue' ou 'simulado'

    @abstractmethod
    def enviar(self, passageiro_id: str, texto: str) -> None:
        """Entrega a notificação (já registada com o `estado` do canal)."""


class CanalApp(Canal):
    """RF-61: a caixa de entrada do passageiro (GET /notificacoes); o registo é a entrega."""

    nome = "app"
    estado = "entregue"

    def enviar(self, passageiro_id: str, texto: str) -> None:
        """Nada a fazer: o registo na tabela notificacoes já é a caixa de entrada."""


class CanalEmailSimulado(Canal):
    """RF-61: email simulado; não envia nada e não guarda endereços (RNF-11)."""

    nome = "email"
    estado = "simulado"

    def enviar(self, passageiro_id: str, texto: str) -> None:
        """Simulado: não envia nada."""


CANAIS: dict[str, Canal] = {c.nome: c for c in (CanalApp(), CanalEmailSimulado())}
