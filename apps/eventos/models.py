"""Models do app eventos."""

from collections.abc import Iterable
from enum import IntEnum

from django.db import models

from apps.core.constants import (
    CodigoTipoEvento,
    EventoLetivo,
    LocalOcorrencia,
    StatusEvento,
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
    """Representa um evento do calendário."""

    id = models.BigAutoField(primary_key=True)
    nome = models.CharField(max_length=200)
    descricao = models.CharField(
        max_length=500,
        null=True,  # NOSONAR
        blank=True,
    )
    data_inicio = models.DateField()
    data_fim = models.DateField(null=True, blank=True)
    letivo = models.CharField(max_length=4)
    feriado = models.ForeignKey(
        "calendario.FeriadoCalendario",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="eventos",
    )
    tipo_calendario = models.ForeignKey(
        "calendario.TipoCalendario",
        on_delete=models.PROTECT,
        related_name="evento",
    )
    tipo_evento = models.ForeignKey(
        EventoTipo,
        on_delete=models.PROTECT,
        related_name="eventos",
    )
    dre_id = models.CharField(
        max_length=20,
        null=True,
        blank=True,
        db_column="dre_id",  # NOSONAR
    )
    ue_id = models.CharField(
        max_length=20,
        null=True,
        blank=True,
        db_column="ue_id",  # NOSONAR
    )
    evento_pai = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="eventos_filhos",
    )
    migrado = models.BooleanField(default=False, db_default=False)
    status = models.IntegerField(
        default=StatusEvento.APROVADO, db_default=StatusEvento.APROVADO
    )
    tipo_perfil_cadastro = models.IntegerField(null=True, blank=True)

    class Meta:
        """Configura o mapeamento da tabela."""

        db_table = "evento"
        ordering = ["data_inicio", "id"]
        constraints = [
            models.CheckConstraint(
                check=models.Q(ue_id__isnull=True)
                | models.Q(dre_id__isnull=False),
                name="evento_escopo_ck",
            ),
        ]


class EventoFechamento(ModeloBase):
    """Vincula um evento ao período de fechamento de um bimestre."""

    id = models.BigAutoField(primary_key=True)
    evento = models.ForeignKey(
        Evento,
        on_delete=models.CASCADE,
        related_name="fechamentos",
    )
    fechamento = models.ForeignKey(
        "calendario.PeriodoFechamentoBimestre",
        on_delete=models.CASCADE,
        related_name="eventos",
    )

    class Meta:
        """Configura o mapeamento da tabela."""

        db_table = "evento_fechamento"
        constraints = [
            models.UniqueConstraint(
                fields=["fechamento"],
                condition=models.Q(excluido=False),
                name="uk_evento_fechamento_fechamento_ativo",
            ),
        ]
