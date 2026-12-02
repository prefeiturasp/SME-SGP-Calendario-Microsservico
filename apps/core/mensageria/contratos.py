"""Contratos independentes do cliente de mensageria."""

from typing import Protocol
from uuid import UUID


class PublicadorMensagem(Protocol):
    """Define a publicação do identificador de uma mensagem da outbox."""

    def publicar_transaction_id(self, transaction_id: UUID) -> None:
        """Publica o identificador da transação.

        Args:
            transaction_id: Identificador imutável do registro da outbox.
        """
        ...
