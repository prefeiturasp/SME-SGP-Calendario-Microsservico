"""Testes dos campos de model compartilhados."""

from datetime import date, datetime

from django.test import SimpleTestCase

from apps.core.campos import DataSemHora, InteiroEmTexto


class DataSemHoraTest(SimpleTestCase):
    """Confere a leitura de datas gravadas em colunas ``timestamp``."""

    def setUp(self) -> None:
        """Cria o campo usado nos testes."""
        self.campo = DataSemHora()

    def test_converte_datetime_do_banco_em_data(self) -> None:
        """Descarta a hora que o PostgreSQL devolve na coluna timestamp."""
        valor = self.campo.from_db_value(
            datetime(1900, 12, 25, 12, 39, 9), None, None
        )

        self.assertEqual(valor, date(1900, 12, 25))
        self.assertNotIsInstance(valor, datetime)

    def test_mantem_data_e_nulo(self) -> None:
        """Mantém valores que já são data ou nulos."""
        self.assertEqual(
            self.campo.from_db_value(date(2026, 4, 3), None, None),
            date(2026, 4, 3),
        )
        self.assertIsNone(self.campo.from_db_value(None, None, None))


class InteiroEmTextoTest(SimpleTestCase):
    """Confere o código inteiro gravado em enum de texto do PostgreSQL."""

    def setUp(self) -> None:
        """Cria o campo usado nos testes."""
        self.campo = InteiroEmTexto(max_length=1)

    def test_grava_o_inteiro_como_texto(self) -> None:
        """O enum do banco só aceita o texto, como ``'1'``."""
        self.assertEqual(self.campo.get_prep_value(1), "1")
        self.assertIsNone(self.campo.get_prep_value(None))

    def test_le_o_texto_como_inteiro(self) -> None:
        """Devolve o código como inteiro para as demais camadas."""
        self.assertEqual(self.campo.from_db_value("2", None, None), 2)
        self.assertIsNone(self.campo.from_db_value(None, None, None))

    def test_to_python_converte_texto_e_mantem_inteiro(self) -> None:
        """Normaliza valores vindos de formulário ou fixture."""
        self.assertEqual(self.campo.to_python("1"), 1)
        self.assertEqual(self.campo.to_python(2), 2)
        self.assertIsNone(self.campo.to_python(None))
