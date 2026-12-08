"""Testes das regras puras da reabertura."""

from django.test import SimpleTestCase

from apps.core.constants import ModalidadeTipoCalendario
from apps.reaberturas.constants import Abrangencia
from apps.reaberturas.validators import abrangencia, quantidade_bimestres


class QuantidadeBimestresTest(SimpleTestCase):
    """Confere a quantidade de bimestres por modalidade e ano."""

    def test_eja_e_celp_a_partir_de_2022_tem_dois(self) -> None:
        """EJA e CELP passaram a ter dois bimestres em 2022."""
        for modalidade in (
            ModalidadeTipoCalendario.EJA,
            ModalidadeTipoCalendario.CELP,
        ):
            with self.subTest(modalidade=modalidade):
                self.assertEqual(quantidade_bimestres(modalidade, 2022), 2)
                self.assertEqual(quantidade_bimestres(modalidade, 2026), 2)

    def test_eja_e_celp_ate_2021_tem_quatro(self) -> None:
        """Até 2021, EJA e CELP ainda tinham quatro bimestres."""
        for modalidade in (
            ModalidadeTipoCalendario.EJA,
            ModalidadeTipoCalendario.CELP,
        ):
            with self.subTest(modalidade=modalidade):
                self.assertEqual(quantidade_bimestres(modalidade, 2021), 4)

    def test_demais_modalidades_tem_quatro(self) -> None:
        """Fundamental/Médio, Infantil e sem modalidade têm quatro."""
        for modalidade in (
            ModalidadeTipoCalendario.FUNDAMENTAL_MEDIO,
            ModalidadeTipoCalendario.INFANTIL,
            None,
        ):
            with self.subTest(modalidade=modalidade):
                self.assertEqual(quantidade_bimestres(modalidade, 2026), 4)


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
