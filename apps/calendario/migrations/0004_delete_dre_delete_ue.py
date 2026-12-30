from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("calendario", "0003_ajusta_periodos_fechamento"),
    ]

    operations = [
        migrations.DeleteModel(name="Dre"),
        migrations.DeleteModel(name="Ue"),
    ]
