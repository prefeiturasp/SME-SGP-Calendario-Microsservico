"""Coordena a publicação das mensagens persistidas na outbox."""

from functools import partial
from uuid import UUID

from django.conf import settings
from django.db import transaction

from apps.core.mensageria.contratos import (
    PublicadorMensagem,
    RepositorioPublicacaoOutbox,
)
from apps.core.mensageria.excecoes import MensageriaError
from apps.core.mensageria.publicador_rabbitmq import PublicadorRabbitMQ


def publicar_outbox(
    transaction_id: UUID,
    repositorio: RepositorioPublicacaoOutbox,
    publicador: PublicadorMensagem | None = None,
) -> None:
    """Publica uma mensagem persistida e atualiza sua situação.

    Args:
        transaction_id: Identificador da mensagem persistida.
        repositorio: Persistência da situação da mensagem.
        publicador: Cliente de mensageria substituível em testes.
    """
    try:
        cliente = publicador or PublicadorRabbitMQ()
        cliente.publicar_transaction_id(transaction_id)
    except MensageriaError as erro:
        repositorio.registrar_falha(transaction_id, str(erro), None)
    else:
        repositorio.marcar_publicada(transaction_id)


def publicar_outbox_apos_commit(
    transaction_id: UUID,
    repositorio: RepositorioPublicacaoOutbox,
) -> None:
    """Agenda a publicação para depois do commit mais externo.

    Args:
        transaction_id: Identificador da mensagem persistida.
        repositorio: Persistência da situação da mensagem.
    """
    if not settings.OUTBOX_PUBLICATION_ENABLED:
        return
    transaction.on_commit(
        partial(publicar_outbox, transaction_id, repositorio),
        robust=True,
    )
