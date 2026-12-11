"""Garante um único vínculo ativo para cada fechamento bimestral."""

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    """Adiciona a restrição de integridade do evento de fechamento."""

    dependencies = [
        ("calendario", "0003_ajusta_periodos_fechamento"),
        ("eventos", "0002_alter_evento_tipo_calendario"),
    ]

    operations = [
        migrations.AlterField(
            model_name="eventofechamento",
            name="id",
            field=models.BigAutoField(primary_key=True, serialize=False),
        ),
        migrations.AlterField(
            model_name="eventofechamento",
            name="evento",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name="fechamentos",
                to="eventos.evento",
            ),
        ),
        migrations.AlterField(
            model_name="eventofechamento",
            name="fechamento",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name="eventos",
                to="calendario.periodofechamentobimestre",
            ),
        ),
        migrations.AddConstraint(
            model_name="eventofechamento",
            constraint=models.UniqueConstraint(
                condition=models.Q(("excluido", False)),
                fields=("fechamento",),
                name="uk_evento_fechamento_fechamento_ativo",
            ),
        ),
    ]
