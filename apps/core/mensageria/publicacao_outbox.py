"""Coordena a publicação das mensagens persistidas na outbox."""

import logging
from functools import partial
from typing import cast
from uuid import UUID

from celery import current_app
from django.conf import settings
from django.db import transaction
from kombu.exceptions import OperationalError

from apps.core.mensageria.contratos import (
    PublicadorMensagem,
    RepositorioPublicacaoOutbox,
)
from apps.core.mensageria.excecoes import MensageriaError
from apps.core.mensageria.publicador_rabbitmq import PublicadorRabbitMQ

logger = logging.getLogger(__name__)
TAREFA_REENVIO = "apps.core.tasks.reenviar_mensagem_outbox"
ATRASOS_REENVIO = (60, 120, 240)


def _agendar_reenvio(transaction_id: UUID, tentativas: int) -> None:
    """Agenda o reenvio após a confirmação do registro da falha.

    Args:
        transaction_id: Identificador original da mensagem.
        tentativas: Total de falhas registradas para a mensagem.
    """
    if not settings.CELERY_BROKER_URL:
        logger.warning(
            "Outbox %s pendente. Broker do Celery não configurado.",
            transaction_id,
        )
        return
    try:
        current_app.send_task(
            TAREFA_REENVIO,
            args=[str(transaction_id), tentativas],
            countdown=ATRASOS_REENVIO[tentativas - 1],
            retry=False,
        )
    except (OperationalError, OSError):
        logger.warning(
            "Outbox %s pendente. Falha ao agendar reenvio no Celery.",
            transaction_id,
        )


def publicar_outbox(
    transaction_id: UUID,
    repositorio: RepositorioPublicacaoOutbox,
    publicador: PublicadorMensagem | None = None,
) -> bool:
    """Publica uma mensagem persistida e atualiza sua situação.

    Args:
        transaction_id: Identificador da mensagem persistida.
        repositorio: Persistência da situação da mensagem.
        publicador: Cliente de mensageria substituível em testes.

    Returns:
        True se o broker confirmou a publicação.
    """
    try:
        cliente = publicador or PublicadorRabbitMQ()
        cliente.publicar_transaction_id(transaction_id)
    except MensageriaError as erro:
        mensagem = repositorio.registrar_falha(transaction_id, str(erro), None)
        tentativas = cast(int, mensagem["tentativas"])
        if settings.OUTBOX_PUBLICATION_ENABLED and 1 <= tentativas <= len(
            ATRASOS_REENVIO
        ):
            transaction.on_commit(
                partial(_agendar_reenvio, transaction_id, tentativas),
                robust=True,
            )
        return False
    repositorio.marcar_publicada(transaction_id)
    return True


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
