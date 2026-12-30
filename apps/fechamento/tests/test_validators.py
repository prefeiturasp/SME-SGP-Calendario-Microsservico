"""Testes das regras puras da reabertura."""

from django.test import SimpleTestCase

from apps.fechamento.constants import Abrangencia
from apps.fechamento.validators import abrangencia


class AbrangenciaTest(SimpleTestCase):
    """Confere a abrangência derivada da DRE e da UE."""

    def test_sem_dre_e_rede(self) -> None:
        """Sem DRE, vale para toda a rede."""
        self.assertEqual(abrangencia(None, None), Abrangencia.REDE)
        self.assertEqual(abrangencia("", ""), Abrangencia.REDE)

    def test_dre_sem_ue_e_dre(self) -> None:
        """Com DRE e sem UE, vale para as escolas da DRE."""
        self.assertEqual(abrangencia("100000", None), Abrangencia.DRE)

    def test_dre_e_ue_e_ue(self) -> None:
        """Com DRE e UE, vale para a UE."""
        self.assertEqual(abrangencia("100000", "900001"), Abrangencia.UE)
