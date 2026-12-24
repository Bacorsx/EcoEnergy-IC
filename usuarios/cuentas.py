"""Derechos de las personas sobre sus datos: obtener una copia y eliminarlos."""
from django.db import transaction

from dispositivos.models import Device, Product, Zone
from locales.models import Local
from mediciones.models import Importacion


def datos_de(user):
    org = user.organization
    datos = {
        "usuario": {
            "nombre_de_usuario": user.username, "nombre": user.first_name, "apellido": user.last_name,
            "correo": user.email, "cuenta_creada": user.date_joined, "ultimo_ingreso": user.last_login,
            "privacidad_aceptada": user.privacidad_aceptada_en,
            "version_privacidad": user.privacidad_version,
        },
        "empresa": None,
    }
    if org:
        datos["empresa"] = {
            "nombre": org.name,
            "locales": list(Local.objects.filter(organization=org).values(
                "nombre", "rubro", "comuna", "direccion", "distribuidora", "opcion_tarifa",
                "kw_contratados", "precio_kwh_propio", "cargo_fijo_propio", "precio_kw_propio", "trabajadores")),
            "equipos": list(Product.objects.filter(organization=org).values(
                "name", "marca", "model", "serial_number", "potencia_w", "consumo_kwh_dia")),
            "cargas_de_lecturas": list(Importacion.objects.filter(local__organization=org).values(
                "archivo", "fecha", "usuario__username", "nuevas", "simulada")),
        }
    return datos


@transaction.atomic
def eliminar(user):
    """
    Borra físicamente a la persona. Si era la única de su empresa, borra también la empresa.

    Aquí no sirve el borrado lógico: dejaría los datos personales guardados.
    """
    org = user.organization
    es_unica = org and not user.companeros().exists()
    if es_unica:
        # En orden, porque algunas relaciones impiden borrar mientras estén en uso.
        Product.all_objects.filter(organization=org).hard_delete()
        Product.all_objects.filter(device__organization=org).hard_delete()
        Device.all_objects.filter(organization=org).hard_delete()
        Zone.all_objects.filter(organization=org).hard_delete()
        Local.all_objects.filter(organization=org).hard_delete()
    user.hard_delete()
    if es_unica:
        org.hard_delete()
