"""
Analiza la facturación eléctrica real de Chile (CNE, 2015 a 2024).

    python analisis/analizar.py            usa analisis/datos/facturacion.csv
    python analisis/analizar.py otro.csv

Crea una base SQLite en memoria, ejecuta consultas.sql y prueba, con consumos reales,
la misma función que usa la app para decidir qué está fuera de lo habitual.
"""
import csv
import os
import re
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path
from statistics import mean, median, stdev

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "monitoreo.settings")

import django  # noqa: E402

django.setup()

from locales.tarifas import DATOS as TARIFAS  # noqa: E402
from mediciones.analisis import referencia  # noqa: E402

COLUMNAS = ["anio", "mes", "region", "comuna", "tipo_clientes", "tarifa", "clientes_facturados",
            "e1_kwh", "e2_kwh", "energia_kwh"]
CAMBIOS = [0.5, 0.7, 1.3, 1.5, 2]
# La CNE escribe estas comunas de otra forma.
NOMBRES = {"Aisén": "Aysén", "Calera": "La Calera", "Coihaique": "Coyhaique", "Paiguano": "Paihuano"}
VENTANA = 12           # meses anteriores que forman la referencia
AVISOS_IGUALADOS = 5   # % de avisos con que se comparan los métodos


def cargar(ruta):
    def numero(texto):
        return float(texto.replace(",", ".")) if texto else None

    base = sqlite3.connect(":memory:")
    base.row_factory = sqlite3.Row
    base.execute("CREATE TABLE facturacion (anio INT, mes INT, region, comuna, tipo, tarifa, clientes REAL, kwh REAL)")
    with open(ruta, encoding="utf-8-sig", newline="") as archivo:
        lector = csv.reader(archivo, delimiter=";")
        if next(lector) != COLUMNAS:
            raise SystemExit("El archivo no tiene las columnas esperadas de la CNE.")
        base.executemany("INSERT INTO facturacion VALUES (?,?,?,?,?,?,?,?)", (
            (int(f[0]), int(f[1]), f[2], f[3], f[4], f[5].upper(), numero(f[6]), numero(f[9])) for f in lector))
    # Una comuna con dos distribuidoras trae dos filas por tarifa: se suman.
    base.execute("""CREATE TABLE consumo AS
        SELECT anio, mes, region, comuna, tipo, tarifa, SUM(clientes) AS clientes, SUM(kwh) AS kwh
        FROM facturacion WHERE clientes > 0 AND kwh >= 0
        GROUP BY anio, mes, region, comuna, tipo, tarifa""")
    return base


def consultas():
    texto = (AQUI / "consultas.sql").read_text(encoding="utf-8")
    partes = re.split(r"^-- nombre: (\w+)\n", texto, flags=re.M)[1:]
    return dict(zip(partes[::2], partes[1::2]))


def guardar(nombre, filas, carpeta=AQUI / "resultados"):
    with open(carpeta / f"{nombre}.csv", "w", encoding="utf-8", newline="") as archivo:
        escritor = csv.DictWriter(archivo, filas[0].keys(), lineterminator="\n")
        escritor.writeheader()
        escritor.writerows(filas)


def mostrar(titulo, filas):
    print(f"\n{titulo}")
    for f in filas:
        print("  " + "  ".join(f"{k}={v}" for k, v in f.items()))


# --- Detección ------------------------------------------------------------------------------
# Cada método devuelve (valor habitual, diferencia tolerada). Avisa si se supera la tolerancia.

def _promedio(historia):
    return mean(historia), 3 * stdev(historia)


METODOS = {
    "App: mediana y MAD": referencia,
    "Promedio ± 3 desviaciones": _promedio,
    "Mismo mes del año anterior ± 25 %": lambda h: (h[0], 0.25 * h[0]),
    "Mes anterior ± 25 %": lambda h: (h[-1], 0.25 * h[-1]),
}


def casos(series):
    """(historia de 12 meses seguidos, valor del mes siguiente) para cada comuna y tarifa."""
    for serie in series.values():
        for mes, valor in serie.items():
            historia = [serie.get(mes - i) for i in range(VENTANA, 0, -1)]
            if None not in historia:
                yield historia, valor


