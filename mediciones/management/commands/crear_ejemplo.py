from datetime import time

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from dispositivos.models import Category, Product
from locales.models import Horario, Local, Tarifa
from mediciones import importador, simulador
from usuarios.models import User

NOMBRE = "Minimarket simulado"


class Command(BaseCommand):
    help = "Crea un local con 70 días de consumo SIMULADO en la empresa de un usuario."

    def add_arguments(self, parser):
        parser.add_argument("usuario")

    @transaction.atomic
    def handle(self, *args, usuario, **options):
        user = User.objects.filter(username=usuario).first()
        if not user or not user.organization_id:
            raise CommandError("Ese usuario no existe o no tiene empresa.")
        if Local.objects.filter(organization=user.organization, nombre=NOMBRE).exists():
            raise CommandError(f"Ya existe “{NOMBRE}”. Elimínalo antes de crear otro.")

        tarifa = Tarifa.objects.vigentes().filter(
            distribuidora="ENEL", comuna="Santiago", codigo="BT2", red="AEREA").first()
        local = Local.objects.create(
            tarifa=tarifa,
            organization=user.organization, nombre=NOMBRE, rubro="MINIMARKET", comuna="Santiago",
            distribuidora="ENEL", opcion_tarifa="BT2", kw_contratados=6, trabajadores=3,
        )
        for dia in range(7):
            Horario.objects.create(
                local=local, dia=dia, abre=time(simulador.ABRE), cierra=time(simulador.CIERRA))
        for nombre, ficha in simulador.EQUIPOS.items():
            datos = dict(ficha)
            categoria, _ = Category.objects.get_or_create(name=datos.pop("categoria"))
            Product.objects.create(organization=user.organization, local=local, name=nombre,
                                   category=categoria, **datos)

        lecturas, _ = simulador.generar(timezone.now())
        importador.guardar(
            importador.leer_csv(simulador.como_csv(lecturas), local), local, user,
            "consumo-simulado.csv", simulada=True,
        )
        self.stdout.write(f"Se creó “{NOMBRE}” con datos simulados. Ábrelo en Mediciones.")
