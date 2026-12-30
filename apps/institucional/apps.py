"""Configuração do app institucional."""

from django.apps import AppConfig


class InstitucionalConfig(AppConfig):
    """Registra o app institucional no Django."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.institucional"
    verbose_name = "Institucional"
