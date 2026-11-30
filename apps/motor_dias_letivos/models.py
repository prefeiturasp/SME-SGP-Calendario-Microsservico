"""Models do motor de dias letivos."""

from uuid import uuid4

from django.contrib.postgres.functions import RandomUUID
from django.db import models

from apps.core.models import ModeloBase


class VisaoCalendario(ModeloBase):
    """Total de dias letivos de um calendário, da SME ou de uma UE."""

    tipo_calendario_id = models.BigIntegerField()
    dre_codigo = models.CharField(max_length=6, null=True, blank=True)
    ue_codigo = models.CharField(max_length=6, null=True, blank=True)
    total_dias_letivos = models.SmallIntegerField()
    minimo_dias_letivos = models.SmallIntegerField()
    dias_faltantes = models.SmallIntegerField()
    desatualizada = models.BooleanField(default=False)
    ultima_alteracao = models.DateTimeField()

    class Meta:
        """Visão consolidada por tipo de calendário e UE."""

        db_table = "visao_calendario"
        constraints = [
            models.UniqueConstraint(
                fields=["tipo_calendario_id", "ue_codigo"],
                name="uq_visao_calendario_tipo_ue",
            ),
            models.UniqueConstraint(
                fields=["tipo_calendario_id"],
                condition=models.Q(ue_codigo__isnull=True),
                name="uq_visao_calendario_sme",
            ),
        ]


class VisaoCalendarioDia(models.Model):
    """Datas da visão consolidada."""

    visao_calendario = models.ForeignKey(
        VisaoCalendario, on_delete=models.CASCADE, related_name="dias"
    )
    data = models.DateField()
    dia_letivo = models.BooleanField()
    motivo = models.CharField(max_length=30)
    evento_id = models.BigIntegerField(null=True, blank=True)
    bimestre = models.SmallIntegerField(null=True, blank=True)
    aviso = models.CharField(max_length=30, null=True, blank=True)
    codigo_uuid = models.UUIDField(
        default=uuid4, db_default=RandomUUID(), unique=True
    )

    class Meta:
        """Tabela com uma linha por data da visão."""

        db_table = "visao_calendario_dia"
        constraints = [
            models.UniqueConstraint(
                fields=["visao_calendario", "data"],
                name="uq_visao_calendario_dia_data",
            )
        ]
