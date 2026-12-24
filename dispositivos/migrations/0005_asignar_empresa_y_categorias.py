from django.db import migrations
from django.db.models import OuterRef, Subquery

CATEGORIAS = [
    "Refrigeración", "Cocina y hornos", "Iluminación", "Climatización",
    "Motores y herramientas", "Computación", "Otros",
]


def completar(apps, schema_editor):
    Product = apps.get_model("dispositivos", "Product")
    Device = apps.get_model("dispositivos", "Device")
    Category = apps.get_model("dispositivos", "Category")

    # Cada producto hereda la empresa de su dispositivo. Los que no tienen
    # dispositivo quedan sin empresa y solo los ve un superusuario.
    empresa = Device.objects.filter(pk=OuterRef("device_id")).values("organization_id")[:1]
    Product.objects.filter(device__isnull=False).update(organization_id=Subquery(empresa))

    # Sin categorías, una empresa nueva no podría crear productos.
    for name in CATEGORIAS:
        if not Category.objects.filter(name__iexact=name).exists():
            Category.objects.create(name=name)


class Migration(migrations.Migration):

    dependencies = [("dispositivos", "0004_producto_con_empresa")]

    operations = [migrations.RunPython(completar, migrations.RunPython.noop)]
