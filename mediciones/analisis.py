"""
Línea base y consumos fuera de lo habitual.

Para cada hora se mira el consumo del mismo equipo, a la misma hora, en días ANTERIORES
con el mismo horario del local. La referencia es la mediana, y la variación normal se
mide con la desviación absoluta mediana (MAD): ambas resisten algunos días raros.

Un aviso exige dos horas seguidas fuera de rango. Indica algo que conviene revisar,
no confirma una falla.
"""
from collections import defaultdict, deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from statistics import median

from django.db.models import Count, Max, Sum

from dispositivos.models import Measurement
from locales.costos import kwh_mes
from locales.punta import DIAS_FRECUENTE, LIMITE_HORA, LIMITE_MEDIA

HISTORIA = 20         # días parecidos que forman la referencia
MINIMO_HISTORIA = 5   # con menos no se opina
DESVIACIONES = 3
CAMBIO_MINIMO = 0.25  # al menos 25 % sobre o bajo lo habitual
KWH_MINIMO = 0.03     # ignora diferencias muy pequeñas
HORAS_SEGUIDAS = 2
DIAS_ANALISIS = 28    # cuatro semanas completas
DIAS_CARGA = 180
COBERTURA_MINIMA = 80  # % de horas con dato para proyectar un mes
HORA = timedelta(hours=1)


@dataclass
class Punto:
    fecha: datetime
    real: float
    base: float | None = None
    tipo: str = ""  # "ALTO", "BAJO" o vacío


@dataclass
class Evento:
    equipo: object
    tipo: str
    inicio: datetime
    horas: int
    diferencia: float  # kWh sobre (o bajo) lo habitual
    costo: Decimal | None = None

    @property
    def fin(self):
        return self.inicio + self.horas * HORA


def tipo_de_dia(local):
    """Agrupa los días por horario: un domingo cerrado no se compara con un lunes abierto."""
    horarios = {h.dia: (h.abre, h.cierra) for h in local.horarios.all()}
    if not horarios:
        return lambda fecha: fecha.weekday() >= 5
    return lambda fecha: horarios.get(fecha.weekday())


def referencia(historia):
    """Devuelve (consumo habitual, diferencia tolerada) o None si falta historia."""
    if len(historia) < MINIMO_HISTORIA:
        return None
    centro = median(historia)
    # 1,4826 convierte la MAD en una desviación estándar comparable
    mad = median(abs(x - centro) for x in historia) * 1.4826
    return centro, max(DESVIACIONES * mad, CAMBIO_MINIMO * centro, KWH_MINIMO)


def evaluar(lecturas, clase_dia, desde):
    """`lecturas`: lista de (fecha, kWh) ordenada. Devuelve los puntos a partir de `desde`."""
    historia = defaultdict(lambda: deque(maxlen=HISTORIA))
    puntos = []
    for fecha, kwh in lecturas:
        anteriores = historia[clase_dia(fecha), fecha.hour]
        if fecha >= desde:
            punto = Punto(fecha, kwh)
            ref = referencia(anteriores)
            if ref:
                punto.base, tolerancia = ref
                if kwh > punto.base + tolerancia:
                    punto.tipo = "ALTO"
                elif kwh < punto.base - tolerancia:
                    punto.tipo = "BAJO"
            puntos.append(punto)
        # Se agrega después de evaluar: una hora nunca se compara consigo misma.
        anteriores.append(kwh)
    return puntos


def agrupar(puntos, equipo=None, precio_kwh=None):
    """Une horas seguidas del mismo tipo. Descarta las aisladas."""
    grupos, actual = [], []
    for p in puntos:
        if actual and (p.tipo != actual[-1].tipo or p.fecha - actual[-1].fecha != HORA):
            grupos.append(actual)
            actual = []
        if p.tipo:
            actual.append(p)
    grupos.append(actual)

    eventos = []
    for g in grupos:
        if len(g) >= HORAS_SEGUIDAS:
            diferencia = sum(p.real - p.base for p in g)
            costo = Decimal(str(diferencia)) * precio_kwh if precio_kwh and g[0].tipo == "ALTO" else None
            eventos.append(Evento(equipo, g[0].tipo, g[0].fecha, len(g), diferencia, costo))
    return eventos


@dataclass
class Comparacion:
    equipo: object
    cobertura: int
    medido: Decimal | None = None    # kWh en un mes de 30 días
    estimado: Decimal | None = None
    diferencia: int | None = None    # % del medido sobre el estimado


@dataclass
class Analisis:
    desde: datetime | None = None
    hasta: datetime | None = None
    simulado: bool = False
    puntos: dict = field(default_factory=dict)   # id de equipo -> puntos
    eventos: list = field(default_factory=list)
    comparacion: list = field(default_factory=list)
    sin_referencia: list = field(default_factory=list)
    extra_kwh: float = 0
    extra_costo: Decimal | None = None


