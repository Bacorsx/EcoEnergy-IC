"""Convierte una semana de lecturas en las coordenadas de un gráfico SVG."""
from datetime import timedelta

ANCHO, ALTO = 1000, 200
DIAS = 7
DIA_SEMANA = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]


def _linea(pares):
    """Une horas seguidas y corta la línea donde faltan lecturas."""
    partes, anterior = [], None
    for x, hora, y in pares:
        partes.append(f"{'L' if anterior is not None and hora == anterior + 1 else 'M'}{x:.1f} {y:.1f}")
        anterior = hora
    return "".join(partes)


def semana(puntos, inicio, eventos):
    fin = inicio + timedelta(days=DIAS)
    visibles = [p for p in puntos if inicio <= p.fecha < fin]
    # La escala sale de todo el período para poder comparar una semana con otra.
    maximo = max([p.real for p in puntos] + [p.base or 0 for p in puntos] + [0.001]) * 1.05
    paso = ANCHO / (DIAS * 24)

    def hora(fecha):
        return int((fecha - inicio).total_seconds() // 3600)

    def y(valor):
        return ALTO - valor / maximo * ALTO

    tramos = []
    for e in eventos:
        desde, hasta = max(e.inicio, inicio), min(e.fin, fin)
        if desde < hasta:
            tramos.append({"x": round(hora(desde) * paso, 1),
                           "ancho": round((hasta - desde).total_seconds() / 3600 * paso, 1)})
    return {
        "real": _linea([((hora(p.fecha) + 0.5) * paso, hora(p.fecha), y(p.real)) for p in visibles]),
        "base": _linea([((hora(p.fecha) + 0.5) * paso, hora(p.fecha), y(p.base))
                        for p in visibles if p.base is not None]),
        "tramos": tramos,
        "maximo": maximo,
        "medio": maximo / 2,
        "dias": [f"{DIA_SEMANA[d.weekday()]} {d.day}" for d in
                 (inicio + timedelta(days=n) for n in range(DIAS))],
        "puntos": visibles,
        "datos": [[hora(p.fecha), round(p.real, 3), None if p.base is None else round(p.base, 3)]
                  for p in visibles],
    }
