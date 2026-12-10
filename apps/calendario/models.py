"""Models do app calendario."""

from django.contrib.postgres.functions import RandomUUID
from django.db import models
from django.db.models.functions import Now

from apps.calendario.constants import APLICACOES_CHOICES
from apps.core.campos import DataSemHora, InteiroEmTexto, ListaInteiros
from apps.core.models import ModeloBase


class Modalidade(models.Model):
    """Representa uma modalidade de ensino."""

    id = models.BigAutoField(primary_key=True)
    descricao = models.CharField(
        max_length=200,
        blank=True,
        null=True,  # NOSONAR
    )
    codigo_uuid = models.UUIDField(
        db_default=RandomUUID(),
        null=True,
        unique=True,
    )
    modalidades_pedagogicas = ListaInteiros(
        default=list,
        db_default=[],
        blank=True,
        null=True,
    )
    exigir_semestre = models.BooleanField(
        default=False,
        db_default=False,
        null=True,
    )

    class Meta:
        """Configura o mapeamento da tabela."""

        db_table = "modalidade"


class TipoCalendario(ModeloBase):
    """Representa um tipo de calendário escolar."""

    id = models.BigAutoField(primary_key=True)
    ano_letivo = models.IntegerField()
    nome = models.CharField(max_length=50)
    situacao = models.BooleanField(default=True, db_default=True)
    migrado = models.BooleanField(default=False, db_default=False)
    semestre = models.IntegerField(null=True)
    modalidade = models.ForeignKey(
        Modalidade,
        db_column="id_modalidade",
        null=True,
        on_delete=models.DO_NOTHING,
    )
    periodo = models.IntegerField(null=True)

    class Meta:
        """Configura o mapeamento da tabela."""

        db_table = "tipo_calendario"


class PeriodoEscolar(models.Model):
    """Representa um período escolar."""

    id = models.BigAutoField(primary_key=True)
    tipo_calendario = models.ForeignKey(
        TipoCalendario,
        db_column="tipo_calendario_id",
        null=True,
        on_delete=models.DO_NOTHING,
    )
    bimestre = models.IntegerField()
    periodo_inicio = models.DateTimeField()
    periodo_fim = models.DateTimeField()
    criado_em = models.DateTimeField(db_default=Now())
    criado_por = models.CharField(
        max_length=200,
        null=True,  # NOSONAR
        blank=True,
    )
    criado_rf = models.CharField(
        max_length=100,
        null=True,  # NOSONAR
        blank=True,
    )
    alterado_em = models.DateTimeField(null=True)
    alterado_por = models.CharField(
        max_length=200,
        null=True,  # NOSONAR
        blank=True,
    )
    alterado_rf = models.CharField(
        max_length=100,
        null=True,  # NOSONAR
        blank=True,
    )
    codigo_uuid = models.UUIDField(null=True, unique=True)

    class Meta:
        """Configura o mapeamento da tabela."""

        db_table = "periodo_escolar"


class PeriodoFechamento(models.Model):
    """Representa um período de fechamento do calendário."""

    id = models.BigAutoField(primary_key=True)
    ue_id = models.BigIntegerField(null=True)
    dre_id = models.BigIntegerField(null=True)
    migrado = models.BooleanField(default=False, db_default=False)
    criado_em = models.DateTimeField(db_default=Now())
    criado_por = models.CharField(
        max_length=200,
        null=True,  # NOSONAR
        blank=True,
    )
    alterado_em = models.DateTimeField(null=True)
    alterado_por = models.CharField(
        max_length=200,
        null=True,  # NOSONAR
        blank=True,
    )
    criado_rf = models.CharField(
        max_length=100,
        null=True,  # NOSONAR
        blank=True,
    )
    alterado_rf = models.CharField(
        max_length=100,
        null=True,  # NOSONAR
        blank=True,
    )
    aplicacao = models.IntegerField(
        choices=APLICACOES_CHOICES,
        blank=True,
        null=True,
    )
    codigo_uuid = models.UUIDField(null=True, unique=True)

    class Meta:
        """Configura o mapeamento da tabela."""

        db_table = "periodo_fechamento"


class PeriodoFechamentoBimestre(models.Model):
    """Representa a relação entre período de fechamento e bimestre."""

    id = models.BigAutoField(primary_key=True)
    periodo_fechamento = models.ForeignKey(
        PeriodoFechamento,
        db_column="periodo_fechamento_id",
        on_delete=models.DO_NOTHING,
    )
    periodo_escolar = models.ForeignKey(
        PeriodoEscolar,
        db_column="periodo_escolar_id",
        on_delete=models.DO_NOTHING,
    )
    inicio_fechamento = models.DateTimeField()
    final_fechamento = models.DateTimeField()
    codigo_uuid = models.UUIDField(null=True, unique=True)
    criado_em = models.DateTimeField(db_default=Now())
    criado_por = models.CharField(
        max_length=200, null=True, blank=True  # NOSONAR
    )
    criado_rf = models.CharField(
        max_length=100, null=True, blank=True  # NOSONAR
    )
    alterado_em = models.DateTimeField(null=True)
    alterado_por = models.CharField(
        max_length=200, null=True, blank=True  # NOSONAR
    )
    alterado_rf = models.CharField(
        max_length=100, null=True, blank=True  # NOSONAR
    )

    class Meta:
        """Configura o mapeamento da tabela."""

        db_table = "periodo_fechamento_bimestre"


class Dre(models.Model):
    """Representa uma Diretoria Regional de Ensino (DRE)."""

    id = models.BigIntegerField(primary_key=True)
    dre_id = models.CharField(max_length=15, blank=True, null=True)
    abreviacao = models.CharField(max_length=10, blank=True, null=True)
    nome = models.CharField(max_length=100, null=True, blank=True)
    data_atualizacao = models.DateTimeField(blank=True, null=True)
    codigo_uuid = models.UUIDField(null=True, unique=True, blank=True)

    class Meta:
        """Configura o mapeamento da tabela."""

        managed = False
        db_table = "dre"


class Ue(models.Model):
    """Representa uma Unidade Escolar (UE)."""

    id = models.BigIntegerField(primary_key=True)
    ue_id = models.CharField(
        max_length=15, null=True, blank=True, db_column="ue_id"
    )
    dre = models.ForeignKey(
        Dre,
        db_column="dre_id",
        null=True,
        on_delete=models.DO_NOTHING,
    )
    nome = models.CharField(max_length=200, null=True, blank=True)
    tipo_escola = models.SmallIntegerField(null=True)
    data_atualizacao = models.DateTimeField(blank=True, null=True)
    codigo_uuid = models.UUIDField(null=True, unique=True)

    class Meta:
        """Configura o mapeamento da tabela."""

        managed = False
        db_table = "ue"


class FeriadoCalendario(ModeloBase):
    """Tipo de feriado do catálogo usado nos calendários.

    Mapeia a tabela ``feriado_calendario`` que já existe no banco. As regras
    de negócio ficam no service, não em constraints.
    """

    id = models.BigAutoField(primary_key=True)
    nome = models.CharField(max_length=50)
    abrangencia = models.IntegerField()
    data_feriado = DataSemHora()
    tipo = InteiroEmTexto(max_length=1)
    ativo = models.BooleanField(default=True, db_default=True)

    class Meta:
        """Configura o mapeamento da tabela."""

        db_table = "feriado_calendario"
