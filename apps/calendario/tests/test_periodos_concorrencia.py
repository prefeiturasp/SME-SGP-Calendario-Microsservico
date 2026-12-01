"""Testes de cadastro simultâneo de bimestres no PostgreSQL."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest import skipUnless
from unittest.mock import patch

from django.db import close_old_connections, connection
from django.test import TransactionTestCase

from apps.calendario.exceptions import PeriodoEscolarError
from apps.calendario.models import PeriodoEscolar, TipoCalendario
from apps.calendario.services import ServicoPeriodoEscolar
from apps.calendario.tests.test_periodos_escolares import USUARIO, bimestres


@skipUnless(connection.vendor == "postgresql", "Exige SELECT FOR UPDATE real")
class ConcorrenciaPeriodosTest(TransactionTestCase):
    """Testes de concorrência no cadastro de bimestres."""

    def test_apenas_um_cadastro_simultaneo_e_confirmado(self) -> None:
        """Confirma um cadastro e rejeita a segunda tentativa."""
        calendario = TipoCalendario.objects.create(
            ano_letivo=2026,
            nome="Concorrência 2026",
            periodo=1,
        )
        barreira = Barrier(2)

        def cadastrar() -> str:
            close_old_connections()
            try:
                barreira.wait(timeout=10)
                ServicoPeriodoEscolar().cadastrar(
                    calendario.codigo_uuid, bimestres(), USUARIO
                )
                return "CADASTRADO"
            except PeriodoEscolarError as erro:
                return erro.codigo
            finally:
                connection.close()

        with (
            patch("apps.calendario.services.registrar_mudanca_no_calendario"),
            ThreadPoolExecutor(max_workers=2) as executor,
        ):
            tentativas = [executor.submit(cadastrar) for _ in range(2)]
            resultados = [
                tentativa.result(timeout=15) for tentativa in tentativas
            ]
        self.assertCountEqual(
            resultados, ["CADASTRADO", "PERIODOS_ESCOLARES_JA_CADASTRADOS"]
        )
        self.assertEqual(PeriodoEscolar.objects.count(), 4)
        self.assertEqual(
            list(
                PeriodoEscolar.objects.order_by("bimestre").values_list(
                    "bimestre", flat=True
                )
            ),
            [1, 2, 3, 4],
        )
