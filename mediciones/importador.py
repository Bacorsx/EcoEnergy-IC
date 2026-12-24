"""
Entrada única de lecturas.

Hoy la usa el archivo CSV. Un medidor conectado llegaría a `guardar` con el mismo
formato: equipo, inicio de la hora y kWh consumidos en esa hora.
"""
import csv
import io
import math
from collections import namedtuple
from datetime import datetime

from django.db import IntegrityError, transaction
from django.utils import timezone

from dispositivos.models import Measurement, ProductAlert
from dispositivos.services import generate_alert_events_for_measurement

from .models import Importacion

MAX_BYTES = 2 * 1024 * 1024
MAX_FILAS = 20_000
MAX_ERRORES = 20
COLUMNAS = ["fecha_hora", "equipo", "kwh"]
FORMATOS = [
    "%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M", "%Y-%m-%dT%H:%M:%S",
    "%d-%m-%Y %H:%M", "%d/%m/%Y %H:%M", "%d-%m-%Y %H:%M:%S", "%d/%m/%Y %H:%M:%S",
]

Lectura = namedtuple("Lectura", "fila equipo fecha kwh")


class ErrorDeImportacion(Exception):
    """El archivo no se guardó. `errores` explica por qué, en palabras del dueño."""

    def __init__(self, errores):
        self.errores = errores
        super().__init__("; ".join(errores))


def _texto(contenido):
    if len(contenido) > MAX_BYTES:
        raise ErrorDeImportacion(["El archivo supera 2 MB. Divídelo por meses."])
    for codificacion in ("utf-8-sig", "cp1252"):  # cp1252: el CSV que guarda Excel en Windows
        try:
            texto = contenido.decode(codificacion)
        except UnicodeDecodeError:
            continue
        if "\x00" not in texto:
            return texto
    raise ErrorDeImportacion(["No se pudo leer. Guárdalo como CSV desde tu planilla."])


def _fecha(valor):
    for formato in FORMATOS:
        try:
            return datetime.strptime(valor, formato)
        except ValueError:
            continue
    raise ValueError(f"no entiendo la fecha “{valor[:30]}”. Usa 2026-12-01 08:00.")


def _kwh(valor):
    limpio = valor.replace(".", "").replace(",", ".") if "," in valor else valor
    try:
        numero = float(limpio)
    except ValueError:
        numero = math.nan
    if not math.isfinite(numero):
        raise ValueError(f"“{valor[:30]}” no es un número de kWh.")
    if numero < 0:
        raise ValueError("el consumo no puede ser negativo.")
    return numero


def leer_csv(contenido, local):
    """Convierte el archivo en lecturas. Reúne los errores para corregirlos de una vez."""
    texto = _texto(contenido)
    primera = texto.split("\n", 1)[0]
    lector = csv.reader(io.StringIO(texto), delimiter=";" if ";" in primera else ",")
    try:
        cabecera = [c.strip().lower() for c in next(lector, [])]
        if cabecera != COLUMNAS:
            raise ErrorDeImportacion([f"La primera fila debe ser: {', '.join(COLUMNAS)}."])

        equipos, repetidos = {}, set()
        for equipo in local.equipos.all():
            nombre = equipo.name.strip().casefold()
            if nombre in equipos:
                repetidos.add(nombre)
            equipos[nombre] = equipo

        lecturas, errores, vistas = [], [], {}
        limite = timezone.now()
        for columnas in lector:
            fila = lector.line_num
            if not any(c.strip() for c in columnas):
                continue
            if len(lecturas) >= MAX_FILAS:
                errores.append(f"El archivo supera {MAX_FILAS} filas. Divídelo por meses.")
                break
            try:
                if len(columnas) != 3:
                    raise ValueError("debe tener tres columnas.")
                fecha_txt, nombre, kwh_txt = (c.strip() for c in columnas)
                fecha, kwh = _fecha(fecha_txt), _kwh(kwh_txt)
                equipo = equipos.get(nombre.casefold())
                if equipo is None:
                    raise ValueError(f"no existe el equipo “{nombre[:60]}” en {local.nombre}.")
                if nombre.casefold() in repetidos:
                    raise ValueError(f"hay más de un equipo llamado “{nombre[:60]}”. Cámbiales el nombre.")
                if fecha.minute or fecha.second:
                    raise ValueError("cada lectura debe empezar en una hora exacta, como 08:00.")
                if fecha > limite:
                    raise ValueError("la fecha está en el futuro.")
                if (equipo.pk, fecha) in vistas:
                    raise ValueError(f"repite el equipo y la hora de la fila {vistas[equipo.pk, fecha]}.")
            except ValueError as error:
                errores.append(f"Fila {fila}: {error}")
                if len(errores) >= MAX_ERRORES:
                    errores.append("Hay más errores. Corrige estos y vuelve a subirlo.")
                    break
                continue
            vistas[equipo.pk, fecha] = fila
            lecturas.append(Lectura(fila, equipo, fecha, kwh))
    except csv.Error:
        raise ErrorDeImportacion(["El archivo no tiene un formato CSV válido."]) from None

    if errores:
        raise ErrorDeImportacion(errores)
    if not lecturas:
        raise ErrorDeImportacion(["El archivo no tiene lecturas."])
    return lecturas


