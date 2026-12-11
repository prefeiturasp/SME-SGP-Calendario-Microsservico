"""Prepara a tabela de períodos escolares no banco de testes."""

from collections.abc import Mapping
from typing import Any, cast
from unittest.mock import patch

from django.db import connection, models
from django.test.runner import DiscoverRunner
from psycopg2 import sql

from apps.calendario.models import PeriodoEscolar
from apps.core.repository import RepositorioOutbox

_inserir_outbox = RepositorioOutbox.inserir


def _inserir_outbox_com_sequencia(
    repositorio: RepositorioOutbox,
    dados: Mapping[str, object],
) -> dict[str, object]:
    """Simula no SQLite a sequência gerada pela trigger PostgreSQL.

    Args:
        repositorio: Persistência da outbox usada pela operação.
        dados: Campos da mensagem que será inserida.

    Returns:
        Mensagem persistida com uma sequência válida.
    """
    preparados = dict(dados)
    if "sequencia" not in preparados:
        registro_id = cast(int, preparados["registro_id"])
        maior_sequencia = repositorio.gerenciador.filter(
            tabela=preparados["tabela"],
            registro_id=registro_id,
        ).aggregate(models.Max("sequencia"))["sequencia__max"]
        preparados["sequencia"] = (maior_sequencia or 0) + 1
    return _inserir_outbox(repositorio, preparados)


class CalendarioTestRunner(DiscoverRunner):
    """Ajusta a estrutura da tabela para os testes de bimestres."""

    def setup_databases(self, **kwargs: Any) -> Any:
        """Prepara as colunas e a restrição de datas da tabela de teste."""
        configuracao = super().setup_databases(**kwargs)
        try:
            if (
                PeriodoEscolar._meta.db_table
                not in connection.introspection.table_names()
            ):
                with connection.schema_editor() as editor:
                    editor.create_model(PeriodoEscolar)
            with connection.cursor() as cursor:
                descricao = connection.introspection.get_table_description(
                    cursor, PeriodoEscolar._meta.db_table
                )
                colunas = {coluna.name for coluna in descricao}
                restricoes = connection.introspection.get_constraints(
                    cursor, PeriodoEscolar._meta.db_table
                )
                com_fuso: set[str] = set()
                if connection.vendor == "postgresql":
                    cursor.execute(
                        "SELECT attname FROM pg_attribute "
                        "WHERE attrelid = %s::regclass AND attnum > 0 "
                        "AND NOT attisdropped AND "
                        "format_type(atttypid, atttypmod) = "
                        "'timestamp with time zone'",
                        [PeriodoEscolar._meta.db_table],
                    )
                    com_fuso = {linha[0] for linha in cursor.fetchall()}
            with connection.schema_editor() as editor:
                for campo in PeriodoEscolar._meta.local_fields:
                    if campo.column not in colunas:
                        editor.add_field(PeriodoEscolar, campo)
                    elif (
                        isinstance(campo, models.DateTimeField)
                        and campo.column in com_fuso
                    ):
                        # A migration usa timestamptz, mas a tabela existente
                        # armazena timestamps sem fuso.
                        comando = sql.SQL(
                            "ALTER TABLE {tabela} ALTER COLUMN {coluna} "
                            "TYPE timestamp without time zone "
                            "USING {coluna}::timestamp without time zone"
                        ).format(
                            tabela=sql.Identifier(
                                PeriodoEscolar._meta.db_table
                            ),
                            coluna=sql.Identifier(campo.column),
                        )
                        with connection.cursor() as cursor:
                            cursor.execute(comando)
                if "chk_semestre_periodo" not in restricoes:
                    # Reproduz a restrição de datas da tabela existente.
                    restricao = models.CheckConstraint(  # type: ignore[call-arg]  # django-stubs 5.0
                        condition=models.Q(
                            periodo_inicio__lte=models.F("periodo_fim")
                        ),
                        name="chk_semestre_periodo",
                    )
                    # O SQLite recria a tabela a partir dos metadados.
                    originais = PeriodoEscolar._meta.constraints
                    PeriodoEscolar._meta.constraints = [
                        *originais,
                        restricao,
                    ]
                    try:
                        editor.add_constraint(PeriodoEscolar, restricao)
                    finally:
                        PeriodoEscolar._meta.constraints = originais
        except Exception:
            super().teardown_databases(configuracao, **kwargs)
            raise
        return configuracao

    def run_suite(self, suite: Any, **kwargs: Any) -> Any:
        """Executa a suíte simulando a trigger de sequência no repository."""
        with patch.object(
            RepositorioOutbox,
            "inserir",
            _inserir_outbox_com_sequencia,
        ):
            return super().run_suite(suite, **kwargs)
