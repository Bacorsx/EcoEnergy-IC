"""
Horas de punta: cuándo son y si el local parece "presente" en ellas.

Fuentes leídas el 23-12-2026:
- Decreto 16T de 2026, punto 3.3: Sistema Eléctrico Nacional. Para clientes regulados cuentan
  TODOS los días, salvo que el cliente pida excluir fines de semana y festivos.
- Decretos 13T y 14T de 2026: excluyen septiembre, solo en 2026.
- Decreto 14T, considerando 4: horario de los sistemas medianos de Aysén y Magallanes.
- Decreto 5T de 2024, numeral 5.4: regla para clasificar la potencia.

El calendario puede cambiar con cada decreto de precios de nudo: revisar en abril y octubre.
"""
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from django.utils import timezone

from .costos import horas_mes, kwh_mes

DO = "https://www.diariooficial.interior.gob.cl/publicaciones/2026/"
FUENTES = {
    "SEN": ("Decreto 16T de 2026, Ministerio de Energía", DO + "12/10/44620/01/2913370.pdf"),
    "MEDIANO": ("Decreto 14T de 2026, Ministerio de Energía", DO + "09/05/44543/01/2866976.pdf"),
}
SISTEMAS_MEDIANOS = {"EDELMAG", "EDELAYSEN"}
LIMITE_MEDIA = Decimal("0.5")
LIMITE_HORA = Decimal("0.85")
DIAS_FRECUENTE = 5
MESES = ["", "enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre"]


@dataclass(frozen=True)
class Regla:
    desde: int    # hora en que empieza
    hasta: int    # hora en que termina
    mes_inicio: int
    mes_fin: int
    dias: range   # días de la semana en que cuenta
    texto_dias: str

    @property
    def horas(self):
        return self.hasta - self.desde

    def incluye_dia(self, fecha):
        return self.mes_inicio <= fecha.month <= self.mes_fin and fecha.weekday() in self.dias

    @property
    def meses(self):
        return f"{MESES[self.mes_inicio]} a {MESES[self.mes_fin]}"


def sistema(local):
    return "MEDIANO" if local.distribuidora in SISTEMAS_MEDIANOS else "SEN"


def regla(local, anio):
    if sistema(local) == "SEN":
        return Regla(18, 22, 4, 8 if anio == 2026 else 9, range(7), "todos los días")
    if anio == 2026:
        return Regla(17, 22, 4, 8, range(5), "de lunes a viernes, sin festivos")
    return Regla(17, 22, 5, 9, range(6), "de lunes a sábado, sin festivos ni algunos sábados junto a ellos")


def sistema_por_confirmar(local):
    """
    Sin cargo de transporte, el local podría estar en un sistema aislado con otro horario.
    Hoy ocurre en Cochamó y Hualaihué, que atiende Saesa.
    """
    return sistema(local) == "SEN" and local.tarifa is not None and not local.tarifa.transporte


@dataclass
class Estado:
    regla: Regla
    temporada: bool
    ahora: bool
    hoy: bool
    comienza: date | None = None  # próxima temporada, cuando no estamos en una


def estado(local, ahora=None):
    ahora = ahora or timezone.now()
    r = regla(local, ahora.year)
    if r.mes_inicio <= ahora.month <= r.mes_fin:
        hoy = r.incluye_dia(ahora)
        return Estado(r, True, hoy and r.desde <= ahora.hour < r.hasta, hoy)
    anio = ahora.year + (ahora.month > r.mes_fin)
    r = regla(local, anio)
    return Estado(r, False, False, False, date(anio, r.mes_inicio, 1))


def _tramo(horario):
    """Apertura y cierre en horas desde la medianoche. El cierre puede pasar de 24."""
    abre = Decimal(horario.abre.hour) + Decimal(horario.abre.minute) / 60
    return abre, abre + horario.horas


def horas_abierto_en_punta(local, r):
    """Horas por semana en que el local está abierto durante la punta."""
    total = Decimal(0)
    for h in local.horarios.all():
        abre, cierra = _tramo(h)
        for dia in (0, 24):  # un turno de noche puede tocar la punta del día siguiente
            if (h.dia + dia // 24) % 7 in r.dias:
                total += max(Decimal(0), min(cierra, r.hasta + dia) - max(abre, r.desde + dia))
    return total


def linea_de_dia(local, r, dia):
    """Tramos abiertos de un día, en porcentaje de 24 horas, para dibujarlos."""
    tramos = []
    for h in local.horarios.all():
        abre, cierra = _tramo(h)
        if h.dia == dia:
            tramos.append((abre, min(cierra, Decimal(24))))
        if h.dia == (dia - 1) % 7 and cierra > 24:
            tramos.append((Decimal(0), cierra - 24))
    return {
        "abierto": [{"x": float(a / 24 * 100), "ancho": float((b - a) / 24 * 100)} for a, b in tramos],
        "punta": {"x": r.desde / 24 * 100, "ancho": r.horas / 24 * 100},
    }


@dataclass
class Presencia:
    """Cuánta potencia contratada podría usar el local en punta, según las fichas."""

    minimo: Decimal = Decimal(0)   # kW en promedio, sin los equipos de horario propio
    maximo: Decimal = Decimal(0)   # kW si todo funciona a la vez y a plena potencia
    porcentaje_minimo: int | None = None
    porcentaje_maximo: int | None = None
    resultado: str = ""            # "PRESENTE", "PARCIAL", "DEPENDE" o vacío si no se puede calcular
    movibles: list = field(default_factory=list)
    faltan: list = field(default_factory=list)


def estimar(local, r):
    p = Presencia()
    equipos = list(local.equipos.all())
    abierto = horas_abierto_en_punta(local, r) / (r.horas * len(r.dias))
    for e in equipos:
        if e.uso == "PROPIO":
            p.movibles.append(e)  # no sabemos a qué hora se usa: solo cuenta en el máximo
        elif e.uso == "HORARIO" and local.horas_semana and not abierto:
            continue
        else:
            kwh, horas = kwh_mes(e, local), horas_mes(e, local)
            if kwh is None or not horas:
                p.faltan.append(e)
                continue
            p.minimo += kwh / horas * (1 if e.uso == "SIEMPRE" else abierto)
        if e.potencia_w is None:
            p.faltan.append(e)
        else:
            p.maximo += Decimal(e.potencia_w) * e.cantidad / 1000

    if equipos and local.kw_contratados and local.opcion == "BT2":
        minimo, maximo = p.minimo / local.kw_contratados, p.maximo / local.kw_contratados
        p.porcentaje_minimo, p.porcentaje_maximo = round(minimo * 100), round(maximo * 100)
        if minimo >= LIMITE_MEDIA:
            p.resultado = "PRESENTE"
        elif not p.faltan and maximo < LIMITE_MEDIA:
            p.resultado = "PARCIAL"  # bajo 50 % a plena potencia tampoco se llega al 85 %
        else:
            p.resultado = "DEPENDE"
    return p


def diferencia_mensual(local):
    """Pesos al mes entre ambas clasificaciones. Solo con una tarifa oficial cargada."""
    t = local.tarifa
    if not t or local.usa_precios_propios or not local.kw_contratados or local.opcion != "BT2":
        return None
    return local.kw_contratados * (t.potencia_presente - t.potencia_parcial)
