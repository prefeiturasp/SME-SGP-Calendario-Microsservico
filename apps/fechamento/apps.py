"""Configuração do app fechamento."""

from django.apps import AppConfig


class FechamentoConfig(AppConfig):
    """Registra o app fechamento no Django.

    O label continua ``reaberturas`` para manter o histórico das
    migrations já aplicadas.
    """

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.fechamento"
    label = "reaberturas"
    verbose_name = "Reaberturas de fechamento"
