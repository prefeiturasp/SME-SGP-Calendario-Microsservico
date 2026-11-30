"""Campos de model para colunas herdadas do banco do Calendário.

Algumas tabelas já existem no banco com tipos do legado. Estes campos
convertem esses tipos para valores simples nas demais camadas.
"""

from datetime import date, datetime
from typing import Any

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
