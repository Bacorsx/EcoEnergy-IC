from datetime import datetime, timedelta

from django.core.management.base import BaseCommand

from mediciones import analisis, simulador


def evaluar(semillas, intensidad=1):
    """Compara las horas avisadas con las fallas insertadas. Devuelve un resumen."""
    ciertas = falsas = perdidas = horas = eventos_falsos = 0
    # Mismo horario todos los días, como el minimarket simulado
    fin = datetime(2026, 12, 1)
    for semilla in semillas:
        lecturas, fallas = simulador.generar(fin, semilla=semilla, intensidad=intensidad)
        avisadas = set()
        for nombre, serie in lecturas.items():
            puntos = analisis.evaluar(serie, lambda f: True, fin - timedelta(days=28))
            horas += len(puntos)
            for e in analisis.agrupar(puntos, nombre):
                marcadas = {(nombre, e.inicio + timedelta(hours=h)) for h in range(e.horas)}
                eventos_falsos += not marcadas & fallas
                avisadas |= marcadas
        ciertas += len(avisadas & fallas)
        falsas += len(avisadas - fallas)
        perdidas += len(fallas - avisadas)
    return {
        "horas": horas, "fallas": ciertas + perdidas, "ciertas": ciertas, "falsas": falsas,
        "perdidas": perdidas, "eventos_falsos": eventos_falsos,
        "precision": ciertas / (ciertas + falsas) if ciertas + falsas else 0,
        "cobertura": ciertas / (ciertas + perdidas) if ciertas + perdidas else 0,
    }


class Command(BaseCommand):
    help = "Mide la detección contra fallas insertadas en datos SIMULADOS."

    def add_arguments(self, parser):
        parser.add_argument("--repeticiones", type=int, default=50)

    def handle(self, *args, repeticiones, **options):
        self.stdout.write(f"DATOS SIMULADOS: {repeticiones} meses de 4 equipos por cada fila")
        self.stdout.write("Falla    Horas con falla  Detectadas  Horas avisadas correctas  Avisos falsos por mes")
        for intensidad in (1, 0.5, 0.25, 0.1):
            r = evaluar(range(repeticiones), intensidad)
            self.stdout.write(
                f"{intensidad:>5.0%}{r['fallas']:>18}{r['cobertura']:>12.0%}{r['precision']:>26.0%}"
                f"{r['eventos_falsos'] / repeticiones:>23.1f}"
            )
        self.stdout.write("Las fallas y los perfiles son inventados: esto no predice el resultado en un local real.")
