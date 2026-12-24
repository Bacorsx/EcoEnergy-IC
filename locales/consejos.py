"""
Consejos sobre electricidad y equipos: qué se fiscaliza, qué es peligroso y qué exige la ley.

Dependen del rubro, de las personas que trabajan y de los equipos registrados. Cada uno
cita la norma que lo respalda. Orientan: no certifican cumplimiento ni reemplazan a un
profesional.

Los pliegos técnicos RIC de la SEC solo obligan a instalaciones declaradas o modificadas
después de su vigencia (artículo transitorio del Decreto 8). Esos consejos usan DEPENDE.
"""
from dataclasses import dataclass
from datetime import date

# Fecha en que se leyeron las normas en su fuente. Actualizar al volver a revisarlas.
NORMAS_REVISADAS = date(2026, 12, 23)

BCN = "https://www.bcn.cl/leychile/navegar?idNorma="
RIC = "https://www.sec.cl/sitio-web/wp-content/uploads/2021/"
DS8 = ("Decreto 8 de 2019, Ministerio de Energía", BCN + "1143069")
DS594 = ("Decreto 594, Ministerio de Salud", BCN + "167766")
DS44 = ("Decreto 44, Ministerio del Trabajo", BCN + "1205298")
D5T = ("Decreto 5T de 2024, Ministerio de Energía", BCN + "1212631")
ALIMENTOS = ("Reglamento Sanitario de los Alimentos", BCN + "71271")
DS133 = ("Decreto 133, Ministerio de Salud", BCN + "9794")
DS3 = ("Decreto 3, Ministerio de Salud", BCN + "7282")
DS10 = ("Decreto 10, Ministerio de Salud", BCN + "1055319")
RIC02 = ("Pliego RIC 02 de la SEC", RIC + "06/RIC-N02-Tableros-Electricos-170621-2.pdf")
RIC07 = ("Pliego RIC 07 de la SEC", RIC + "03/RIC-N07-Instalaciones-de-Equipos-V1.1-1.pdf")
RIC08 = ("Pliego RIC 08 de la SEC", RIC + "01/RIC-N08-Sistemas-de-Emergencia.pdf")
RIC10 = ("Pliego RIC 10 de la SEC", RIC + "01/RIC-N10-Instalaciones-de-uso-general.pdf")
RIC11 = ("Pliego RIC 11 de la SEC", RIC + "01/RIC-N11-Instalaciones-Especiales.pdf")
FUF = (
    "Formulario Único de Fiscalización",
    "https://previsionsocial.gob.cl/wp-content/uploads/2025/01/FUF-DS-44-DEL-2024.pdf",
)
SEREMI_LAGOS = (
    "Recomendación de la Seremi de Energía de Los Lagos",
    "https://energia.gob.cl/noticias/los-lagos/seremi-de-energia-de-los-lagos-entrega-consejos-"
    "para-evitar-accidentes-electricos-en-el-hogar",
)
SELLO = ("ChileAtiende: productos que deben certificarse", "https://www.chileatiende.gob.cl/fichas/2644")

# Grupos en que se muestran los consejos, según quién puede revisarlos
RIESGO, SEC, SALUD, TRABAJO, TARIFA = "RIESGO", "SEC", "SALUD", "TRABAJO", "TARIFA"
GRUPOS = {
    RIESGO: ("Riesgos en tus equipos", "Resuélvelos primero, aunque nadie los fiscalice."),
    SEC: (
        "SEC: instalación eléctrica",
        "La Superintendencia puede amonestar, multar o clausurar, según la gravedad (Ley 18.410, artículo 16).",
    ),
    SALUD: (
        "Seremi de Salud: condiciones del local",
        "Puede multar entre 0,1 y 1.000 UTM y clausurar (Código Sanitario, artículo 174).",
    ),
    TRABAJO: (
        "Dirección del Trabajo: máquinas y personas",
        "Estas preguntas aparecen en su formulario oficial de fiscalización del Decreto 44.",
    ),
}
URGENTE, OBLIGATORIO, DEPENDE, RECOMENDADO = "Urgente", "Obligatorio", "Depende de tu instalación", "Recomendado"
SOLO_NUEVAS = (
    "“Depende de tu instalación”: obliga a instalaciones declaradas o modificadas desde que rigen los pliegos de la SEC (2021). "
    "Si la tuya es anterior, pregunta a tu instalador qué norma le corresponde."
)

# Útiles, pero se muestran plegados para que no tapen lo principal
SECUNDARIOS = {"rotulos", "sello", "mantencion"}


