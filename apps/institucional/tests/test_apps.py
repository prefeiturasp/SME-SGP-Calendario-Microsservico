"""Testes da configuração do app institucional."""

from django.apps import apps
from django.test import SimpleTestCase


class InstitucionalConfigTest(SimpleTestCase):
    """Valida o registro do app institucional."""

    def test_registra_o_app(self) -> None:
        """Disponibiliza a configuração institucional no Django."""
        config = apps.get_app_config("institucional")

        self.assertEqual(config.name, "apps.institucional")
        self.assertEqual(config.verbose_name, "Institucional")
