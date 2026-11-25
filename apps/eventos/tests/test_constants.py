"""Testes das constantes dos eventos."""

from django.test import SimpleTestCase

from apps.eventos.constants import (
    TAMANHO_PAGINA_MAXIMO,
    TAMANHO_PAGINA_PADRAO,
)


class PaginacaoTest(SimpleTestCase):
    """Confere os limites de paginação."""

    def test_padrao_nao_excede_o_maximo(self) -> None:
        """O tamanho padrão cabe no máximo."""
        self.assertLessEqual(TAMANHO_PAGINA_PADRAO, TAMANHO_PAGINA_MAXIMO)
