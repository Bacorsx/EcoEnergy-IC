from datetime import date

from django.db import migrations

FUENTE = (
    "https://www.enel.cl/content/dam/enel-cl/es/personas/informacion-de-utilidad/"
    "tarifas-y-reglamentos/tarifas/tarifas-reguladas/2026/Enel%20Distribuci%C3%B3n%20Chile%20SA._"
    "Tarifas%20Suministro%20El%C3%A9ctrico%208T_%20VAD%205T%20Diciembre%20de%202026.pdf"
)


def crear(apps, schema_editor):
    # Valores con IVA de la página 11 del pliego. El servicio público no lleva IVA.
    apps.get_model("locales", "Tarifa").objects.get_or_create(
        distribuidora="Enel", codigo="BT2", sector="Santiago, red aérea",
        vigente_desde=date(2026, 12, 1),
        defaults={
            "cargo_fijo": "738.100", "energia": "162.041", "transporte": "20.489",
            "servicio_publico": "0.911", "potencia_presente": "21818.930",
            "potencia_parcial": "12486.000", "fuente_url": FUENTE,
            "nota": "No incluye el recargo del Fondo de Estabilización, que se suma sobre 350 kWh al mes. "
                    "No corresponde a Colina ni a algunos sectores de Lo Barnechea, que tienen otro "
                    "cargo de potencia.",
        },
    )


class Migration(migrations.Migration):
    dependencies = [("locales", "0001_initial")]
    operations = [migrations.RunPython(crear, migrations.RunPython.noop)]
