"""Inclui auditoria nos bimestres do período de fechamento."""

from django.db import migrations, models
from django.db.models.functions import Now


class Migration(migrations.Migration):
    """Inclui a auditoria dos bimestres do período de fechamento."""

    dependencies = [
        ("calendario", "0004_alter_periodofechamento_aplicacao_and_more")
    ]

    operations = [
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
    ]