@dataclass
class Consejo:
    clave: str
    grupo: str
    nivel: str
    titulo: str
    porque: str
    accion: str
    fuentes: list  # [(texto, url)]
    del_rubro: bool = False
    revisado: object = None

    @property
    def principal(self):
        return self.clave not in SECUNDARIOS


def _crear(clave, grupo, nivel, titulo, porque, accion, *fuentes, rubro=False):
    """Cada fuente es (norma, artículos)."""
    return Consejo(
        clave, grupo, nivel, titulo, porque, accion,
        [(f"{norma[0]}{', ' + articulos if articulos else ''}", norma[1]) for norma, articulos in fuentes],
        rubro,
    )


def _nombres(equipos):
    return ", ".join(e.name for e in equipos)


def de_equipo(e):
    if e.usa_alargador:
        yield _crear(
            f"alargador-{e.pk}", RIESGO, URGENTE, f"Saca {e.name} del alargador",
            "Un alargador sobrecargado puede calentarse. La recomendación oficial es no conectar "
            "refrigeradores, hervidores ni estufas a uno, y que siempre tenga sello SEC.",
            "Conéctalo directo a un enchufe. Si no hay uno cerca, pide a un instalador autorizado que lo agregue.",
            (SEREMI_LAGOS, ""),
        )
    medidor = e.device
    if medidor and medidor.potencia_max_w and e.potencia_w and e.potencia_w * e.cantidad > medidor.potencia_max_w:
        yield _crear(
            f"capacidad-{e.pk}", RIESGO, URGENTE, f"{medidor.name} no alcanza para {e.name}",
            f"El equipo suma {e.potencia_w * e.cantidad} W y el medidor admite {medidor.potencia_max_w} W, "
            "según las fichas que ingresaste.",
            "Desconéctalo de ese medidor y usa uno con mayor capacidad.",
            (("Ficha del fabricante", medidor.ficha_url or ""), ""),
        )
    if medidor and e.tiene_motor and medidor.tipo == "ENCHUFE" and medidor.admite_motores != "SI":
        yield _crear(
            f"motor-{e.pk}", RIESGO, URGENTE, f"Confirma que {medidor.name} admite motores",
            f"{e.name} tiene motor o compresor, y algunos enchufes inteligentes solo admiten cargas "
            "sin motor.",
            "Revisa la ficha del enchufe antes de usarlo. Si no lo indica, usa otro medidor.",
            (("Ficha del fabricante", medidor.ficha_url or ""), ""),
        )


def de_alimentos(local, equipos):
    """Minimarket, panadería y restaurante: Reglamento Sanitario de los Alimentos."""
    frio = [e for e in equipos if e.category.name == "Refrigeración"]
    yield _crear(
        "frio", SALUD, OBLIGATORIO, "Pon un termómetro en cada equipo de frío",
        (f"Aplica a {_nombres(frio)}. " if frio else "")
        + "Los refrigeradores y vitrinas con alimentos deben tener termómetro o registro de "
        "temperatura, y funcionar como recomienda el fabricante.",
        "Comprueba que se lea a simple vista. Anotar la temperatura cada día te ayuda a demostrarlo "
        "y a notar una falla.",
        (ALIMENTOS, "artículos 37 y 71"), rubro=True,
    )
    if local.rubro == "MINIMARKET":
        yield _crear(
            "congelados", SALUD, OBLIGATORIO, "Si vendes congelados, no apagues la congeladora de noche",
            "Debe mantener el producto a -18 °C, tener termómetro y quedar cerrada y conectada de "
            "noche y los días sin atención.",
            "Déjala en un enchufe que nadie corte al cerrar y lejos del sol y del calor.",
            (ALIMENTOS, "artículos 192 y 193"), rubro=True,
        )
    else:
        yield _crear(
            "extraccion", SALUD, OBLIGATORIO, "Mantén funcionando la extracción de calor y vapor",
            "La ventilación debe evitar el calor excesivo y la condensación. La autorización sanitaria "
            "pide un croquis de cómo se elimina el calor, el olor o el vapor.",
            "Prueba el extractor antes de abrir y guarda los comprobantes de limpieza y mantención.",
            (ALIMENTOS, "artículos 7 y 35"), rubro=True,
        )
        yield _crear(
            "lamparas", SALUD, OBLIGATORIO, "Protege las lámparas que están sobre los alimentos",
            "Si una se rompe, no debe caer vidrio en la comida. Las salas de trabajo necesitan al "
            "menos 220 lux.",
            "Usa luminarias con cubierta y fáciles de limpiar.",
            (ALIMENTOS, "artículo 34"), rubro=True,
        )
    yield _crear(
        "autorizacion", SALUD, OBLIGATORIO, "Ten a mano la autorización sanitaria",
        "Todo establecimiento de alimentos la necesita para funcionar y para modificar su "
        "estructura. Entre los antecedentes está el sistema de frío.",
        "Si cambias la cocina o el sistema de frío, consulta a la Seremi antes de hacerlo.",
        (ALIMENTOS, "artículos 6, 7 y 8"), rubro=True,
    )


