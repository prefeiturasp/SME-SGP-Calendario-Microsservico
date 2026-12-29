"""Solicita o reenvio de mensagens antigas da Outbox pelo Celery."""

from argparse import ArgumentParser
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from kombu.exceptions import OperationalError

from apps.core.services import validar_reenvio
from apps.core.tasks import reenviar_outbox


class Command(BaseCommand):
    """Enfileira um lote de mensagens pendentes para reenvio."""

    help = "Solicita ao Celery o reenvio de mensagens pendentes da Outbox."

    def add_arguments(self, parser: ArgumentParser) -> None:
        """Define o tempo mínimo de espera e o tamanho do lote."""
        parser.add_argument(
            "--pendentes-ha-minutos",
            type=int,
            default=30,
            help="Mensagens pendentes criadas há pelo menos N minutos.",
            metavar="N",
        )
        parser.add_argument(
            "--limite",
            type=int,
            default=100,
            help="Número máximo de mensagens (padrão 100).",
        )

    def handle(self, *_args: Any, **opcoes: Any) -> None:
        """Envia a tarefa e informa o identificador para acompanhamento."""
        pendentes_ha_minutos = opcoes["pendentes_ha_minutos"]
        limite = opcoes["limite"]
        try:
            validar_reenvio(pendentes_ha_minutos, limite)
        except ValueError as erro:
            raise CommandError(str(erro)) from erro
        if not settings.CELERY_BROKER_URL:
            raise CommandError("Configure CELERY_BROKER_URL para o reenvio.")
        try:
            tarefa = reenviar_outbox.delay(pendentes_ha_minutos, limite)
        except (OperationalError, OSError) as erro:
            raise CommandError(
                "Não foi possível enfileirar o reenvio da Outbox."
            ) from erro
        self.stdout.write(f"Reenvio enfileirado. Task ID: {tarefa.id}")
