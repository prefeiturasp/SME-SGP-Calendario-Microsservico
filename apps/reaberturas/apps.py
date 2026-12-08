"""Configuração do app reaberturas."""

from django.apps import AppConfig


class ReaberturasConfig(AppConfig):
    """Registra o app reaberturas no Django."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.reaberturas"
    verbose_name = "Reaberturas de fechamento"
