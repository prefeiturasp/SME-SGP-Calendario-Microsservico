"""Apoio dos testes que leem o calendário e gravam a visão."""

from collections.abc import Sequence
from datetime import date, datetime
from typing import Any
from unittest.mock import patch

from django.test import TestCase

from apps.core.constants import Periodo
from apps.motor_dias_letivos import queries

CONSULTAR = "apps.motor_dias_letivos.repository._consultar"
CRIADO_EM = datetime(2026, 1, 2, 10, 0)

TIPO_CALENDARIO = (95, 2026, Periodo.ANUAL, 1, None)
BIMESTRES_95 = [
    (1, date(2026, 2, 4), date(2026, 4, 30)),
    (2, date(2026, 5, 4), date(2026, 7, 4)),
    (3, date(2026, 7, 18), date(2026, 9, 30)),
    (4, date(2026, 10, 1), date(2026, 12, 22)),
]
FERIADOS_FIXOS = [
    (date(1900, 4, 21), "Tiradentes"),
    (date(1900, 12, 25), "Natal"),
]


class BancoSimulado:
    """Responde as consultas das tabelas dos CRUDs."""

    def __init__(
        self,
        tipo: list[tuple[Any, ...]] | None = None,
        bimestres: list[tuple[Any, ...]] | None = None,
        eventos: list[tuple[Any, ...]] | None = None,
        feriados: list[tuple[Any, ...]] | None = None,
        alteracoes: list[tuple[Any, ...]] | None = None,
        dre_da_ue: list[tuple[Any, ...]] | None = None,
    ) -> None:
        """Guarda as linhas devolvidas por consulta.

        Args:
            tipo: Linhas do tipo de calendário; vazia simula tipo
                inexistente.
            bimestres: Linhas dos bimestres.
            eventos: Linhas dos eventos, da SME e das UEs.
            feriados: Linhas dos feriados fixos.
            alteracoes: Criação e alteração dos dados lidos pela visão.
            dre_da_ue: Linha com a DRE da UE.
        """
        self.linhas = {
            queries.SQL_TIPO_CALENDARIO: (
                [TIPO_CALENDARIO] if tipo is None else tipo
            ),
            queries.SQL_BIMESTRES: (
                BIMESTRES_95 if bimestres is None else bimestres
            ),
            queries.SQL_EVENTOS: eventos or [],
            queries.SQL_FERIADOS_FIXOS: (
                FERIADOS_FIXOS if feriados is None else feriados
            ),
            queries.SQL_ALTERACOES: alteracoes or [(CRIADO_EM, None)],
            queries.SQL_DRE_DA_UE: dre_da_ue or [],
        }
        self.parametros: dict[str, Sequence[int | str | None]] = {}

    def __call__(
        self, sql: str, parametros: Sequence[int | str | None]
    ) -> list[tuple[Any, ...]]:
        """Devolve as linhas da consulta e guarda os parâmetros.

        Args:
            sql: Consulta de ``queries.py``.
            parametros: Parâmetros enviados à consulta.

        Returns:
            Linhas configuradas para a consulta. Nos eventos, só os da SME
            e os da UE pedida, como no filtro do SQL.
        """
        self.parametros[sql] = parametros
        linhas = self.linhas[sql]
        if sql == queries.SQL_EVENTOS:
            ue = parametros[2]
            return [
                linha
                for linha in linhas
                if (linha[7] is None and linha[8] is None) or linha[8] == ue
            ]
        return linhas


class VisaoTestCase(TestCase):
    """Grava a visão no banco dos testes e simula as tabelas dos CRUDs.

    Cada teste começa com o calendário 95 em ``self.banco``, que pode ser
    trocado ou alterado.
    """

    def setUp(self) -> None:
        """Simula o calendário 95 em todas as consultas do teste."""
        self.banco = BancoSimulado()
        consultar = patch(CONSULTAR, side_effect=self._consultar)
        consultar.start()
        self.addCleanup(consultar.stop)

    def _consultar(
        self, sql: str, parametros: Sequence[int | str | None]
    ) -> list[tuple[Any, ...]]:
        """Repassa a consulta ao banco simulado atual do teste."""
        return self.banco(sql, parametros)
