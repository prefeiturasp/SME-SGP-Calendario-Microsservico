"""Configuração do app abrangencia."""

from django.apps import AppConfig


class AbrangenciaConfig(AppConfig):
    """Registra o app abrangencia no Django."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.abrangencia"
    verbose_name = "Abrangência"
