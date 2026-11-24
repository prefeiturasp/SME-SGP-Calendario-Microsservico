"""Testes do serviço da visão do calendário."""

from django.test import SimpleTestCase

from apps.motor_dias_letivos.services import registrar_mudanca_no_calendario


class RegistrarMudancaNoCalendarioTest(SimpleTestCase):
    """Confere a recusa de chamada sem escopo."""

    def test_recusa_os_dois_nulos(self) -> None:
        """Recusa a chamada sem nenhum escopo."""
        with self.assertRaises(ValueError):
            registrar_mudanca_no_calendario(None, None)
