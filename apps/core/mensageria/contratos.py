"""Contratos independentes do cliente de mensageria."""

from datetime import datetime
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


class RepositorioPublicacaoOutbox(Protocol):
    """Define as transições da outbox usadas pela publicação."""

    def marcar_publicada(
        self,
        transaction_id: UUID,
        publicado_em: datetime | None = None,
    ) -> dict[str, object]:
        """Marca uma mensagem como publicada."""
        ...

    def registrar_falha(
        self,
        transaction_id: UUID,
        ultimo_erro: str,
        proxima_tentativa_em: datetime | None,
    ) -> dict[str, object]:
        """Registra uma tentativa de publicação sem sucesso."""
        ...
