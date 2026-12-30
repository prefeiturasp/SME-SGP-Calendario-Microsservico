"""Tarefas assíncronas da Outbox."""

from uuid import UUID

from celery import shared_task
from celery.utils.log import get_task_logger

from apps.core.mensageria.excecoes import MensageriaError
from apps.core.mensageria.publicacao_outbox import TAREFA_REENVIO
from apps.core.repository import RepositorioOutbox
from apps.core.services import reenviar_mensagem, reenviar_pendentes

logger = get_task_logger(__name__)


@shared_task(name=TAREFA_REENVIO)
def reenviar_mensagem_outbox(transaction_id: str, tentativas: int) -> None:
    """Reenvia a mensagem se a falha que motivou a tarefa ainda for atual.

    Args:
        transaction_id: UUID da mensagem em texto.
        tentativas: Total de falhas no momento do agendamento.

    Raises:
        MensageriaError: Se a publicação falhar após as tentativas do broker.
    """
    publicada = reenviar_mensagem(
        RepositorioOutbox(), UUID(transaction_id), tentativas
    )
    if publicada is False:
        raise MensageriaError(f"Outbox {transaction_id} permanece pendente.")


@shared_task(name="apps.core.tasks.reenviar_outbox")
def reenviar_outbox(idade_minima_minutos: int, limite: int) -> None:
    """Processa o lote solicitado pelo comando de reenvio.

    Args:
        idade_minima_minutos: Idade mínima da mensagem em minutos.
        limite: Quantidade máxima de mensagens por execução.
    """
    resultado = reenviar_pendentes(idade_minima_minutos, limite)
    logger.info(
        "Reenvio da Outbox concluído. Publicadas=%d, falhas=%d, ignoradas=%d.",
        resultado["publicadas"],
        resultado["falhas"],
        resultado["ignoradas"],
    )
