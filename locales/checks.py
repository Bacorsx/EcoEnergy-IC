from django.conf import settings
from django.core.checks import Warning, register


@register(deploy=True)
def responsable_de_datos(app_configs, **kwargs):
    if settings.RESPONSABLE_DATOS and settings.CONTACTO_DATOS:
        return []
    return [Warning(
        "La página de privacidad no dice quién responde por los datos.",
        hint="Define RESPONSABLE_DATOS y CONTACTO_DATOS antes de abrir la app a clientes.",
        id="ecoenergy.W001",
    )]
