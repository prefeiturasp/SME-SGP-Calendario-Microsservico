"""Reenvio das mensagens pendentes da Outbox."""

from datetime import timedelta
from uuid import UUID

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.core.mensageria.publicacao_outbox import publicar_outbox
from apps.core.repository import RepositorioOutbox


def reenviar_mensagem(
    repositorio: RepositorioOutbox,
    transaction_id: UUID,
    tentativas: int | None = None,
) -> bool | None:
    """Reenvia uma pendência sob trava até o registro do resultado.

    Args:
        repositorio: Persistência das mensagens da Outbox.
        transaction_id: Identificador original da mensagem.
        tentativas: Total de falhas esperado pelo reenvio automático.

    Returns:
        True para publicação confirmada, False para falha ou None se
        a mensagem deixou de ser elegível ou está em processamento.
    """
    if not settings.OUTBOX_PUBLICATION_ENABLED:
        return None
    with transaction.atomic():
        if not repositorio.travar_para_reenvio(transaction_id, tentativas):
            return None
        return publicar_outbox(transaction_id, repositorio)


def validar_reenvio(idade_minima_minutos: int, limite: int) -> None:
    """Valida os parâmetros e a habilitação da publicação.

    Args:
        idade_minima_minutos: Idade mínima da mensagem em minutos.
        limite: Quantidade máxima de mensagens por execução.

    Raises:
        ValueError: Se a publicação estiver desabilitada ou os parâmetros
            forem inválidos.
    """
    if not settings.OUTBOX_PUBLICATION_ENABLED:
        raise ValueError("A publicação da Outbox está desabilitada.")
    if idade_minima_minutos < 1 or limite < 1:
        raise ValueError("O tempo em minutos e o limite devem ser positivos.")


def reenviar_pendentes(
    idade_minima_minutos: int, limite: int
) -> dict[str, int]:
    """Reenvia um lote de pendências antigas ao RabbitMQ.

    Args:
        idade_minima_minutos: Idade mínima da mensagem em minutos.
        limite: Quantidade máxima de mensagens por execução.

    Returns:
        Quantidades de publicações, falhas e mensagens ignoradas.
    """
    validar_reenvio(idade_minima_minutos, limite)
    repositorio = RepositorioOutbox()
    corte = timezone.now() - timedelta(minutes=idade_minima_minutos)
    ids = repositorio.listar_ids_para_reenvio(corte, limite)
    resultado = {"publicadas": 0, "falhas": 0, "ignoradas": 0}
    for transaction_id in ids:
        publicada = reenviar_mensagem(repositorio, transaction_id)
        if publicada is None:
            resultado["ignoradas"] += 1
        elif publicada:
            resultado["publicadas"] += 1
        else:
            resultado["falhas"] += 1
    return resultado
