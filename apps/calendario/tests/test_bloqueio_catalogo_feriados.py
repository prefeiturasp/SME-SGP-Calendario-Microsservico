"""Contrato do bloqueio transacional de geração de feriados móveis."""

from unittest.mock import call, patch

from django.test import SimpleTestCase

from apps.calendario.repository import RepositorioFeriadoCalendario


class BloqueioCatalogoFeriadosTest(SimpleTestCase):
    """Confere a chamada do bloqueio transacional por ano."""

    def test_bloqueio_postgres_e_transacional_e_separado_por_ano(self) -> None:
        """Cada ano usa sua própria chave no bloqueio transacional."""
        with patch("apps.calendario.repository.connection") as banco:
            repositorio = RepositorioFeriadoCalendario()
            repositorio.bloquear_geracao_moveis(2027)
            repositorio.bloquear_geracao_moveis(2028)
        cursor = banco.cursor.return_value.__enter__.return_value
        self.assertEqual(
            cursor.execute.call_args_list,
            [
                call("SELECT pg_advisory_xact_lock(%s, %s)", [161326, 2027]),
                call("SELECT pg_advisory_xact_lock(%s, %s)", [161326, 2028]),
            ],
        )
