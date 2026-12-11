"""Ajusta os períodos de fechamento e inclui os campos do modelo base."""

import uuid

import django.contrib.postgres.functions
import django.db.models.deletion
from django.db import migrations, models
from django.db.models.functions import Now


def preencher_codigos_uuid(apps, _schema_editor) -> None:
    """Preenche códigos ausentes antes de torná-los obrigatórios."""
    for nome_modelo in ("PeriodoFechamento", "PeriodoFechamentoBimestre"):
        modelo = apps.get_model("calendario", nome_modelo)
        for registro in modelo.objects.filter(codigo_uuid__isnull=True):
            registro.codigo_uuid = uuid.uuid4()
            registro.save(update_fields=["codigo_uuid"])


class Migration(migrations.Migration):
    """Consolida os ajustes dos períodos de fechamento."""

    dependencies = [
        ("calendario", "0002_alter_periodoescolar_alterado_por_and_more"),
    ]

    operations = [
        migrations.AlterField(
            model_name="periodofechamento",
            name="aplicacao",
            field=models.IntegerField(
                blank=True,
                choices=[
                    (1, "SGP"),
                    (2, "Sondagem Aplicação"),
                    (3, "Sondagem Digitação"),
                ],
                null=True,
            ),
        ),
        migrations.AlterField(
            model_name="periodofechamentobimestre",
            name="inicio_fechamento",
            field=models.DateTimeField(),
        ),
        migrations.AlterField(
            model_name="periodofechamentobimestre",
            name="periodo_escolar",
            field=models.ForeignKey(
                db_column="periodo_escolar_id",
                on_delete=django.db.models.deletion.DO_NOTHING,
                to="calendario.periodoescolar",
            ),
        ),
        migrations.AlterField(
            model_name="periodofechamentobimestre",
            name="periodo_fechamento",
            field=models.ForeignKey(
                db_column="periodo_fechamento_id",
                on_delete=django.db.models.deletion.DO_NOTHING,
                to="calendario.periodofechamento",
            ),
        ),
        migrations.AddField(
            model_name="periodofechamentobimestre",
            name="criado_em",
            field=models.DateTimeField(db_default=Now()),
        ),
        migrations.AddField(
            model_name="periodofechamentobimestre",
            name="criado_por",
            field=models.CharField(blank=True, max_length=200, null=True),
        ),
        migrations.AddField(
            model_name="periodofechamentobimestre",
            name="criado_rf",
            field=models.CharField(blank=True, max_length=100, null=True),
        ),
        migrations.AddField(
            model_name="periodofechamentobimestre",
            name="alterado_em",
            field=models.DateTimeField(null=True),
        ),
        migrations.AddField(
            model_name="periodofechamentobimestre",
            name="alterado_por",
            field=models.CharField(blank=True, max_length=200, null=True),
        ),
        migrations.AddField(
            model_name="periodofechamentobimestre",
            name="alterado_rf",
            field=models.CharField(blank=True, max_length=100, null=True),
        ),
        migrations.AddField(
            model_name="periodofechamento",
            name="excluido",
            field=models.BooleanField(db_default=False, default=False),
        ),
        migrations.AddField(
            model_name="periodofechamentobimestre",
            name="excluido",
            field=models.BooleanField(db_default=False, default=False),
        ),
        migrations.RunPython(
            preencher_codigos_uuid,
            migrations.RunPython.noop,
        ),
        migrations.AlterField(
            model_name="periodofechamento",
            name="codigo_uuid",
            field=models.UUIDField(
                db_default=django.contrib.postgres.functions.RandomUUID(),
                default=uuid.uuid4,
                unique=True,
            ),
        ),
        migrations.AlterField(
            model_name="periodofechamentobimestre",
            name="codigo_uuid",
            field=models.UUIDField(
                db_default=django.contrib.postgres.functions.RandomUUID(),
                default=uuid.uuid4,
                unique=True,
            ),
        ),
    ]
