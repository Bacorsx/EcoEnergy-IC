"""
Consejos legales, de seguridad y de tarifa para un local.

Cada consejo nace de un dato que ingresó el dueño y enlaza la norma o recomendación
que lo respalda. Orientan: no certifican cumplimiento ni reemplazan a un profesional.
"""
from dataclasses import dataclass
from datetime import date

# Fecha en que se leyeron las normas en su fuente. Actualizar al volver a revisarlas.
NORMAS_REVISADAS = date(2026, 12, 23)

BCN = "https://www.bcn.cl/leychile/navegar?idNorma="
DS8 = ("Decreto 8 de 2019, Ministerio de Energía", BCN + "1143069")
DS594 = ("Decreto 594, Ministerio de Salud", BCN + "167766")
DS44 = ("Decreto 44, Ministerio del Trabajo", BCN + "1205298")
D5T = ("Decreto 5T de 2024, Ministerio de Energía", BCN + "1212631")
SEREMI = (
    "Recomendación de la Seremi de Energía de Los Lagos",
    "https://energia.gob.cl/noticias/los-lagos/seremi-de-energia-de-los-lagos-entrega-consejos-"
    "para-evitar-accidentes-electricos-en-el-hogar",
)
SELLO = ("ChileAtiende: productos que deben certificarse", "https://www.chileatiende.gob.cl/fichas/2644")

SEGURIDAD, LEGAL, TARIFA = "SEGURIDAD", "LEGAL", "TARIFA"
ORDEN = {SEGURIDAD: 0, LEGAL: 1, TARIFA: 2}


@dataclass
class Consejo:
    clave: str
    tipo: str
    titulo: str
    porque: str
    accion: str
    norma: str
    url: str
    revisado: object = None

    @property
    def tipo_texto(self):
        return {SEGURIDAD: "Seguridad", LEGAL: "Ley", TARIFA: "Tarifa"}[self.tipo]


def _crear(clave, tipo, titulo, porque, accion, fuente, articulo=""):
    nombre, url = fuente
    return Consejo(clave, tipo, titulo, porque, accion, f"{nombre}{', ' + articulo if articulo else ''}", url)


def de_equipo(e):
    if e.usa_alargador:
        yield _crear(
            f"alargador-{e.pk}", SEGURIDAD, f"Saca {e.name} del alargador",
            "Un alargador sobrecargado puede calentarse. La recomendación oficial es no conectar "
            "refrigeradores, hervidores ni estufas a uno, y que siempre tenga sello SEC.",
            "Conéctalo directo a un enchufe. Si no hay uno cerca, pide a un instalador autorizado que lo agregue.",
            SEREMI,
        )
    medidor = e.device
    if medidor and medidor.potencia_max_w and e.potencia_w and e.potencia_w * e.cantidad > medidor.potencia_max_w:
        yield _crear(
            f"capacidad-{e.pk}", SEGURIDAD, f"{medidor.name} no alcanza para {e.name}",
            f"El equipo suma {e.potencia_w * e.cantidad} W y el medidor admite {medidor.potencia_max_w} W, "
            "según las fichas que ingresaste.",
            "Desconéctalo de ese medidor y usa uno con mayor capacidad.",
            ("Ficha del fabricante", medidor.ficha_url or ""),
        )
    if medidor and e.tiene_motor and medidor.tipo == "ENCHUFE" and medidor.admite_motores != "SI":
        yield _crear(
            f"motor-{e.pk}", SEGURIDAD, f"Confirma que {medidor.name} admite motores",
            f"{e.name} tiene motor o compresor, y algunos enchufes inteligentes solo admiten cargas "
            "sin motor.",
            "Revisa la ficha del enchufe antes de usarlo. Si no lo indica, usa otro medidor.",
            ("Ficha del fabricante", medidor.ficha_url or ""),
        )


