"""Testes com a estrutura existente da tabela de períodos escolares."""

from datetime import UTC, datetime
from typing import cast
from unittest import skipUnless
from unittest.mock import patch
from uuid import uuid4

from django.db import connection
from django.test import TransactionTestCase
from django.utils import timezone
from psycopg2 import sql

from apps.calendario.models import PeriodoEscolar, TipoCalendario
from apps.calendario.serializers import PeriodosEscolaresSaidaSerializer
from apps.calendario.services import ServicoPeriodoEscolar
from apps.calendario.tests.test_periodos_escolares import USUARIO, bimestres


@skipUnless(
    connection.vendor == "postgresql", "Exige o schema legado PostgreSQL"
)
class CompatibilidadePeriodosTest(TransactionTestCase):
    """Testes de compatibilidade com os dados e as colunas existentes."""

    def test_consulta_dados_legados_e_preserva_auditoria_na_alteracao(
        self,
    ) -> None:
        """Preserva os dados de criação ao alterar bimestres existentes."""
        calendario = TipoCalendario.objects.create(
            ano_letivo=2026,
            nome="Compatibilidade 2026",
            periodo=1,
        )
        esquema = "teste_periodos_" + uuid4().hex
        identificador = sql.Identifier(esquema)
        with connection.cursor() as cursor:
            cursor.execute("SHOW search_path")
            anterior = cursor.fetchone()[0]
            cursor.execute(sql.SQL("CREATE SCHEMA {}").format(identificador))
            cursor.execute(
                "SELECT set_config('search_path', "
                "quote_ident(%s) || ',' || %s, false)",
                [esquema, anterior],
            )
        try:
            self._criar_tabela_legada()
            for bimestre in bimestres():
                with connection.cursor() as cursor:
                    cursor.execute(
                        "INSERT INTO periodo_escolar "
                        "(tipo_calendario_id,bimestre,periodo_inicio,periodo_fim,"
                        "criado_em,criado_por,criado_rf) "
                        "VALUES (%s,%s,%s,%s,"
                        "'2026-01-19 18:55:00','Original','123')",
                        [
                            calendario.id,
                            bimestre.numero,
                            bimestre.inicio,
                            bimestre.fim,
                        ],
                    )
            antes = self._linhas()
            consulta = ServicoPeriodoEscolar().consultar(
                calendario.codigo_uuid
            )
            self.assertTrue(consulta["cadastrado"])
            self.assertEqual(
                PeriodosEscolaresSaidaSerializer(consulta).data["criado_em"],
                "2026-01-19T18:55:00-03:00",
            )
            self.assertEqual(self._linhas(), antes)
            with connection.cursor() as cursor:
                restricoes = connection.introspection.get_constraints(
                    cursor, "periodo_escolar"
                )
            self.assertNotIn("uq_periodo_escolar_tipo_bimestre", restricoes)
            self.assertNotIn("chk_periodo_escolar_bimestre", restricoes)
            with patch(
                "apps.calendario.services.registrar_mudanca_no_calendario"
            ):
                ServicoPeriodoEscolar().alterar(
                    calendario.codigo_uuid, bimestres(), USUARIO
                )
            self.assertEqual(self._linhas(), antes)
            registros = list(PeriodoEscolar.objects.order_by("bimestre"))
            self.assertEqual(registros[0].periodo_inicio.hour, 0)
            self.assertEqual(registros[0].criado_em.hour, 18)
            self.assertEqual(registros[0].criado_por, "Original")
            self.assertEqual(self._linhas(), antes)
        finally:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT set_config('search_path', %s, false)", [anterior]
                )
                cursor.execute(
                    sql.SQL("DROP SCHEMA {} CASCADE").format(identificador)
                )

    def test_repository_grava_datas_e_auditoria_no_horario_local(self) -> None:
        """Grava datas e auditoria no horário local nas colunas sem fuso."""
        calendario = TipoCalendario.objects.create(
            ano_letivo=2026, nome="Gravação local 2026", periodo=1
        )
        with connection.cursor() as cursor:
            cursor.execute("SHOW TIMEZONE")
            fuso_conexao = cursor.fetchone()[0]
        servico = ServicoPeriodoEscolar()
        with (
            patch("apps.calendario.services.registrar_mudanca_no_calendario"),
            patch(
                "django.utils.timezone.now",
                return_value=datetime(2026, 12, 1, 1, 45, tzinfo=UTC),
            ),
        ):
            criado = servico.cadastrar(
                calendario.codigo_uuid, bimestres(), USUARIO
            )
        self.assertEqual(
            cast(datetime, criado["criado_em"]).isoformat(),
            "2026-11-30T22:45:00-03:00",
        )
        antes = self._linhas()
        self.assertEqual(antes[0][2], datetime(2026, 2, 4))
        self.assertEqual(antes[0][4], datetime(2026, 11, 30, 22, 45))
        with (
            patch("apps.calendario.services.registrar_mudanca_no_calendario"),
            patch(
                "django.utils.timezone.now",
                return_value=datetime(2026, 12, 1, 2, 15, tzinfo=UTC),
            ),
        ):
            alterado = servico.alterar(
                calendario.codigo_uuid, bimestres(), USUARIO
            )
        self.assertEqual(self._linhas(), antes)
        self.assertEqual(
            cast(datetime, alterado["alterado_em"]).isoformat(),
            "2026-11-30T23:15:00-03:00",
        )
        with connection.cursor() as cursor:
            cursor.execute("SELECT alterado_em FROM periodo_escolar")
            self.assertEqual(
                [linha[0] for linha in cursor.fetchall()],
                [datetime(2026, 11, 30, 23, 15)] * 4,
            )
            cursor.execute("SHOW TIMEZONE")
            self.assertEqual(cursor.fetchone()[0], fuso_conexao)
        calendario.refresh_from_db()
        self.assertTrue(timezone.is_aware(calendario.criado_em))

    @staticmethod
    def _linhas() -> list:
        """Lê os valores armazenados, sem conversão do ORM."""
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT id,codigo_uuid,periodo_inicio,periodo_fim,"
                "criado_em,criado_por,criado_rf "
                "FROM periodo_escolar ORDER BY id"
            )
            return list(cursor.fetchall())

    @staticmethod
    def _criar_tabela_legada() -> None:
        """Cria a tabela de teste com a estrutura do banco existente."""
        with connection.cursor() as cursor:
            cursor.execute(
                """CREATE TABLE periodo_escolar (
                id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                tipo_calendario_id bigint NOT NULL
                    REFERENCES tipo_calendario(id),
                bimestre integer NOT NULL,
                periodo_inicio timestamp NOT NULL,
                periodo_fim timestamp NOT NULL,
                criado_em timestamp NOT NULL, criado_por varchar(200) NOT NULL,
                criado_rf varchar(200) NOT NULL, alterado_em timestamp,
                alterado_por varchar(200), alterado_rf varchar(200),
                migrado boolean NOT NULL DEFAULT false,
                codigo_uuid uuid NOT NULL DEFAULT gen_random_uuid() UNIQUE,
                CONSTRAINT chk_semestre_periodo
                    CHECK (periodo_inicio <= periodo_fim)
            )"""
            )
