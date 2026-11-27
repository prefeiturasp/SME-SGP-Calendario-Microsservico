"""Testes do comando que gera as visões de dias letivos."""

from datetime import date
from io import StringIO

from django.core.management import call_command
from django.core.management.base import CommandError

from apps.core.constants import EventoLetivo, LocalOcorrencia
from apps.motor_dias_letivos.models import VisaoCalendario
from apps.motor_dias_letivos.tests.base import BancoSimulado, VisaoTestCase

UE = "094765"


def executar(*argumentos: str) -> str:
    """Executa o comando e retorna o que ele escreveu."""
    saida = StringIO()
    call_command("gerar_visoes", *argumentos, stdout=saida)
    return saida.getvalue()


class GerarVisoesTest(VisaoTestCase):
    """Confere o comando gerar_visoes com o calendário 95."""

    def test_gera_e_grava(self) -> None:
        """Grava a visão da SME e mostra os totais."""
        saida = executar("--calendario", "95")
        self.assertIn(
            "Calendário 95, SME: 216 dias letivos (mínimo 200, faltam 0).",
            saida,
        )
        self.assertTrue(VisaoCalendario.objects.exists())

    def test_sem_gravar(self) -> None:
        """Mostra os totais por bimestre sem gravar."""
        saida = executar("--calendario", "95", "--sem-gravar")
        self.assertIn("SME: 216 dias letivos", saida)
        self.assertIn("Sem gravar.", saida)
        self.assertIn("Por bimestre: 1º 60, 2º 44, 3º 53, 4º 59.", saida)
        self.assertFalse(VisaoCalendario.objects.exists())

    def test_ue(self) -> None:
        """Gera a visão da UE informada."""
        self.banco = BancoSimulado(
            eventos=[
                (
                    10,
                    0,
                    EventoLetivo.OPCIONAL,
                    LocalOcorrencia.TODOS,
                    EventoLetivo.NAO,
                    date(2026, 3, 10),
                    None,
                    "108100",
                    UE,
                )
            ]
        )
        saida = executar("--calendario", "95", "--ue", UE)
        self.assertIn(f"Calendário 95, UE {UE}: 215 dias letivos", saida)
        self.assertTrue(VisaoCalendario.objects.filter(ue_codigo=UE).exists())

    def test_calendario_inexistente(self) -> None:
        """Encerra com a mensagem do erro."""
        self.banco = BancoSimulado(tipo=[])
        with self.assertRaisesMessage(
            CommandError,
            "CALENDARIO_NAO_ENCONTRADO: Tipo de calendário não encontrado.",
        ):
            executar("--calendario", "999")
