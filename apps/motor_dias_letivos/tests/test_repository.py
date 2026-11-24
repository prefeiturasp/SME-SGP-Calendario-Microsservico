"""Testes da montagem do calendário a partir das consultas."""

from collections.abc import Sequence
from datetime import date, datetime
from typing import Any
from unittest.mock import patch

from django.test import SimpleTestCase, TestCase

from apps.core.constants import (
    EventoLetivo,
    LocalOcorrencia,
    StatusEvento,
    TipoEvento,
    TipoFeriado,
)
from apps.core.excecoes import ErroDominio
from apps.motor_dias_letivos import queries
from apps.motor_dias_letivos.constants import CodigoErro
from apps.motor_dias_letivos.dominio.dados_calendario import (
    Bimestre,
    Evento,
    FeriadoFixo,
    TipoCalendario,
)
from apps.motor_dias_letivos.repository import _consultar, montar_calendario

_CONSULTAR = "apps.motor_dias_letivos.repository._consultar"
_TIPO = (95, 2026, 1, 5, None)
_REUNIAO = (
    10,
    TipoEvento.REUNIAO_PEDAGOGICA,
    EventoLetivo.NAO,
    LocalOcorrencia.SME,
    EventoLetivo.NAO,
    date(2026, 2, 2),
    date(2026, 2, 3),
    None,
    None,
)


class _BancoSimulado:
    """Responde cada consulta com as linhas informadas."""

    def __init__(
        self,
        tipo: list[tuple[Any, ...]] | None = None,
        bimestres: list[tuple[Any, ...]] | None = None,
        eventos: list[tuple[Any, ...]] | None = None,
        feriados: list[tuple[Any, ...]] | None = None,
    ) -> None:
        """Guarda as linhas devolvidas por consulta."""
        self.linhas = {
            queries.SQL_TIPO_CALENDARIO: [_TIPO] if tipo is None else tipo,
            queries.SQL_BIMESTRES: bimestres or [],
            queries.SQL_EVENTOS: eventos or [],
            queries.SQL_FERIADOS_FIXOS: feriados or [],
        }
        self.parametros: dict[str, Sequence[int | str | None]] = {}

    def __call__(
        self, sql: str, parametros: Sequence[int | str | None]
    ) -> list[tuple[Any, ...]]:
        """Devolve as linhas da consulta e guarda os parâmetros."""
        self.parametros[sql] = parametros
        return self.linhas[sql]


class ConsultarTest(TestCase):
    """Valida a execução do SQL parametrizado."""

    def test_devolve_as_linhas_com_os_parametros(self) -> None:
        """Executa a consulta com parâmetros e devolve as linhas."""
        self.assertEqual(
            _consultar("SELECT %s, %s", [95, "094765"]), [(95, "094765")]
        )


class MontarCalendarioTest(SimpleTestCase):
    """Valida as linhas lidas para o calendário do motor."""

    def _montar(
        self, banco: _BancoSimulado, ue_codigo: str | None = None
    ) -> Any:
        with patch(_CONSULTAR, side_effect=banco):
            return montar_calendario(95, ue_codigo)

    def test_tipo_de_calendario(self) -> None:
        """Converte a linha do tipo de calendário."""
        calendario = self._montar(_BancoSimulado())
        self.assertEqual(calendario.tipo, TipoCalendario(95, 2026, 1, 5, None))

    def test_tipo_inexistente(self) -> None:
        """Recusa tipo de calendário que a consulta não encontrou."""
        with self.assertRaises(ErroDominio) as erro:
            self._montar(_BancoSimulado(tipo=[]))
        self.assertEqual(
            erro.exception.codigo, CodigoErro.CALENDARIO_NAO_ENCONTRADO
        )

    def test_bimestres_sem_hora(self) -> None:
        """Converte datas com hora para data."""
        banco = _BancoSimulado(
            bimestres=[
                (1, datetime(2026, 2, 5, 0, 0), datetime(2026, 4, 30, 0, 0)),
                (2, date(2026, 5, 4), date(2026, 7, 10)),
            ]
        )
        self.assertEqual(
            self._montar(banco).bimestres,
            (
                Bimestre(1, date(2026, 2, 5), date(2026, 4, 30)),
                Bimestre(2, date(2026, 5, 4), date(2026, 7, 10)),
            ),
        )

    def test_evento_convertido(self) -> None:
        """Converte a linha do evento com tipo, letivo e escopo."""
        self.assertEqual(
            self._montar(_BancoSimulado(eventos=[_REUNIAO])).eventos,
            (
                Evento(
                    id=10,
                    tipo_codigo=TipoEvento.REUNIAO_PEDAGOGICA,
                    tipo_letivo=EventoLetivo.NAO,
                    tipo_local_ocorrencia=LocalOcorrencia.SME,
                    letivo=EventoLetivo.NAO,
                    inicio=date(2026, 2, 2),
                    fim=date(2026, 2, 3),
                    dre_codigo=None,
                    ue_codigo=None,
                ),
            ),
        )

    def test_evento_sem_fim_tem_um_dia(self) -> None:
        """Usa o início como fim quando o evento não tem data de fim."""
        linha = (*_REUNIAO[:5], datetime(2026, 3, 9, 8, 0), None, None, None)
        evento = self._montar(_BancoSimulado(eventos=[linha])).eventos[0]
        self.assertEqual((evento.inicio, evento.fim), (date(2026, 3, 9),) * 2)

    def test_evento_sem_letivo_e_informativo(self) -> None:
        """Trata evento sem letivo como informativo."""
        linha = (*_REUNIAO[:4], None, *_REUNIAO[5:])
        evento = self._montar(_BancoSimulado(eventos=[linha])).eventos[0]
        self.assertEqual(evento.letivo, 0)

    def test_feriados_fixos(self) -> None:
        """Guarda dia, mês e nome; feriado sem nome fica com texto vazio."""
        banco = _BancoSimulado(
            feriados=[
                (date(1900, 4, 21), "Tiradentes"),
                (datetime(1900, 11, 20, 0, 0), None),
            ]
        )
        self.assertEqual(
            self._montar(banco).feriados_fixos,
            (FeriadoFixo(21, 4, "Tiradentes"), FeriadoFixo(20, 11, "")),
        )

    def test_parametros_do_calendario_da_sme(self) -> None:
        """Consulta só eventos aprovados, sem UE, e feriados fixos."""
        banco = _BancoSimulado()
        calendario = self._montar(banco)
        self.assertIsNone(calendario.ue_codigo)
        self.assertEqual(banco.parametros[queries.SQL_TIPO_CALENDARIO], [95])
        self.assertEqual(banco.parametros[queries.SQL_BIMESTRES], [95])
        self.assertEqual(
            banco.parametros[queries.SQL_EVENTOS],
            [95, StatusEvento.APROVADO, None],
        )
        self.assertEqual(
            banco.parametros[queries.SQL_FERIADOS_FIXOS],
            [str(TipoFeriado.FIXO.value)],
        )

    def test_parametros_do_calendario_da_ue(self) -> None:
        """Passa o código da UE para trazer também os eventos dela."""
        banco = _BancoSimulado()
        calendario = self._montar(banco, "094765")
        self.assertEqual(calendario.ue_codigo, "094765")
        self.assertEqual(
            banco.parametros[queries.SQL_EVENTOS],
            [95, StatusEvento.APROVADO, "094765"],
        )