def evaluar(lista):
    """
    Con los datos reales mide cuántos meses avisaría cada método. Luego cambia solo el
    último mes (por ejemplo, ×1,5) y mide cuántos de esos cambios nota.
    """
    filas = []
    for nombre, metodo in METODOS.items():
        refs = [(valor, *metodo(historia)) for historia, valor in lista]
        # 1 es justo el límite del método; más de 1, aviso.
        def puntaje(factor):
            return [abs(v * factor - centro) / tolerancia if tolerancia else 0 for v, centro, tolerancia in refs]

        real = puntaje(1)
        corte = sorted(real)[int(len(real) * (1 - AVISOS_IGUALADOS / 100))]
        fila = {"metodo": nombre, "error_mediano_pct": round(100 * median(abs(v - c) / v for v, c, _ in refs), 1),
                "avisos_en_datos_reales_pct": _pct(real, 1)}
        for factor in CAMBIOS:
            cambiado = puntaje(factor)
            fila[f"nota_x{factor}_pct"] = _pct(cambiado, 1)
            fila[f"nota_x{factor}_igualado_pct"] = _pct(cambiado, corte)
        filas.append(fila)
    return filas


def _pct(valores, corte):
    return round(100 * sum(v > corte for v in valores) / len(valores), 1)


def diferencia_punta():
    """Cuánto más cuesta cada kW si el cliente está "presente", con las tarifas cargadas en la app."""
    with open(TARIFAS / "tarifas.csv", encoding="utf-8", newline="") as archivo:
        filas = [f for f in csv.DictReader(archivo) if f["codigo"] == "BT2" and f["red"] in ("AEREA", "UNICA")]
    extra = sorted(float(f["potencia_presente"]) - float(f["potencia_parcial"]) for f in filas)
    n = len(extra)
    return [{"tarifas": n, "cuartil_1": round(extra[n // 4]), "mediana": round(median(extra)),
             "cuartil_3": round(extra[3 * n // 4])}]


# --- Gráficos -------------------------------------------------------------------------------

VERDE, NARANJA, TEXTO, GRIS = "#0b6e4f", "#b45309", "#1f2937", "#5b6470"


def _svg(nombre, ancho, alto, titulo, cuerpo):
    (AQUI / "graficos" / f"{nombre}.svg").write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {ancho} {alto}" role="img" '
        f'font-family="Segoe UI, Arial, sans-serif" font-size="13" fill="{TEXTO}"><title>{titulo}</title>'
        f'<rect width="{ancho}" height="{alto}" fill="#fff"/>'
        f'<text x="16" y="28" font-size="17" font-weight="600">{titulo}</text>{cuerpo}</svg>\n',
        encoding="utf-8", newline="\n")


def _miles(n):
    return f"{n:,.0f}".replace(",", ".")


def grafico_regiones(filas):
    cuerpo = f'<text x="16" y="48" fill="{GRIS}">Clientes BT2 clasificados "presente en punta", promedio 2024</text>'
    for i, f in enumerate(filas):
        y = 66 + i * 25
        nombre = re.sub(r"^Región (de la |del |de )?", "", f["region"], flags=re.I)
        nombre = {"Libertador Gral. Bernardo O’Higgins": "O’Higgins", "Aisén del Gral.Carlos Ibáñez del Campo": "Aysén",
                  "Magallanes y de la Antártica Chilena": "Magallanes"}.get(nombre, nombre)
        largo = f["presente_pct"] * 3.6
        cuerpo += (f'<text x="186" y="{y + 13}" text-anchor="end">{nombre}</text>'
                   f'<rect x="194" y="{y}" width="{largo:.1f}" height="17" rx="3" fill="{VERDE}"/>'
                   f'<text x="{200 + largo:.1f}" y="{y + 13}">{str(f["presente_pct"]).replace(".", ",")} %'
                   f'<tspan fill="{GRIS}"> de {_miles(f["clientes"])}</tspan></text>')
    _svg("punta_por_region", 700, 80 + len(filas) * 25, "En todas las regiones predomina la clasificación más cara", cuerpo)


def grafico_ejemplo(serie):
    meses = [m for m in sorted(serie) if m >= 2023 * 12]
    puntos = []
    for m in meses:
        historia = [serie[m - i] for i in range(VENTANA, 0, -1) if m - i in serie]
        puntos.append((serie[m], *referencia(historia)))
    x = lambda i: 60 + i * 26  # noqa: E731
    y = lambda v: 290 - min(max(v, 0), 2000) / 2000 * 220  # noqa: E731
    cuerpo = f'<text x="16" y="48" fill="{GRIS}">Santiago, BT2 presente en punta: kWh al mes por cliente</text>'
    for v in (0, 500, 1000, 1500, 2000):
        cuerpo += (f'<line x1="60" x2="666" y1="{y(v)}" y2="{y(v)}" stroke="#e5e7eb"/>'
                   f'<text x="52" y="{y(v) + 4}" text-anchor="end" fill="{GRIS}">{_miles(v)}</text>')
    arriba = [f"{x(i)},{y(c + t):.1f}" for i, (_, c, t) in enumerate(puntos)]
    abajo = [f"{x(i)},{y(c - t):.1f}" for i, (_, c, t) in enumerate(puntos)]
    cuerpo += f'<polygon points="{" ".join(arriba + abajo[::-1])}" fill="{VERDE}" opacity=".14"/>'
    cuerpo += (f'<polyline points="{" ".join(f"{x(i)},{y(v):.1f}" for i, (v, _, _) in enumerate(puntos))}" '
               f'fill="none" stroke="{VERDE}" stroke-width="2"/>')
    for i, (v, c, t) in enumerate(puntos):
        if abs(v - c) > t:
            cuerpo += f'<circle cx="{x(i)}" cy="{y(v):.1f}" r="5" fill="{NARANJA}" stroke="#fff" stroke-width="2"/>'
        if i % 6 == 0:
            cuerpo += (f'<text x="{x(i)}" y="312" text-anchor="middle" fill="{GRIS}">'
                       f'{(meses[i] - 1) % 12 + 1:02d}-{(meses[i] - 1) // 12}</text>')
    cuerpo += (f'<rect x="60" y="330" width="16" height="12" fill="{VERDE}" opacity=".14"/>'
               f'<text x="82" y="341">Rango habitual</text>'
               f'<circle cx="208" cy="336" r="5" fill="{NARANJA}"/><text x="220" y="341">Mes que la app avisaría</text>')
    _svg("ejemplo_santiago", 700, 358, "Qué meses avisaría el método en un caso real", cuerpo)


def main(ruta):
    if not Path(ruta).exists():
        raise SystemExit(f"Falta {ruta}. En analisis/README.md se explica cómo descargarlo.")
    base = cargar(ruta)
    resultados = {n: [dict(f) for f in base.execute(sql)] for n, sql in consultas().items()}

    referencia_app = [{**f, "comuna": NOMBRES.get(f["comuna"], f["comuna"])}
                      for f in resultados.pop("consumo_comunal")]
    guardar("consumo_comunal", referencia_app, TARIFAS)
    print(f"Referencia de la app: {len(referencia_app)} filas en locales/datos/consumo_comunal.csv")

    series = defaultdict(dict)
    for f in resultados.pop("series"):
        # Un número por mes: así "el mes anterior" es siempre restar uno.
        series[f["comuna"], f["tarifa"]][f["anio"] * 12 + f["mes"]] = f["kwh_cliente"]
    lista = list(casos(series))
    resultados["deteccion"] = evaluar(lista)
    resultados["diferencia_punta"] = diferencia_punta()

    for nombre, filas in resultados.items():
        guardar(nombre, filas)
        mostrar(nombre, filas)
    print(f"\n{len(lista)} meses evaluados en {len(series)} series de comuna y tarifa")
    grafico_regiones(resultados["punta_por_region"])
    grafico_ejemplo(series["Santiago", "BT2PP"])


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else AQUI / "datos" / "facturacion.csv")
