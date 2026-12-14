from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [("ventas", "0003_eventos_erp")]
    operations = [
        migrations.AddField(model_name="venta", name="almacen_integrado", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="venta", name="almacen_anulacion_pendiente", field=models.BooleanField(default=False)),
    ]
