from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from locales import tarifas
from locales.models import Local, Tarifa


class Command(BaseCommand):
    help = "Carga las tarifas de una carpeta con tarifas.csv y fuentes.csv. Se puede repetir sin duplicar."

    def add_arguments(self, parser):
        parser.add_argument("carpeta", nargs="?", default=tarifas.DATOS)
        parser.add_argument("--revisar", action="store_true", help="Comprueba los archivos sin guardar nada.")

    @transaction.atomic
    def handle(self, *args, carpeta, revisar, **options):
        try:
            datos = tarifas.leer(carpeta)
        except tarifas.ErrorTarifas as error:
            raise CommandError(str(error)) from error
        if revisar:
            self.stdout.write(f"{len(datos)} tarifas correctas. No se guardó nada.")
            return
        nuevas, cambiadas, movidos = tarifas.guardar(datos, Tarifa, Local)
        self.stdout.write(
            f"{nuevas} tarifas nuevas, {cambiadas} corregidas y {movidos} locales pasaron a la tarifa más reciente.")
