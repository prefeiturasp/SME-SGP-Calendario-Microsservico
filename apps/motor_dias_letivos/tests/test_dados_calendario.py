"""Testes dos dados de entrada do motor de dias letivos."""

from dataclasses import replace
from datetime import date

from django.test import SimpleTestCase

from apps.core.constants import (
    CodigoTipoEvento,
    EventoLetivo,
    LocalOcorrencia,
    Periodo,
)
from apps.motor_dias_letivos.dominio.dados_calendario import (
    Bimestre,
    Calendario,
    Evento,
    TipoCalendario,
)


def criar_tipo() -> TipoCalendario:
    """Cria um tipo de calendário anual de 2026."""
    return TipoCalendario(
        id=95,
        ano_letivo=2026,
        periodo=Periodo.ANUAL,
        modalidade=1,
        semestre=None,
    )


def criar_evento() -> Evento:
    """Cria um evento letivo de uma UE."""
    return Evento(
        id=None,
        tipo_codigo=CodigoTipoEvento.REPOSICAO_DE_AULA,
        tipo_letivo=EventoLetivo.NAO,
        tipo_local_ocorrencia=LocalOcorrencia.UE,
        letivo=EventoLetivo.SIM,
        inicio=date(2026, 3, 7),
        fim=date(2026, 3, 7),
        dre_codigo="108100",
        ue_codigo="094765",
    )


class EventoTest(SimpleTestCase):
    """Confere o escopo e os dias do evento."""

    def test_escopo_da_ue(self) -> None:
        """Identifica evento da UE."""
        evento = criar_evento()
        self.assertTrue(evento.eh_da_ue)
        self.assertFalse(evento.eh_da_sme)

    def test_escopo_da_sme(self) -> None:
        """Identifica evento sem DRE e sem UE como da SME."""
        evento = replace(criar_evento(), dre_codigo=None, ue_codigo=None)
        self.assertTrue(evento.eh_da_sme)
        self.assertFalse(evento.eh_da_ue)

    def test_escopo_da_dre(self) -> None:
        """Não trata evento só com DRE como da SME nem da UE."""
        evento = replace(criar_evento(), ue_codigo=None)
        self.assertFalse(evento.eh_da_sme)
        self.assertFalse(evento.eh_da_ue)

    def test_dias_do_evento(self) -> None:
        """Lista todos os dias, com início e fim."""
        evento = replace(
            criar_evento(), inicio=date(2026, 3, 30), fim=date(2026, 4, 1)
        )
        self.assertEqual(
            evento.dias(),
            [date(2026, 3, 30), date(2026, 3, 31), date(2026, 4, 1)],
        )

    def test_evento_invertido_sem_dias(self) -> None:
        """Não tem dias quando o início é depois do fim."""
        evento = replace(
            criar_evento(), inicio=date(2026, 4, 1), fim=date(2026, 3, 30)
        )
        self.assertEqual(evento.dias(), [])

    def test_cobre_o_dia(self) -> None:
        """Cobre os dias entre o início e o fim, inclusive."""
        evento = criar_evento()
        self.assertTrue(evento.cobre(date(2026, 3, 7)))
        self.assertFalse(evento.cobre(date(2026, 3, 8)))


class CalendarioTest(SimpleTestCase):
    """Confere as Liberações Excepcionais do calendário."""

    def setUp(self) -> None:
        """Monta um calendário com Liberações de duas UEs."""
        self.liberacao = replace(
            criar_evento(),
            id=7,
            tipo_codigo=CodigoTipoEvento.LIBERACAO_EXCEPCIONAL,
        )
        self.da_outra_ue = replace(self.liberacao, id=8, ue_codigo="019262")
        self.calendario = Calendario(
            tipo=criar_tipo(),
            ue_codigo="094765",
            bimestres=(),
            eventos=(criar_evento(), self.liberacao, self.da_outra_ue),
            feriados_fixos=(),
        )

    def test_liberacoes_da_ue_na_data(self) -> None:
        """Traz só as Liberações da UE que cobrem a data."""
        self.assertEqual(
            self.calendario.liberacoes("094765", date(2026, 3, 7)),
            [self.liberacao],
        )

    def test_sem_liberacao_em_outra_data(self) -> None:
        """Não traz Liberação que não cobre a data."""
        self.assertEqual(
            self.calendario.liberacoes("094765", date(2026, 3, 8)), []
        )

    def test_sem_liberacao_para_a_sme(self) -> None:
        """Não traz Liberação quando não há UE."""
        self.assertEqual(
            self.calendario.liberacoes(None, date(2026, 3, 7)), []
        )


class BimestreTest(SimpleTestCase):
    """Confere os dias cobertos pelo bimestre."""

    def test_cobre_inicio_e_fim(self) -> None:
        """Cobre o primeiro e o último dia."""
        bimestre = Bimestre(
            numero=1, inicio=date(2026, 2, 4), fim=date(2026, 4, 30)
        )
        self.assertTrue(bimestre.cobre(date(2026, 2, 4)))
        self.assertTrue(bimestre.cobre(date(2026, 4, 30)))
        self.assertFalse(bimestre.cobre(date(2026, 5, 1)))
