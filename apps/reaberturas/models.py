"""Models do app reaberturas."""

from django.db import models

from apps.calendario.models import Dre, TipoCalendario, Ue
from apps.core.models import ModeloBase


class FechamentoReabertura(ModeloBase):
    """Reabertura do fechamento de bimestres de um calendário.

    Vale para toda a rede (sem DRE), para as escolas de uma DRE (DRE sem
    UE) ou para uma UE (DRE e UE).
    """

    id = models.BigAutoField(primary_key=True)
    descricao = models.TextField(null=True, blank=True)
    inicio = models.DateTimeField(null=True)
    fim = models.DateTimeField(null=True)
    tipo_calendario = models.ForeignKey(
        TipoCalendario,
        db_column="tipo_calendario_id",
        on_delete=models.DO_NOTHING,
    )
    dre = models.ForeignKey(
        Dre,
        db_column="dre_id",
        null=True,
        on_delete=models.DO_NOTHING,
    )
    ue = models.ForeignKey(
        Ue,
        db_column="ue_id",
        null=True,
        on_delete=models.DO_NOTHING,
    )
    wf_aprovacao_id = models.BigIntegerField(null=True)
    status = models.IntegerField(null=True)
    migrado = models.BooleanField(null=True)
    aprovador_id = models.BigIntegerField(null=True)
    aprovado_em = models.DateTimeField(null=True)
    aplicacao = models.IntegerField(null=True)

    class Meta:
        """Configura o mapeamento da tabela."""

        managed = False
        db_table = "fechamento_reabertura"


class FechamentoReaberturaBimestre(ModeloBase):
    """Bimestre liberado por uma reabertura."""

    id = models.BigAutoField(primary_key=True)
    reabertura = models.ForeignKey(
        FechamentoReabertura,
        db_column="fechamento_reabertura_id",
        null=True,
        related_name="bimestres",
        on_delete=models.DO_NOTHING,
    )
    bimestre = models.IntegerField(null=True)

    class Meta:
        """Configura o mapeamento da tabela."""

        managed = False
        db_table = "fechamento_reabertura_bimestre"
