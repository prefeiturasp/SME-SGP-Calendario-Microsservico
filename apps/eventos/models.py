"""Models do app eventos."""

from collections.abc import Iterable
from enum import IntEnum
from typing import cast
from uuid import UUID

from django.db import models

from apps.core.constants import (
    CodigoTipoEvento,
    EventoLetivo,
    LocalOcorrencia,
    TipoData,
)
from apps.core.models import ModeloBase


def _choices(enum: Iterable[IntEnum]) -> list[tuple[int, str]]:
    """Converte um IntEnum em uma lista de choices do Django."""
    return [(e.value, e.name) for e in enum]


class EventoTipo(ModeloBase):
    """Representa um tipo de evento."""

    id = models.BigAutoField(primary_key=True)
    descricao = models.CharField(
        max_length=200,
        blank=True,
        null=True,  # NOSONAR
    )
    local_ocorrencia = models.IntegerField(choices=_choices(LocalOcorrencia))
    concomitancia = models.BooleanField(db_default=True, default=True)
    tipo_data = models.IntegerField(choices=_choices(TipoData))
    dependencia = models.BooleanField(db_default=False, default=False)
    letivo = models.IntegerField(choices=_choices(EventoLetivo))
    ativo = models.BooleanField(default=True, db_default=True)
    codigo = models.BigIntegerField(choices=_choices(CodigoTipoEvento))
    somente_leitura = models.BooleanField(db_default=False, default=False)
    evento_escolaaqui = models.BooleanField(db_default=False, default=False)

    class Meta:
        """Configura o mapeamento da tabela."""

        db_table = "evento_tipo"


class Evento(ModeloBase):
    """Mapeia um evento existente no banco do Calendário Escolar."""

    id = models.BigAutoField(primary_key=True)
    codigo_uuid = cast(
        "models.UUIDField[str | UUID, UUID]",
        models.UUIDField(
            null=True,
            unique=True,
        ),
    )
    nome = models.CharField(max_length=200)
    descricao = models.CharField(
        max_length=500, blank=True, null=True  # NOSONAR
    )
    data_inicio = models.DateField()
    data_fim = models.DateField(null=True)
    letivo = models.CharField(max_length=4)
    feriado_id = models.BigIntegerField(null=True)
    tipo_calendario = models.ForeignKey(
        "calendario.TipoCalendario",
        db_column="tipo_calendario_id",
        on_delete=models.DO_NOTHING,
    )
    tipo_evento = models.ForeignKey(
        EventoTipo,
        db_column="tipo_evento_id",
        on_delete=models.DO_NOTHING,
    )
    dre_id = models.CharField(max_length=20, blank=True, null=True)  # NOSONAR
    ue_id = models.CharField(max_length=20, blank=True, null=True)  # NOSONAR
    evento_pai = models.ForeignKey(
        "self",
        db_column="evento_pai_id",
        null=True,
        on_delete=models.DO_NOTHING,
    )
    migrado = models.BooleanField(default=False)
    status = models.IntegerField(default=1)
    tipo_perfil_cadastro = models.IntegerField(null=True)

    class Meta:
        """Configura o mapeamento da tabela administrada pelo Django."""

        db_table = "evento"
