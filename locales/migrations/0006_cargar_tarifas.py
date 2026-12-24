from django.db import migrations

from locales import tarifas


def cargar(apps, schema_editor):
    Tarifa, Local = apps.get_model("locales", "Tarifa"), apps.get_model("locales", "Local")
    # La tarifa que ya existía pasa al formato nuevo, sin perder los locales que la usan.
    Tarifa.objects.filter(distribuidora="Enel", sector="Santiago, red aérea").update(
        distribuidora="ENEL", comuna="Santiago", sector="", red="AEREA")
    tarifas.guardar(tarifas.leer(), Tarifa, Local)

    # Esa tarifa se ofrecía a otras comunas de Enel: cada local queda con la de su propia comuna.
    oficiales = {tarifas.simple(c): c for c in Tarifa.objects.values_list("comuna", flat=True).distinct()}
    for local in Local.objects.filter(tarifa__distribuidora="ENEL").select_related("tarifa"):
        comuna = oficiales.get(tarifas.simple(local.comuna))
        propia = comuna and Tarifa.objects.filter(
            distribuidora="ENEL", comuna=comuna, sector="", red=local.tarifa.red, codigo=local.tarifa.codigo,
        ).order_by("-vigente_desde").first()
        if propia:
            local.comuna, local.tarifa = comuna, propia
            local.save(update_fields=["comuna", "tarifa"])


class Migration(migrations.Migration):
    dependencies = [("locales", "0005_tarifas_por_comuna")]
    operations = [migrations.RunPython(cargar, migrations.RunPython.noop)]