def de_salud(local, equipos):
    """Consultas dentales y de salud."""
    yield _crear(
        "rayos-x", SALUD, OBLIGATORIO, "Si usas rayos X, revisa sus dos autorizaciones",
        "El equipo dental es una instalación radiactiva de segunda categoría y necesita autorización "
        "de operación. Quien lo opera también necesita la suya, que dura hasta tres años.",
        "Ten ambas a mano. Las personas expuestas deben usar dosímetro, que se envía a control cada "
        "tres meses.",
        (DS133, "artículos 7, 8, 11, 16 y 19"), (DS3, "artículos 4 y 5"), rubro=True,
    )
    yield _crear(
        "autoclave", SALUD, OBLIGATORIO, "Si usas autoclave, regístralo y lleva su libro de vida",
        "Se registra en la Seremi antes de usarlo y lo opera una persona capacitada. En uso, se "
        "revisa cada tres años. Los de sobremesa de hasta 50 litros tienen menos pruebas, "
        "pero no están eximidos del registro.",
        "Anota mantenciones y fallas en el libro de vida, y tenlo disponible.",
        (DS10, "artículos 1, 3, 5, 43, 80 y 84"), rubro=True,
    )
    yield _crear(
        "tierra-sillon", SEC, DEPENDE, "Pide revisar la conexión a tierra del sillón dental",
        "Las consultas dentales están dentro de las reglas eléctricas para centros asistenciales. "
        "Las sillas dentales deben conectarse al cable equipotencial, salvo que se diseñen aisladas.",
        "Encárgalo a un instalador autorizado y guarda el informe con su número de licencia.",
        (RIC11, "secciones 3.1 y 3.8.4"), rubro=True,
    )


def de_taller(local, equipos):
    yield _crear(
        "humos", SALUD, OBLIGATORIO, "Capta el humo, el polvo y los gases donde se producen",
        "Al soldar, lijar o pintar, los contaminantes deben captarse en su origen para que no se "
        "dispersen por el local.",
        "Instala extracción en el puesto de trabajo y mantén su motor y sus filtros.",
        (DS594, "artículo 33"), rubro=True,
    )


