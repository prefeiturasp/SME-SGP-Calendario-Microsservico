"""Conversões de datas e horários compartilhadas pelos aplicativos."""

from datetime import UTC, datetime

from django.utils import timezone


def datetime_em_utc(valor: datetime) -> datetime:
    """Converte para UTC."""
    if timezone.is_naive(valor):
        valor = timezone.make_aware(valor, timezone.get_default_timezone())
    return valor.astimezone(UTC)
