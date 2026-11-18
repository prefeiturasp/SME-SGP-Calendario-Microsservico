"""Models do app eventos."""

from collections.abc import Iterable
from enum import IntEnum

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
    descricao = models.CharField(max_length=200)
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
