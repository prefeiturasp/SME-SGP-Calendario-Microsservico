"""Testes dos pontos de contato do app eventos com outros apps."""

from datetime import UTC, date, datetime
from unittest.mock import patch

from django.test import TestCase, override_settings

from apps.calendario.models import PeriodoEscolar, TipoCalendario
from apps.eventos import integracoes

MOTOR = "apps.eventos.integracoes.montar_calendario_do_motor"


class MontarCalendarioTest(TestCase):
    """Confere a escolha entre o calendário do motor e o provisório."""

    @override_settings(EVENTOS_CALENDARIO_PROVISORIO=False)
    def test_desligado_repassa_ao_motor(self) -> None:
        """Sem a configuração, a chamada vai para o motor."""
        with patch(MOTOR) as motor:
            resultado = integracoes.montar_calendario(1, "000001")

        motor.assert_called_once_with(1, "000001")
        self.assertIs(resultado, motor.return_value)

    @override_settings(EVENTOS_CALENDARIO_PROVISORIO=True)
    def test_ligado_monta_com_tipo_e_bimestres(self) -> None:
        """Com a configuração, traz o tipo e os bimestres em ordem."""
        tipo = TipoCalendario.objects.create(
            ano_letivo=2026, nome="Calendario de teste", periodo=1
        )
        for bimestre, mes in ((2, 5), (1, 2)):
            PeriodoEscolar.objects.create(
                tipo_calendario=tipo,
                bimestre=bimestre,
                periodo_inicio=datetime(2026, mes, 1, tzinfo=UTC),
                periodo_fim=datetime(2026, mes, 28, tzinfo=UTC),
            )

        with patch(MOTOR) as motor:
            calendario = integracoes.montar_calendario(tipo.id, None)

        motor.assert_not_called()
        self.assertEqual(calendario.tipo.ano_letivo, 2026)
        self.assertEqual(calendario.tipo.modalidade, 0)
        self.assertEqual([b.numero for b in calendario.bimestres], [1, 2])
        self.assertEqual(calendario.bimestres[0].inicio, date(2026, 2, 1))
        self.assertEqual(calendario.eventos, ())
        self.assertEqual(calendario.feriados_fixos, ())

    @override_settings(EVENTOS_CALENDARIO_PROVISORIO=True)
    def test_ligado_sem_tipo_cadastrado(self) -> None:
        """Sem o tipo no banco, o calendário vem sem bimestres."""
        calendario = integracoes.montar_calendario(999, "000001")

        self.assertEqual(calendario.tipo.id, 999)
        self.assertEqual(calendario.ue_codigo, "000001")
        self.assertEqual(calendario.bimestres, ())
