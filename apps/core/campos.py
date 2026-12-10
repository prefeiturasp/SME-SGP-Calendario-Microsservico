"""Campos de model para colunas herdadas do banco do Calendário.

Algumas tabelas já existem no banco com tipos do legado. Estes campos
convertem esses tipos para valores simples nas demais camadas.
"""

import json
from datetime import date, datetime
from typing import Any

from django.contrib.postgres.fields import ArrayField
from django.db import models
from django.db.backends.base.base import BaseDatabaseWrapper
from django.db.models.expressions import Expression


class DataSemHora(models.DateField):
    """Data gravada em coluna ``timestamp`` sem fuso.

    O PostgreSQL devolve ``datetime`` para essas colunas. O campo descarta a
    hora para que a data não mude com o fuso horário.
    """

    def from_db_value(
        self,
        value: date | None,
        expression: Expression | None,
        connection: BaseDatabaseWrapper | None,
    ) -> date | None:
        """Converte o valor lido do banco em data.

        Args:
            value: Valor da coluna.
            expression: Expressão da consulta, não usada.
            connection: Conexão do banco, não usada.

        Returns:
            A data sem hora, ou None.
        """
        if isinstance(value, datetime):
            return value.date()
        return value


class InteiroEmTexto(models.CharField):  # type: ignore[type-arg]
    """Código inteiro gravado em coluna de texto, como um enum do PostgreSQL.

    O enum ``calendario.tipo_feriado`` tem os valores ``'1'`` e ``'2'`` e não
    aceita inteiros. O campo grava o texto e devolve o inteiro.
    """

    def from_db_value(
        self,
        value: str | None,
        expression: Expression | None,
        connection: BaseDatabaseWrapper | None,
    ) -> int | None:
        """Converte o texto lido do banco em inteiro.

        Args:
            value: Valor da coluna.
            expression: Expressão da consulta, não usada.
            connection: Conexão do banco, não usada.

        Returns:
            O código inteiro, ou None.
        """
        return None if value is None else int(value)

    def to_python(self, value: Any) -> int | None:
        """Normaliza o valor recebido para inteiro.

        Args:
            value: Texto ou inteiro.

        Returns:
            O código inteiro, ou None.
        """
        return None if value is None else int(value)

    def get_prep_value(self, value: Any) -> str | None:
        """Prepara o código para gravação como texto.

        Args:
            value: Código inteiro, ou texto equivalente.

        Returns:
            O código em texto, ou None.
        """
        return None if value is None else str(int(value))


class ListaInteiros(ArrayField):
    """Armazena inteiros em array com suporte ao SQLite de testes."""

    def __init__(
        self,
        base_field: "models.Field[object, object] | None" = None,
        size: int | None = None,
        **kwargs: Any,
    ) -> None:
        """Configura o array com elementos inteiros.

        Args:
            base_field: Campo-base recebido pela reconstrução de migrations.
            size: Quantidade máxima de elementos, quando definida.
            **kwargs: Opções comuns dos campos Django.
        """
        super().__init__(base_field or models.IntegerField(), size, **kwargs)

    def db_type(self, connection: BaseDatabaseWrapper) -> str | None:
        """Usa texto JSON somente no SQLite empregado pelos testes.

        Args:
            connection: Conexão usada para gerar o schema.

        Returns:
            Tipo textual no SQLite ou array de inteiros no PostgreSQL.
        """
        if connection.vendor == "sqlite":
            return "text"
        return super().db_type(connection)

    def get_placeholder(
        self,
        value: Any,
        compiler: Any,
        connection: BaseDatabaseWrapper,
    ) -> str:
        """Evita o cast PostgreSQL quando a conexão é SQLite."""
        if connection.vendor == "sqlite":
            return "%s"
        return super().get_placeholder(value, compiler, connection)

    def get_db_prep_value(
        self,
        value: Any,
        connection: BaseDatabaseWrapper,
        prepared: bool = False,
    ) -> Any:
        """Serializa a lista como JSON no SQLite de testes."""
        if connection.vendor == "sqlite":
            return None if value is None else json.dumps(value)
        return super().get_db_prep_value(value, connection, prepared)

    def from_db_value(
        self,
        value: Any,
        expression: Expression | None,
        connection: BaseDatabaseWrapper,
    ) -> list[int] | None:
        """Converte o JSON de testes ou mantém o array do PostgreSQL."""
        if value is None:
            return None
        if connection.vendor == "sqlite" and isinstance(value, str):
            return [int(item) for item in json.loads(value)]
        return [int(item) for item in value]

    def to_python(self, value: Any) -> list[int] | None:
        """Normaliza listas e representações JSON para inteiros."""
        if value is None:
            return None
        if isinstance(value, str):
            value = json.loads(value)
        return [int(item) for item in value]
