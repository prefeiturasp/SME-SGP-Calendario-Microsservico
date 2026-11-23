"""Models do app calendario."""

from django.db import models
from django.db.models.functions import Now


class Modalidade(models.Model):
    """Representa uma modalidade de ensino."""

    id = models.BigAutoField(primary_key=True)
    descricao = models.CharField(max_length=200, null=True)
    codigo_uuid = models.UUIDField(null=True, unique=True)

    class Meta:
        """Configura o mapeamento da tabela."""

        db_table = "modalidade"


class TipoCalendario(models.Model):
    """Representa um tipo de calendário escolar."""

    id = models.BigAutoField(primary_key=True)
    ano_letivo = models.IntegerField()
    nome = models.CharField(max_length=50)
    situacao = models.BooleanField(default=True, db_default=True)
    criado_em = models.DateTimeField(db_default=Now())
    alterado_em = models.DateTimeField(null=True)
    excluido = models.BooleanField(default=False, db_default=False)
    migrado = models.BooleanField(default=False, db_default=False)
    semestre = models.IntegerField(null=True)
    modalidade = models.ForeignKey(
        Modalidade,
        db_column="id_modalidade",
        null=True,
        on_delete=models.DO_NOTHING,
    )
    periodo = models.IntegerField(null=True)
    criado_rf = models.CharField(max_length=100, null=True)
    alterado_rf = models.CharField(max_length=100, null=True)
    criado_por = models.CharField(max_length=200, null=True)
    alterado_por = models.CharField(max_length=200, null=True)
    codigo_uuid = models.UUIDField(null=True, unique=True)

    class Meta:
        """Configura o mapeamento da tabela."""

        db_table = "tipo_calendario"


class PeriodoEscolar(models.Model):
    """Representa um período escolar."""

    id = models.BigAutoField(primary_key=True)
    tipo_calendario = models.ForeignKey(
        TipoCalendario,
        db_column="id_tipo_calendario",
        null=True,
        on_delete=models.DO_NOTHING,
    )
    bimestre = models.IntegerField()
    periodo_inicio = models.DateTimeField()
    periodo_fim = models.DateTimeField()
    criado_em = models.DateTimeField(db_default=Now())
    criado_por = models.CharField(max_length=200, null=True)
    criado_rf = models.CharField(max_length=100, null=True)
    alterado_em = models.DateTimeField(null=True)
    alterado_por = models.CharField(max_length=200, null=True)
    alterado_rf = models.CharField(max_length=100, null=True)
    codigo_uuid = models.UUIDField(null=True, unique=True)

    class Meta:
        """Configura o mapeamento da tabela."""

        db_table = "periodo_escolar"


class PeriodoFechamento(models.Model):
    """Representa um período de fechamento do calendário."""

    id = models.BigAutoField(primary_key=True)
    ue_id = models.BigIntegerField(max_length=10, null=True)
    dre_id = models.BigIntegerField(max_length=10, null=True)
    migrado = models.BooleanField(default=False, db_default=False)
    criado_em = models.DateTimeField(db_default=Now())
    criado_por = models.CharField(max_length=200, null=True)
    alterado_em = models.DateTimeField(null=True)
    alterado_por = models.CharField(max_length=200, null=True)
    criado_rf = models.CharField(max_length=100, null=True)
    excluido = models.BooleanField(default=False, db_default=False)
    alterado_rf = models.CharField(max_length=100, null=True)
    aplicacao = models.IntegerField()
    codigo_uuid = models.UUIDField(null=True, unique=True)

    class Meta:
        """Configura o mapeamento da tabela."""

        db_table = "periodo_fechamento"


class PeriodoFechamentoBimestre(models.Model):
    """Representa a relação entre período de fechamento e bimestre."""

    id = models.BigAutoField(primary_key=True)
    periodo_fechamento = models.ForeignKey(
        PeriodoFechamento,
        db_column="id_periodo_fechamento",
        null=True,
        on_delete=models.DO_NOTHING,
    )
    periodo_escolar = models.ForeignKey(
        PeriodoEscolar,
        db_column="id_periodo_escolar",
        null=True,
        on_delete=models.DO_NOTHING,
    )
    inicio_fechamento = models.DateTimeField(blank=True, null=True)
    final_fechamento = models.DateTimeField()
    codigo_uuid = models.UUIDField(null=True, unique=True)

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
    ue_id = models.CharField(max_length=15, null=True, blank=True, db_column="ue_id")
    dre = models.ForeignKey(
        Dre,
        db_column="id_dre",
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


class FeriadoCalendario(models.Model):
    """Representa um feriado do calendário."""

    id = models.BigAutoField(primary_key=True)
    nome = models.CharField(max_length=50)
    abrangencia = models.IntegerField()
    data_feriado = models.DateTimeField()
    tipo = models.CharField(max_length=100)
    ativo = models.BooleanField(default=True)
    criado_em = models.DateTimeField(db_default=Now())
    criado_por = models.CharField(max_length=200)
    alterado_em = models.DateTimeField(null=True)
    alterado_por = models.CharField(max_length=200, null=True)
    criado_rf = models.CharField(max_length=100)
    alterado_rf = models.CharField(max_length=100, null=True)
    codigo_uuid = models.UUIDField(null=True, unique=True)
    excluido = models.BooleanField(unique=True, default=False, db_default=False)

    class Meta:
        """Configura o mapeamento da tabela."""

        db_table = "feriado_calendario"
