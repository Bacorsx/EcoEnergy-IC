"""
Consumos SIMULADOS para mostrar la app y evaluar la detección.

No son datos reales: los perfiles, el ruido y las fallas los define este archivo.
"""
import random
from datetime import timedelta

ABRE, CIERRA = 8, 21

EQUIPOS = {
    "Visicooler de bebidas": {"categoria": "Refrigeración", "potencia_w": 260, "consumo_kwh_dia": "2.300",
                              "uso": "SIEMPRE", "tiene_motor": True},
    "Visicooler de lácteos": {"categoria": "Refrigeración", "potencia_w": 260, "consumo_kwh_dia": "2.300",
                              "uso": "SIEMPRE", "tiene_motor": True},
    "Horno de pan": {"categoria": "Cocina y hornos", "potencia_w": 4600, "uso": "PROPIO",
                     "horas_dia": 5, "dias_semana": 7, "factor_uso": 45},
    "Iluminación": {"categoria": "Iluminación", "potencia_w": 300, "uso": "HORARIO"},
}


def _normal(nombre, hora, azar):
    abierto = ABRE <= hora < CIERRA
    if nombre.startswith("Visicooler"):
        return max(0, 2.3 / 24 * (1.2 if abierto else 0.76) * azar.gauss(1, 0.08))
    if nombre == "Horno de pan":
        # A veces no se usa en alguna de sus horas habituales
        return 4.6 * 0.45 * azar.gauss(1, 0.08) if hora in (7, 8, 12, 17, 18) and azar.random() > 0.05 else 0
    return 0.3 * azar.gauss(1, 0.03) if abierto else 0.02


def generar(fin, dias=70, semilla=2026, intensidad=1):
    """
    Devuelve (lecturas, fallas).

    lecturas: {equipo: [(fecha, kwh), ...]}; termina en la medianoche de `fin`.
    fallas: conjunto de (equipo, fecha) alteradas a propósito en los últimos 28 días.
    intensidad: 1 es la falla completa; 0.25 deja solo un cuarto del cambio.
    """
    azar = random.Random(semilla)
    inicio = fin.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=dias)
    horas = [inicio + timedelta(hours=h) for h in range(dias * 24)]
    reciente = inicio + timedelta(days=dias - 28)

    def tramo(hora, largo):
        comienzo = reciente + timedelta(days=azar.randrange(1, 26), hours=hora)
        return [comienzo + timedelta(hours=h) for h in range(largo)]

    alteradas = {}
    for f in tramo(20, 11):  # horno encendido toda la noche
        alteradas["Horno de pan", f] = 4.6 * 0.30 * azar.gauss(1, 0.06)
    for f in tramo(21, 11):  # luces encendidas de noche
        alteradas["Iluminación", f] = 0.3 * azar.gauss(1, 0.03)
    puerta = tramo(20, 12)   # puerta mal cerrada tres noches seguidas
    for noche in range(3):
        for f in puerta:
            alteradas["Visicooler de lácteos", f + timedelta(days=noche)] = 0.26 * azar.gauss(0.95, 0.03)
    for f in tramo(10, 9):   # refrigerador apagado
        alteradas["Visicooler de bebidas", f] = 0.0

    lecturas, fallas = {}, set()
    for nombre in EQUIPOS:
        serie = []
        for f in horas:
            normal = _normal(nombre, f.hour, azar)
            kwh = normal + (alteradas.get((nombre, f), normal) - normal) * intensidad
            # Un cambio menor a 0,01 kWh en la hora no cuenta como falla
            if abs(kwh - normal) > 0.01:
                fallas.add((nombre, f))
            serie.append((f, round(kwh, 3)))
        lecturas[nombre] = serie
    return lecturas, fallas


def como_csv(lecturas):
    filas = ["fecha_hora,equipo,kwh"]
    for nombre, serie in lecturas.items():
        filas.extend(f"{f:%Y-%m-%d %H:%M},{nombre},{kwh}" for f, kwh in serie)
    return "\n".join(filas).encode()
