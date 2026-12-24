"""
Compara el consumo estimado de un local con el promedio real de su comuna.

La referencia es datos/consumo_comunal.csv: facturación de 2024 publicada por la CNE,
resumida por analisis/analizar.py.
"""
import csv
from dataclasses import dataclass
from functools import lru_cache

from .tarifas import DATOS, simple

ANIO = 2024
FUENTE = "https://energiaabierta.cl/categorias-estadistica/electricidad/"
PARECIDO = 10  # % de diferencia que no vale la pena destacar


@lru_cache(maxsize=1)
def _referencias():
    with open(DATOS / "consumo_comunal.csv", encoding="utf-8", newline="") as archivo:
        return {(simple(f["comuna"]), f["tarifa"]): f for f in csv.DictReader(archivo)}


@dataclass
class Comparacion:
    kwh: float
    promedio: int
    clientes: int
    regional: bool

    @property
    def porcentaje(self):
        return round((float(self.kwh) / self.promedio - 1) * 100)

    @property
    def resultado(self):
        p = self.porcentaje
        if abs(p) <= PARECIDO:
            return "Consumes parecido al promedio"
        if p >= 100:
            return f"Consumes {float(self.kwh) / self.promedio:.1f} veces el promedio".replace(".", ",")
        # 99,8 % menos se redondearía a "100 % menos", que no es cierto.
        return f"Consumes {min(abs(p), 99)} % {'más' if p > 0 else 'menos'} que el promedio"

    @property
    def barras(self):
        mayor = max(float(self.kwh), self.promedio)
        return [("Tu local, estimado", self.kwh, round(float(self.kwh) / mayor * 100), "propio"),
                ("Promedio", self.promedio, round(self.promedio / mayor * 100), "promedio")]


def grupo(local):
    """Código con que la CNE publica la tarifa: BT2 y BT3 se separan según la punta."""
    if local.opcion in ("BT2", "BT3"):
        return local.opcion + ("PP" if local.punta == "PRESENTE" else "PPP")
    return local.opcion


def comparar(local, kwh):
    """None si no hay consumo calculado o no hay una referencia adecuada."""
    referencia = _referencias().get((simple(local.comuna), grupo(local)))
    if not kwh or not referencia:
        return None
    return Comparacion(kwh, int(referencia["kwh_mes"]), int(referencia["clientes"]),
                       referencia["alcance"] == "REGION")