def de_instalacion(local, equipos):
    """Lo que puede revisar la SEC en cualquier local."""
    if local.instalacion_declarada != "SI":
        yield _crear(
            "te1", SEC, OBLIGATORIO, "Consigue el certificado TE1 de la instalación",
            "Demuestra que la instalación fue declarada. La persona propietaria responde por "
            "mantenerla en buen estado y regularizarla.",
            "Pídelo a quien hizo la instalación o, si arriendas, a la persona propietaria. "
            "Si no existe, consulta a un instalador autorizado por la SEC.",
            (DS8, "artículos 5 y 6"),
        )
    if local.rubro in {"RESTAURANTE", "SALUD"}:
        quienes = "bares, cafeterías y restaurantes" if local.rubro == "RESTAURANTE" else "recintos asistenciales"
        fuentes = [(RIC08, "puntos 6.1, 6.3, 6.9 y 6.10")]
        if local.rubro == "SALUD":
            fuentes.append((RIC11, "sección 3.6"))
        yield _crear(
            "emergencia", SEC, DEPENDE, "Prueba las luces de emergencia y anótalo",
            f"La SEC las exige en {quienes}. Deben iluminar la salida si se corta la luz, probarse al "
            "menos una vez al año y tener un registro escrito.",
            "Corta la luz del circuito, comprueba que enciendan y anota la fecha y el resultado.",
            *fuentes, rubro=True,
        )
    # 3 A a 220 V son 660 VA; en un motor equivalen a unos 500 W o más
    motores = [e for e in equipos if e.tiene_motor and (e.potencia_w is None or e.potencia_w >= 500)]
    if motores:
        yield _crear(
            "guardamotor", SEC, DEPENDE, "Revisa la protección propia de cada motor",
            f"Aplica si consumen 3 amperes o más: {_nombres(motores)}. Cada uno necesita un automático y "
            "un guardamotor exclusivos, y su carcasa conectada a tierra.",
            "Busca los amperes en la placa del equipo y muéstrasela a un instalador autorizado.",
            (RIC07, "puntos 5.4.5 y 5.4.11"), rubro=local.rubro in {"TALLER", "PANADERIA"},
        )
    yield _crear(
        "diferencial", SEC, DEPENDE, "Comprueba que enchufes y luces tengan diferencial",
        "Es la protección que corta la corriente si alguien recibe una descarga. Debe ser de 30 mA "
        "o menos y cubrir como máximo tres circuitos.",
        "Busca en el tablero el interruptor con botón de prueba. Si no existe o no corta al "
        "presionarlo, llama a un instalador autorizado.",
        (RIC10, "puntos 5.1.3.5 y 5.1.3.7"),
    )
    yield _crear(
        "rotulos", SEC, DEPENDE, "Rotula el tablero eléctrico",
        "Cada automático debe indicar qué circuito corta, y el tablero debe tener su diagrama. En una "
        "emergencia permite cortar rápido lo correcto.",
        "Pide a tu instalador el cuadro de circuitos y el diagrama actualizado.",
        (RIC02, "puntos 5.3.6 y 5.3.9"),
    )
    tableros = sorted({e.device.name for e in equipos if e.device and e.device.tipo == "TABLERO"})
    if tableros:
        yield _crear(
            "tablero", SEC, OBLIGATORIO, "El medidor del tablero lo instala una persona autorizada",
            f"{', '.join(tableros)} va dentro del tablero. Las instalaciones eléctricas solo pueden "
            "ejecutarlas personas con licencia de instalador o un título habilitante.",
            "Pide el número de licencia y guarda el comprobante del trabajo.",
            (DS8, "artículo 5"),
        )
    sin_sello = [e for e in equipos if e.sello_sec != "SI"]
    if sin_sello:
        yield _crear(
            "sello", SEC, RECOMENDADO, "Revisa el sello SEC de tus equipos",
            f"Falta confirmarlo en: {_nombres(sin_sello)}. Hay productos eléctricos que deben estar "
            "certificados para venderse, y el sello trae un código QR con su certificado.",
            "Búscalo en el equipo o en su caja. Si no aparece, pregunta al vendedor si ese producto "
            "debe tenerlo.",
            (SELLO, ""),
        )


def de_trabajo(local, equipos):
    """Obligaciones cuando trabaja alguien en el local. Sin el dato, se muestran igual."""
    personas = local.trabajadores
    if personas == 0:
        return
    maquinas = [e for e in equipos if e.partes_moviles]
    if maquinas:
        yield _crear(
            "maquinas", TRABAJO, OBLIGATORIO, "Protege tus máquinas y enseña a usarlas",
            f"{_nombres(maquinas)}: las partes móviles deben estar protegidas. La fiscalización "
            "pregunta si informaste los riesgos y el manual, si hay un procedimiento seguro y si "
            "capacitaste al personal.",
            "Guarda el manual, el procedimiento y la lista firmada de quienes se capacitaron.",
            (DS44, "artículo 10"), (DS594, "artículo 38"), (FUF, "pregunta 12"), rubro=True,
        )
    if personas and personas > 25:
        porque = (
            "Debe incluir los riesgos eléctricos y de máquinas de cada puesto, estar disponible en el "
            "local y revisarse al menos una vez al año."
        )
        titulo, fuente = "Incluye electricidad y máquinas en tu matriz de riesgos", (DS44, "artículo 7")
        pregunta = "preguntas 2 a 6"
    else:
        porque = (
            "Hasta 25 personas, la fiscalización pregunta si evaluaste tus condiciones con la "
            "autoevaluación de tu mutualidad o del ISL."
        )
        titulo, fuente = "Haz la autoevaluación de riesgos del local", (DS44, "artículo 64")
        pregunta = "pregunta 7"
    yield _crear(
        "matriz", TRABAJO, OBLIGATORIO, titulo, porque,
        "Pide ayuda a tu mutualidad o al ISL e incluye el tablero, los enchufes y cada máquina.",
        fuente, (FUF, pregunta),
    )
    yield _crear(
        "extintores", SALUD, OBLIGATORIO, "Revisa que tus extintores estén vigentes",
        "Donde hay riesgo de incendio, deben ser del tipo adecuado, estar a la vista y sin "
        "obstáculos, y tener mantención al menos una vez al año.",
        "Mira la fecha en la etiqueta. Pregunta al servicio técnico cuál sirve para tableros y "
        "equipos conectados, y enseña al personal a usarlo.",
        (DS594, "artículos 45, 47, 48 y 51"),
    )
    yield _crear(
        "mantencion", SALUD, OBLIGATORIO, "Guarda los comprobantes de mantención",
        "La instalación eléctrica y los equipos de trabajo deben mantenerse seguros y en buen "
        "funcionamiento.",
        "Archiva la boleta o el informe con la fecha, el equipo y quién hizo el trabajo.",
        (DS594, "artículos 36 y 39"),
    )


