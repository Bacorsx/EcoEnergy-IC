"""
Tarifas oficiales por comuna: lectura de los archivos de `datos/`, carga y búsqueda.

- tarifas.csv: precios de cada pliego, con IVA (el cargo por servicio público es exento).
- fuentes.csv: vigencia y enlace oficial de cada distribuidora.
"""
import csv
import unicodedata
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

DATOS = Path(__file__).parent / "datos"
CLAVE = ("distribuidora", "comuna", "sector", "red", "codigo")
CARGOS = ("cargo_fijo", "energia", "transporte", "servicio_publico", "potencia_presente", "potencia_parcial")
CODIGOS = ("BT1", "BT2", "BT3")
NOTA = "No incluye el recargo del Fondo de Estabilización, que se suma sobre 350 kWh al mes."
NOTA_BT1 = (" Usa el tramo residencial de mayor consumo y no suma el cargo adicional de invierno.")

# Leyes 19.606 y 18.392, según el pliego de Edelmag.
EXENTAS_IVA = {("EDELMAG", "Porvenir"), ("EDELMAG", "Cabo de Hornos")}


class ErrorTarifas(ValueError):
    pass


def simple(texto):
    """Compara nombres sin importar tildes, mayúsculas ni espacios de más."""
    sin_tildes = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return " ".join(sin_tildes.lower().split())


def _filas(ruta):
    with open(ruta, encoding="utf-8-sig", newline="") as archivo:
        return list(csv.DictReader(archivo))


def leer(carpeta=DATOS):
    """Devuelve los datos listos para guardar. Si algo no cuadra, no se carga nada."""
    from .models import DISTRIBUIDORAS, Tarifa

    carpeta = Path(carpeta)
    empresas, redes = dict(DISTRIBUIDORAS), dict(Tarifa.REDES)
    try:
        fuentes = {f["distribuidora"]: (date.fromisoformat(f["vigente_desde"]), f["fuente_url"])
                   for f in _filas(carpeta / "fuentes.csv")}
        filas = _filas(carpeta / "tarifas.csv")
    except (OSError, KeyError, TypeError, ValueError) as error:
        raise ErrorTarifas(f"No se pudieron leer los archivos: {error}") from error

    datos, vistas = [], set()
    for numero, fila in enumerate(filas, start=2):
        try:
            clave = tuple(fila[c].strip() for c in CLAVE)
            cargos = {c: Decimal(fila[c]) for c in CARGOS}
        except (KeyError, AttributeError, TypeError, InvalidOperation) as error:
            raise ErrorTarifas(f"Línea {numero}: falta un dato o un número no es válido.") from error
        distribuidora, comuna, _, red, codigo = clave
        if distribuidora not in empresas or red not in redes or codigo not in CODIGOS or not comuna:
            raise ErrorTarifas(f"Línea {numero}: distribuidora, comuna, red o código desconocido.")
        if distribuidora not in fuentes:
            raise ErrorTarifas(f"Línea {numero}: falta la fuente de {distribuidora}.")
        if clave in vistas:
            raise ErrorTarifas(f"Línea {numero}: tarifa repetida.")
        # is_finite descarta NaN e infinito, que Decimal acepta como texto.
        if not all(v.is_finite() and v >= 0 for v in cargos.values()) or not cargos["energia"]:
            raise ErrorTarifas(f"Línea {numero}: hay un cargo que no puede ser correcto.")
        if cargos["potencia_parcial"] > cargos["potencia_presente"]:
            raise ErrorTarifas(f"Línea {numero}: la potencia parcial supera a la presente en punta.")
        vistas.add(clave)
        vigente_desde, url = fuentes[distribuidora]
        datos.append({
            **dict(zip(CLAVE, clave)), **cargos, "vigente_desde": vigente_desde, "fuente_url": url,
            "nota": NOTA + (NOTA_BT1 if codigo == "BT1" else ""),
        })
    return datos


def guardar(datos, Tarifa, Local):
    """
    Agrega las tarifas nuevas y corrige las que ya existen con la misma vigencia.

    Recibe los modelos para servir también dentro de una migración. Devuelve
    cuántas tarifas creó, cuántas actualizó y cuántos locales pasaron a la nueva.
    """
    campos = [*CARGOS, "fuente_url", "nota"]
    completa = (*CLAVE, "vigente_desde")
    fechas = {d["vigente_desde"] for d in datos}
    actuales = {tuple(getattr(t, c) for c in completa): t for t in Tarifa.objects.filter(vigente_desde__in=fechas)}
    nuevas, cambiadas = [], []
    for d in datos:
        tarifa = actuales.get(tuple(d[c] for c in completa))
        if tarifa is None:
            nuevas.append(Tarifa(**d))
        elif any(getattr(tarifa, c) != d[c] for c in campos):
            for c in campos:
                setattr(tarifa, c, d[c])
            cambiadas.append(tarifa)
    Tarifa.objects.bulk_create(nuevas, batch_size=500)
    Tarifa.objects.bulk_update(cambiadas, campos, batch_size=100)

    movidos = 0
    for local in Local.objects.filter(tarifa__isnull=False).select_related("tarifa"):
        ultima = Tarifa.objects.filter(
            **{c: getattr(local.tarifa, c) for c in CLAVE}, estado="ACTIVO", vigente_desde__lte=date.today(),
        ).order_by("-vigente_desde").first()
        if ultima and ultima.vigente_desde > local.tarifa.vigente_desde:
            local.tarifa = ultima
            local.save(update_fields=["tarifa"])
            movidos += 1
    return len(nuevas), len(cambiadas), movidos


def comunas():
    from .models import Tarifa

    con_tarifa = Tarifa.objects.vigentes().exclude(comuna="").order_by().values_list("comuna", flat=True).distinct()
    return sorted(con_tarifa, key=simple)


def nombre_oficial(texto):
    """“nunoa” se guarda como “Ñuñoa”. Una comuna que no conocemos queda como se escribió."""
    return {simple(c): c for c in comunas()}.get(simple(texto), " ".join(texto.split()))


def empresas_en(tarifas):
    """Distribuidoras de una lista de tarifas: [(código, nombre)]."""
    from .models import DISTRIBUIDORAS

    presentes = {t.distribuidora for t in tarifas}
    return [(codigo, nombre) for codigo, nombre in DISTRIBUIDORAS if codigo in presentes]