def _lecturas(local):
    return Measurement.objects.filter(
        product__local=local, product__deleted_at__isnull=True, importacion__isnull=False
    )


def comparar(local, equipos, desde):
    """Contrasta la estimación por ficha con cuatro semanas medidas. La suma la hace la base."""
    horas_periodo = DIAS_ANALISIS * 24
    medidas = {
        m["product_id"]: m
        for m in _lecturas(local).filter(measured_at__gte=desde).order_by()
        .values("product_id").annotate(kwh=Sum("value"), horas=Count("id"))
    }
    filas = []
    for equipo in equipos:
        m = medidas.get(equipo.pk)
        fila = Comparacion(equipo, int(m["horas"] * 100 / horas_periodo) if m else 0)
        fila.estimado = kwh_mes(equipo, local)
        if m and fila.cobertura >= COBERTURA_MINIMA:
            fila.medido = Decimal(str(m["kwh"])) / m["horas"] * 24 * 30
            if fila.estimado:
                fila.diferencia = round((fila.medido / fila.estimado - 1) * 100)
        filas.append(fila)
    return filas


def demanda_en_horario(local, desde_hora, hasta_hora):
    """
    Aplica la regla legal de clasificación a las últimas cuatro semanas medidas.

    Suma los equipos hora por hora y usa solo las horas en que todos tienen lectura.
    Fuera de temporada es un anticipo: la norma mira las horas de punta.
    """
    equipos = local.equipos.count()
    ultima = _lecturas(local).aggregate(x=Max("measured_at"))["x"]
    if ultima is None or not equipos or not local.kw_contratados:
        return None
    horas = list(
        _lecturas(local)
        .filter(measured_at__gt=ultima - timedelta(days=DIAS_ANALISIS),
                measured_at__hour__gte=desde_hora, measured_at__hour__lt=hasta_hora)
        .order_by().values("measured_at").annotate(kwh=Sum("value"), n=Count("product", distinct=True))
        .filter(n=equipos)
    )
    esperadas = DIAS_ANALISIS * (hasta_hora - desde_hora)
    if len(horas) * 100 < esperadas * COBERTURA_MINIMA:
        return None
    # En una hora, los kWh consumidos equivalen a los kW medios.
    media = Decimal(str(sum(h["kwh"] for h in horas) / len(horas)))
    limite = float(local.kw_contratados * LIMITE_HORA)
    dias = {h["measured_at"].date() for h in horas
            if h["kwh"] > limite and h["measured_at"].weekday() < 5}
    cociente = media / local.kw_contratados
    return {
        "media": media, "porcentaje": round(cociente * 100), "dias_altos": len(dias),
        "resultado": "PRESENTE" if cociente >= LIMITE_MEDIA or len(dias) >= DIAS_FRECUENTE else "PARCIAL",
        "simulado": _lecturas(local).filter(importacion__simulada=True).exists(), "hasta": ultima,
    }


def analizar(local):
    ultima = _lecturas(local).aggregate(x=Max("measured_at"))["x"]
    if ultima is None:
        return Analisis()
    desde = ultima + HORA - timedelta(days=DIAS_ANALISIS)
    resultado = Analisis(desde=desde, hasta=ultima + HORA)
    resultado.simulado = _lecturas(local).filter(importacion__simulada=True).exists()

    equipos = list(local.equipos.all())
    series = defaultdict(list)
    for producto, fecha, valor in (
        _lecturas(local).filter(measured_at__gte=ultima - timedelta(days=DIAS_CARGA))
        .order_by("measured_at").values_list("product_id", "measured_at", "value")
    ):
        series[producto].append((fecha, valor))

    precio = local.precio_kwh
    clase_dia = tipo_de_dia(local)
    for equipo in equipos:
        puntos = evaluar(series.get(equipo.pk, []), clase_dia, desde)
        if not puntos:
            continue
        resultado.puntos[equipo.pk] = puntos
        if all(p.base is None for p in puntos):
            resultado.sin_referencia.append(equipo)
        resultado.eventos.extend(agrupar(puntos, equipo, precio))

    altos = [e for e in resultado.eventos if e.tipo == "ALTO"]
    resultado.eventos.sort(key=lambda e: abs(e.diferencia), reverse=True)
    resultado.extra_kwh = sum(e.diferencia for e in altos)
    resultado.extra_costo = Decimal(str(resultado.extra_kwh)) * precio if precio else None
    resultado.comparacion = comparar(local, equipos, desde)
    return resultado