def de_tarifa(local, equipos):
    """Ideas para pagar menos. Se muestran junto al costo, no entre las obligaciones."""
    if local.opcion == "BT2" and local.kw_contratados:
        suma = sum((e.potencia_w or 0) * e.cantidad for e in equipos)
        completos = equipos and all(e.potencia_w for e in equipos)
        contratados = local.kw_contratados * 1000
        if suma > contratados:
            yield _crear(
                "potencia-alta", TARIFA, RECOMENDADO, "Tus equipos juntos superan la potencia contratada",
                f"Suman {suma / 1000:.1f} kW y tienes {local.kw_contratados.normalize():f} kW contratados. "
                "Solo importa si funcionan al mismo tiempo.",
                "Evita encender los equipos grandes a la vez. Si no es posible, consulta a tu "
                "distribuidora y a un instalador autorizado.",
                (D5T, "tarifa BT2"),
            )
        elif completos and suma < contratados * 6 / 10:
            yield _crear(
                "potencia-baja", TARIFA, RECOMENDADO, "Quizás contratas más potencia de la que usas",
                f"Tus equipos registrados suman {suma / 1000:.1f} kW y pagas por "
                f"{local.kw_contratados.normalize():f} kW. La potencia rige por 12 meses y después "
                "puedes contratar otra.",
                "Primero confirma que registraste todos los equipos. Luego pregunta a tu distribuidora "
                "cuándo termina tu plazo.",
                (D5T, "tarifa BT2"),
            )
        if local.punta == "PRESENTE":
            yield _crear(
                "punta", TARIFA, RECOMENDADO, "Comprueba por qué te cobran “presente en punta”",
                "Esa clasificación es la más cara. La empresa debe informarte por escrito sus razones, "
                "y puedes reclamar ante la SEC.",
                "Mira en Punta qué parte de tu potencia usarías en ese horario y pide las razones por escrito.",
                (D5T, "clasificación de consumos"),
            )


POR_RUBRO = {
    "MINIMARKET": [de_alimentos], "PANADERIA": [de_alimentos], "RESTAURANTE": [de_alimentos],
    "SALUD": [de_salud], "TALLER": [de_taller],
}


def para_local(local):
    """Devuelve (pendientes, revisados): riesgos, luego lo del rubro y, dentro de eso, lo eléctrico."""
    equipos = list(local.equipos.select_related("device", "category"))
    consejos = [c for equipo in equipos for c in de_equipo(equipo)]
    for regla in [*POR_RUBRO.get(local.rubro, []), de_instalacion, de_trabajo]:
        consejos.extend(regla(local, equipos))
    # sort conserva el orden anterior cuando hay empate
    consejos.sort(key=lambda c: (c.grupo != RIESGO, not c.del_rubro, c.grupo != SEC, not c.principal))

    revisados = {r.clave: r for r in local.consejos_revisados.select_related("usuario")}
    for consejo in consejos:
        consejo.revisado = revisados.get(consejo.clave)
    return [c for c in consejos if not c.revisado], [c for c in consejos if c.revisado]


def agrupar(consejos):
    """Los separa por quién puede revisarlos, en el orden de GRUPOS."""
    grupos = []
    for clave, (titulo, texto) in GRUPOS.items():
        propios = [c for c in consejos if c.grupo == clave]
        if propios:
            grupos.append({
                "titulo": titulo, "texto": texto,
                "nota": SOLO_NUEVAS if any(c.nivel == DEPENDE for c in propios) else "",
                "principales": [c for c in propios if c.principal],
                "otros": [c for c in propios if not c.principal],
            })
    return grupos


def para_pagar_menos(local):
    return list(de_tarifa(local, list(local.equipos.all())))
