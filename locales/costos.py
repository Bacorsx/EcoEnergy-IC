"""
Costo eléctrico estimado de un local.

Es una estimación por ficha técnica y horas de uso, no una medición:
    kWh al mes = kW x factor de uso x horas al mes x cantidad
    costo      = kWh x precio por kWh + cargo fijo + kW contratados x precio de potencia
"""
from dataclasses import dataclass, field
from decimal import Decimal

DIAS_MES = Decimal(30)
DIAS_SEMANA = Decimal(7)


@dataclass
class CostoEquipo:
    equipo: object
    kwh: Decimal | None  # None: falta un dato para calcular
    costo: Decimal | None = None
    porcentaje: int = 0


@dataclass
class CostoLocal:
    local: object
    equipos: list = field(default_factory=list)
    sin_datos: list = field(default_factory=list)
    kwh: Decimal = Decimal(0)
    energia: Decimal | None = None
    fijo: Decimal | None = None
    potencia: Decimal | None = None
    total: Decimal | None = None


def horas_mes(equipo, local):
    """Horas de funcionamiento en un mes de 30 días."""
    if equipo.uso == "SIEMPRE":
        return 24 * DIAS_MES
    if equipo.uso == "PROPIO":
        if equipo.horas_dia is None or equipo.dias_semana is None:
            return None
        return equipo.horas_dia * equipo.dias_semana * DIAS_MES / DIAS_SEMANA
    semana = local.horas_semana
    return semana * DIAS_MES / DIAS_SEMANA if semana else None


def dias_mes(equipo, local):
    if equipo.uso == "SIEMPRE":
        return DIAS_MES
    dias = equipo.dias_semana if equipo.uso == "PROPIO" else len(local.horarios.all())
    return dias * DIAS_MES / DIAS_SEMANA if dias else None


def kwh_mes(equipo, local):
    # El consumo diario de la ficha es más confiable que potencia x horas:
    # ya considera, por ejemplo, que un refrigerador se enciende y se apaga.
    if equipo.consumo_kwh_dia is not None:
        dias = dias_mes(equipo, local)
        return None if dias is None else equipo.consumo_kwh_dia * dias * equipo.cantidad
    horas = horas_mes(equipo, local)
    if equipo.potencia_w is None or horas is None:
        return None
    return Decimal(equipo.potencia_w) / 1000 * equipo.factor_uso / 100 * horas * equipo.cantidad


def calcular(local):
    resultado = CostoLocal(local=local)
    tarifa = local.tarifa
    for equipo in local.equipos.select_related("category", "device"):
        kwh = kwh_mes(equipo, local)
        if kwh is None:
            resultado.sin_datos.append(equipo)
            continue
        resultado.kwh += kwh
        resultado.equipos.append(
            CostoEquipo(equipo, kwh, kwh * tarifa.precio_kwh if tarifa else None)
        )

    resultado.equipos.sort(key=lambda e: e.kwh, reverse=True)
    if resultado.kwh:
        for e in resultado.equipos:
            e.porcentaje = round(e.kwh / resultado.kwh * 100)

    if tarifa:
        precio_kw = tarifa.potencia_presente if local.punta == "PRESENTE" else tarifa.potencia_parcial
        resultado.energia = resultado.kwh * tarifa.precio_kwh
        resultado.fijo = tarifa.cargo_fijo
        # Sin los kW contratados el total queda incompleto y la pantalla lo avisa.
        resultado.potencia = local.kw_contratados * precio_kw if local.kw_contratados else None
        resultado.total = resultado.energia + resultado.fijo + (resultado.potencia or 0)
    return resultado