def de_local(local, equipos):
    if local.instalacion_declarada != "SI":
        yield _crear(
            "te1", LEGAL, "Consigue el certificado TE1 de la instalación",
            "La persona propietaria responde por mantener la instalación en buen estado y por "
            "regularizarla. El incumplimiento puede terminar en multa o desconexión.",
            "Pide el certificado a quien hizo la instalación o, si arriendas, a la persona propietaria. "
            "Si no existe, consulta a un instalador autorizado por la SEC.",
            DS8, "artículos 5 y 6",
        )

    sin_sello = [e.name for e in equipos if e.sello_sec != "SI"]
    if sin_sello:
        yield _crear(
            "sello", SEGURIDAD, "Revisa el sello SEC de tus equipos",
            f"Falta confirmarlo en: {', '.join(sin_sello)}. En Chile hay productos eléctricos que "
            "deben estar certificados para venderse, y el sello trae un código QR con su certificado.",
            "Búscalo en el equipo o en su caja. Si no aparece, pregunta al vendedor si ese producto "
            "debe tenerlo.",
            SELLO,
        )

    tableros = sorted({e.device.name for e in equipos if e.device and e.device.tipo == "TABLERO"})
    if tableros:
        yield _crear(
            "tablero", SEGURIDAD, "El medidor del tablero lo instala una persona autorizada",
            f"{', '.join(tableros)} va dentro del tablero. Las instalaciones eléctricas solo pueden "
            "ejecutarlas personas con licencia de instalador o un título habilitante.",
            "Pide el número de licencia y guarda el comprobante del trabajo.",
            DS8, "artículo 5",
        )

    personas = local.trabajadores or 0
    if personas:
        yield _crear(
            "matriz", LEGAL, "Ten a mano tu matriz de riesgos",
            "Quien contrata trabajadores debe identificar los peligros de cada puesto, mantener la "
            "matriz en el lugar de trabajo e informarla.",
            "Pide asistencia técnica a tu mutualidad o al ISL. Hasta 25 personas hay un sistema con "
            "requisitos mínimos.",
            DS44, "artículos 7 y 64",
        )
        yield _crear(
            "condiciones", LEGAL, "Revisa máquinas, instalación eléctrica y extintores",
            "En un lugar de trabajo, las máquinas y la instalación eléctrica deben mantenerse seguras. "
            "Donde exista riesgo de incendio debe haber extintores adecuados y accesibles.",
            "Agenda una revisión periódica y guarda los comprobantes.",
            DS594, "artículos 36, 39, 45 y 47",
        )
        maquinas = [e.name for e in equipos if e.partes_moviles]
        if maquinas:
            yield _crear(
                "maquinas", LEGAL, "Escribe un procedimiento seguro para tus máquinas",
                f"{', '.join(maquinas)} {'pueden' if len(maquinas) > 1 else 'puede'} atrapar, cortar o lesionar. El reglamento pide un procedimiento "
                "con programa de mantenimiento, protecciones y capacitación.",
                "Parte por el manual del fabricante y pide asistencia técnica a tu mutualidad o al ISL.",
                DS44, "artículo 10",
            )
    if 10 <= personas <= 25:
        yield _crear(
            "delegado", LEGAL, "Elige una persona delegada de seguridad",
            "Es obligatorio en lugares donde trabajan entre 10 y 25 personas y no funciona un "
            "comité paritario.",
            "Coordina la elección con el equipo y deja un registro escrito.",
            DS44, "artículo 66",
        )
    elif personas > 25:
        yield _crear(
            "comite", LEGAL, "Forma un comité paritario",
            "Es obligatorio donde trabajan más de 25 personas.",
            "Pide orientación a tu mutualidad o al ISL para constituirlo.",
            DS44, "artículo 23",
        )

    if local.tarifa and local.tarifa.codigo == "BT2" and local.kw_contratados:
        suma = sum((e.potencia_w or 0) * e.cantidad for e in equipos)
        completos = equipos and all(e.potencia_w for e in equipos)
        contratados = local.kw_contratados * 1000
        if suma > contratados:
            yield _crear(
                "potencia-alta", TARIFA, "Tus equipos juntos superan la potencia contratada",
                f"Suman {suma / 1000:.1f} kW y tienes {local.kw_contratados.normalize():f} kW contratados. "
                "Solo importa si funcionan al mismo tiempo.",
                "Evita encender los equipos grandes a la vez. Si no es posible, consulta a tu "
                "distribuidora y a un instalador autorizado.",
                D5T, "tarifa BT2",
            )
        elif completos and suma < contratados * 6 / 10:
            yield _crear(
                "potencia-baja", TARIFA, "Quizás contratas más potencia de la que usas",
                f"Tus equipos registrados suman {suma / 1000:.1f} kW y pagas por "
                f"{local.kw_contratados.normalize():f} kW. La potencia rige por 12 meses y después "
                "puedes contratar otra.",
                "Primero confirma que registraste todos los equipos. Luego pregunta a tu distribuidora "
                "cuándo termina tu plazo.",
                D5T, "tarifa BT2",
            )
        if local.punta == "PRESENTE":
            yield _crear(
                "punta", TARIFA, "Comprueba por qué te cobran “presente en punta”",
                "Esa clasificación es la más cara. La empresa debe informarte por escrito sus razones, "
                "y puedes reclamar ante la SEC.",
                "Pide las razones a tu distribuidora y compáralas con tu horario.",
                D5T, "clasificación de consumos",
            )


def para_local(local):
    """Devuelve (pendientes, revisados), ordenados por importancia."""
    equipos = list(local.equipos.select_related("device"))
    # Primero los riesgos de un equipo concreto; el orden se conserva al agrupar por tipo.
    consejos = [c for equipo in equipos for c in de_equipo(equipo)]
    consejos.extend(de_local(local, equipos))
    consejos.sort(key=lambda c: ORDEN[c.tipo])

    revisados = {r.clave: r for r in local.consejos_revisados.select_related("usuario")}
    for consejo in consejos:
        consejo.revisado = revisados.get(consejo.clave)
    return [c for c in consejos if not c.revisado], [c for c in consejos if c.revisado]