def _avisos(lecturas):
    """Consumos imposibles para la potencia registrada: suelen ser Wh en vez de kWh."""
    exceso = {}
    for x in lecturas:
        if x.equipo.potencia_w and x.kwh > x.equipo.potencia_w * x.equipo.cantidad / 1000 * 1.2:
            exceso[x.equipo.name] = exceso.get(x.equipo.name, 0) + 1
    return [
        f"{nombre}: {n} lecturas superan lo que permite su potencia. Revisa si están en Wh "
        "o si la potencia está mal ingresada."
        for nombre, n in exceso.items()
    ]


def guardar(lecturas, local, usuario, archivo, simulada=False):
    """Guarda todas las lecturas o ninguna. Las que ya existían iguales no se duplican."""
    fechas = [x.fecha for x in lecturas]
    try:
        with transaction.atomic():
            existentes = {
                (producto, fecha): valor
                for producto, fecha, valor in Measurement.objects.filter(
                    product__in={x.equipo.pk for x in lecturas}, importacion__isnull=False,
                    measured_at__range=(min(fechas), max(fechas)),
                ).values_list("product_id", "measured_at", "value")
            }
            nuevas, errores = [], []
            for x in lecturas:
                anterior = existentes.get((x.equipo.pk, x.fecha))
                if anterior is None:
                    nuevas.append(x)
                elif not math.isclose(anterior, x.kwh, abs_tol=1e-6):
                    errores.append(
                        f"Fila {x.fila}: {x.equipo.name} ya tiene otro valor a esa hora. "
                        "Elimina la carga anterior si quieres reemplazarla."
                    )
            if errores:
                raise ErrorDeImportacion(errores[:MAX_ERRORES])

            importacion = Importacion.objects.create(
                local=local, usuario=usuario, archivo=archivo[:200], simulada=simulada,
                nuevas=len(nuevas), repetidas=len(lecturas) - len(nuevas),
            )
            mediciones = Measurement.objects.bulk_create(
                [Measurement(product=x.equipo, value=x.kwh, unit="kWh", measured_at=x.fecha,
                             importacion=importacion) for x in nuevas],
                batch_size=1000,
            )
            # bulk_create no dispara señales, así que las reglas de rango se evalúan aquí.
            con_reglas = set(ProductAlert.objects.filter(
                product__in={x.equipo.pk for x in nuevas}, estado="ACTIVO"
            ).values_list("product_id", flat=True))
            for medicion in mediciones:
                if medicion.product_id in con_reglas:
                    generate_alert_events_for_measurement(medicion)
    except IntegrityError:
        # Otra carga guardó las mismas horas al mismo tiempo.
        raise ErrorDeImportacion(["Otra carga guardó estas lecturas recién. Vuelve a intentarlo."]) from None
    return importacion, _avisos(lecturas)
