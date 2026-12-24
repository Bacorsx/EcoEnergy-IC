from django.test import SimpleTestCase
from django.urls import reverse

from locales import comparacion, tarifas
from locales.comparacion import Comparacion
from locales.models import Local
from locales.tests import LocalTestCase


class ResultadoTest(SimpleTestCase):
    def test_frase_segun_la_diferencia(self):
        casos = {540: "Consumes 46 % menos que el promedio", 1090: "Consumes parecido al promedio",
                 1500: "Consumes 50 % más que el promedio", 2500: "Consumes 2,5 veces el promedio",
                 1: "Consumes 99 % menos que el promedio"}
        for kwh, frase in casos.items():
            with self.subTest(kwh=kwh):
                self.assertEqual(Comparacion(kwh, 1000, 50, False).resultado, frase)

    def test_referencias_validas(self):
        for clave, fila in comparacion._referencias().items():
            self.assertGreaterEqual(int(fila["clientes"]), 20, clave)
            self.assertGreater(int(fila["kwh_mes"]), 0, clave)


class ComparacionTest(LocalTestCase):
    def ver(self, **datos):
        Local.objects.filter(pk=self.b["local"].pk).update(**datos)
        self.client.force_login(self.b["user"])
        return self.client.get(reverse("dashboard"))

    def test_todas_las_comunas_con_tarifa_tienen_referencia(self):
        # General Lagos no aparece en los datos de la CNE de 2024.
        faltan = {c for c in tarifas.comunas()
                  if (tarifas.simple(c), "BT2PP") not in comparacion._referencias()}
        self.assertEqual(faltan, {"General Lagos"})

    def test_separa_por_clasificacion_de_punta(self):
        local = self.b["local"]
        presente = comparacion.comparar(local, 720)
        local.punta = "PARCIAL"
        self.assertNotEqual(presente.promedio, comparacion.comparar(local, 720).promedio)

    def test_inicio_muestra_la_comparacion_y_su_fuente(self):
        self.equipo(potencia_w=1000, uso="SIEMPRE")
        respuesta = self.ver()
        self.assertContains(respuesta, "Comparado con otros negocios")
        self.assertContains(respuesta, respuesta.context["comparacion"].resultado)
        self.assertContains(respuesta, comparacion.FUENTE)

    def test_avisa_si_falta_un_equipo_por_calcular(self):
        self.equipo(potencia_w=1000, uso="SIEMPRE")
        self.equipo(name="Sin ficha")
        self.assertContains(self.ver(), "tu consumo real puede ser mayor")

    def test_pregunta_por_equipos_faltantes_si_el_consumo_es_muy_bajo(self):
        self.equipo(potencia_w=100, uso="SIEMPRE")
        self.assertContains(self.ver(), "¿Ya agregaste todos tus equipos?")
        self.equipo(potencia_w=1000, uso="SIEMPRE")
        self.assertNotContains(self.ver(), "¿Ya agregaste todos tus equipos?")

    def test_no_compara_sin_una_referencia_adecuada(self):
        self.equipo(potencia_w=1000, uso="SIEMPRE")
        casos = [("BT1", "Santiago", "junto con las casas"), ("BT5", "Santiago", "No hay suficientes clientes"),
                 ("BT2", "Comuna inventada", "No hay suficientes clientes")]
        for opcion, comuna, texto in casos:
            with self.subTest(opcion=opcion, comuna=comuna):
                respuesta = self.ver(opcion_tarifa=opcion, comuna=comuna)
                self.assertIsNone(respuesta.context["comparacion"])
                self.assertContains(respuesta, texto)
        self.assertContains(self.ver(opcion_tarifa="NO_SE", tarifa=None), "necesitamos saber tu tarifa")

    def test_sin_equipos_no_aparece(self):
        self.assertNotContains(self.ver(), "Comparado con otros negocios")
