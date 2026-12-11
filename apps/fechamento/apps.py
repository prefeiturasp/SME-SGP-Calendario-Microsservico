"""Configuração do app fechamento."""

from django.apps import AppConfig


class FechamentoConfig(AppConfig):
    """Registra o app fechamento no Django."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.fechamento"
    verbose_name = "Fechamento"
