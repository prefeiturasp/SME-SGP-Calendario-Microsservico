"""Registra os models gerenciados das tabelas de eventos."""

from uuid import uuid4

import django.contrib.postgres.functions
import django.db.models.deletion
import django.db.models.functions.datetime
from django.db import migrations, models


class Migration(migrations.Migration):
    """Cria o estado inicial das tabelas gerenciadas pelo Django."""

    initial = True

    dependencies = [("calendario", "0001_initial")]

    operations = [
        migrations.CreateModel(
            name="EventoTipo",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ("descricao", models.CharField(max_length=200)),
                ("local_ocorrencia", models.IntegerField()),
                ("concomitancia", models.BooleanField(default=True)),
                ("tipo_data", models.IntegerField()),
                ("dependencia", models.BooleanField(default=False)),
                ("letivo", models.IntegerField()),
                ("ativo", models.BooleanField(default=True)),
                (
                    "excluido",
                    models.BooleanField(db_default=False, default=False),
                ),
                (
                    "criado_em",
                    models.DateTimeField(
                        db_default=django.db.models.functions.datetime.Now()
                    ),
                ),
                ("alterado_em", models.DateTimeField(null=True)),
                (
                    "alterado_por",
                    models.CharField(blank=True, max_length=200, null=True),
                ),
                (
                    "criado_por",
                    models.CharField(blank=True, max_length=200, null=True),
                ),
                (
                    "criado_rf",
                    models.CharField(blank=True, max_length=100, null=True),
                ),
                (
                    "alterado_rf",
                    models.CharField(blank=True, max_length=100, null=True),
                ),
                ("codigo", models.BigIntegerField()),
                ("somente_leitura", models.BooleanField(default=False)),
                ("evento_escolaaqui", models.BooleanField(default=False)),
                (
                    "codigo_uuid",
                    models.UUIDField(
                        db_default=django.contrib.postgres.functions.RandomUUID(),
                        default=uuid4,
                        unique=True,
                    ),
                ),
            ],
            options={"db_table": "evento_tipo"},
        ),
        migrations.CreateModel(
            name="Evento",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ("nome", models.CharField(max_length=200)),
                (
                    "descricao",
                    models.CharField(blank=True, max_length=500, null=True),
                ),
                ("data_inicio", models.DateField()),
                ("data_fim", models.DateField(null=True)),
                ("letivo", models.CharField(max_length=4)),
                ("feriado_id", models.BigIntegerField(null=True)),
                (
                    "dre_id",
                    models.CharField(blank=True, max_length=20, null=True),
                ),
                (
                    "ue_id",
                    models.CharField(blank=True, max_length=20, null=True),
                ),
                (
                    "criado_em",
                    models.DateTimeField(
                        db_default=django.db.models.functions.datetime.Now()
                    ),
                ),
                (
                    "criado_por",
                    models.CharField(blank=True, max_length=200, null=True),
                ),
                ("alterado_em", models.DateTimeField(null=True)),
                (
                    "alterado_por",
                    models.CharField(blank=True, max_length=200, null=True),
                ),
                (
                    "criado_rf",
                    models.CharField(blank=True, max_length=100, null=True),
                ),
                (
                    "alterado_rf",
                    models.CharField(blank=True, max_length=100, null=True),
                ),
                (
                    "excluido",
                    models.BooleanField(db_default=False, default=False),
                ),
                ("migrado", models.BooleanField(default=False)),
                ("status", models.IntegerField(default=1)),
                ("tipo_perfil_cadastro", models.IntegerField(null=True)),
                ("codigo_uuid", models.UUIDField(null=True, unique=True)),
                (
                    "evento_pai",
                    models.ForeignKey(
                        db_column="evento_pai_id",
                        null=True,
                        on_delete=django.db.models.deletion.DO_NOTHING,
                        to="eventos.evento",
                    ),
                ),
                (
                    "tipo_calendario",
                    models.ForeignKey(
                        db_column="tipo_calendario_id",
                        on_delete=django.db.models.deletion.DO_NOTHING,
                        to="calendario.tipocalendario",
                    ),
                ),
                (
                    "tipo_evento",
                    models.ForeignKey(
                        db_column="tipo_evento_id",
                        on_delete=django.db.models.deletion.DO_NOTHING,
                        to="eventos.eventotipo",
                    ),
                ),
            ],
            options={"db_table": "evento"},
        ),
    ]
