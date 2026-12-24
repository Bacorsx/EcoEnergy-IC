from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.urls import reverse

from dispositivos.models import Measurement, Product
from locales import costos, punta
from locales.forms import LocalForm
from locales.models import Local
from locales.tests import LocalTestCase
from mediciones.analisis import demanda_en_horario
from mediciones.models import Importacion


class PuntaTestCase(LocalTestCase):
    def cambiar(self, **datos):
        Local.objects.filter(pk=self.b["local"].pk).update(**datos)
        return self.local()

    def local(self):
        return Local.objects.get(pk=self.b["local"].pk)


class CalendarioTest(PuntaTestCase):
    def estado(self, *fecha):
        return punta.estado(self.local(), datetime(*fecha))

    def test_en_2027_vuelve_a_incluir_septiembre(self):
        self.assertFalse(self.estado(2026, 9, 10, 19).temporada)
        self.assertTrue(self.estado(2027, 9, 10, 19).ahora)

    def test_limites_de_la_hora(self):
        casos = [(17, 59, False), (18, 0, True), (21, 59, True), (22, 0, False)]
        for hora, minuto, esperado in casos:
            self.assertEqual(self.estado(2027, 5, 5, hora, minuto).ahora, esperado, hora)

    def test_para_clientes_regulados_el_domingo_tambien_cuenta(self):
        self.assertTrue(self.estado(2027, 5, 2, 19).ahora)

    def test_fuera_de_temporada_dice_cuando_vuelve(self):
        self.assertEqual(self.estado(2026, 12, 23, 19).comienza, date(2027, 4, 1))
        self.assertEqual(self.estado(2027, 1, 5, 19).comienza, date(2027, 4, 1))

    def test_aysen_y_magallanes_tienen_otro_horario(self):
        self.cambiar(distribuidora="EDELMAG")
        self.assertTrue(self.estado(2027, 5, 5, 17).ahora)
        self.assertFalse(self.estado(2027, 4, 5, 19).temporada)
        self.assertFalse(self.estado(2027, 5, 2, 19).hoy)  # domingo


class PresenciaTest(PuntaTestCase):
    regla = punta.Regla(18, 22, 4, 9, range(7), "")

    def estimar(self):
        return punta.estimar(self.local(), self.regla)

    def test_horas_abierto_con_turno_de_noche(self):
        # Viernes 20:00 a sábado 02:00: 2 h. Sábado 21:00 a domingo 19:00: 1 h + 1 h
        self.abrir([4], time(20), time(2))
        self.abrir([5], time(21), time(19))
        self.assertEqual(punta.horas_abierto_en_punta(self.local(), self.regla), 4)

    def test_menos_de_la_mitad_es_parcial(self):
        self.equipo(potencia_w=2000, uso="SIEMPRE")  # 2 de 5 kW = 40 %
        p = self.estimar()
        self.assertEqual((p.porcentaje_minimo, p.porcentaje_maximo, p.resultado), (40, 40, "PARCIAL"))

    def test_la_mitad_exacta_ya_es_presente(self):
        self.equipo(potencia_w=2500, uso="SIEMPRE")
        self.assertEqual(self.estimar().resultado, "PRESENTE")

    def test_un_equipo_de_horario_propio_deja_la_duda(self):
        horno = self.equipo(name="Horno", potencia_w=4000, uso="PROPIO", horas_dia=2, dias_semana=5)
        p = self.estimar()
        self.assertEqual((p.porcentaje_minimo, p.porcentaje_maximo, p.resultado), (0, 80, "DEPENDE"))
        self.assertEqual(p.movibles, [horno])

    def test_un_local_que_cierra_antes_no_usa_potencia_en_punta(self):
        self.abrir(range(5), time(9), time(18))
        self.equipo(potencia_w=4000, uso="HORARIO")
        self.assertEqual(self.estimar().porcentaje_maximo, 0)

    def test_sin_un_dato_no_afirma_que_es_parcial(self):
        self.equipo(uso="SIEMPRE")
        self.assertEqual(self.estimar().resultado, "DEPENDE")

    def test_solo_opina_sobre_bt2(self):
        self.equipo(potencia_w=2000, uso="SIEMPRE")
        self.cambiar(opcion_tarifa="BT3")
        self.assertEqual(self.estimar().resultado, "")


class MedidoTest(PuntaTestCase):
    def medir(self, kwh_por_hora, dias=28, equipo=None):
        """`kwh_por_hora(dia, hora)` entrega el consumo entre las 18 y las 22."""
        equipo = equipo or self.equipo(name="Medido")
        carga = Importacion.objects.create(local=self.b["local"], archivo="a.csv")
        inicio = datetime(2026, 5, 4)  # lunes
        Measurement.objects.bulk_create(
            Measurement(product=equipo, value=kwh_por_hora(d, h), importacion=carga,
                        measured_at=inicio + timedelta(days=d, hours=h))
            for d in range(dias) for h in range(18, 22)
        )
        return demanda_en_horario(self.local(), 18, 22)

    def test_promedio_sobre_potencia_contratada(self):
        m = self.medir(lambda d, h: 2)  # 2 de 5 kW
        self.assertEqual((m["porcentaje"], m["dias_altos"], m["resultado"]), (40, 0, "PARCIAL"))

    def test_cinco_dias_habiles_sobre_85_por_ciento_es_presente(self):
        # 4,3 de 5 kW = 86 %, una hora al día
        cuatro = self.medir(lambda d, h: 4.3 if h == 18 and d < 4 else 0)
        self.assertEqual((cuatro["dias_altos"], cuatro["resultado"]), (4, "PARCIAL"))
        Measurement.objects.all().delete()
        cinco = self.medir(lambda d, h: 4.3 if h == 18 and d < 7 else 0, equipo=Product.objects.get(name="Medido"))
        self.assertEqual((cinco["dias_altos"], cinco["resultado"]), (5, "PRESENTE"))

    def test_no_opina_si_falta_un_equipo_o_faltan_dias(self):
        self.assertIsNone(self.medir(lambda d, h: 2, dias=10))
        Measurement.objects.all().delete()
        self.equipo(name="Sin lecturas")
        self.assertIsNone(self.medir(lambda d, h: 2, equipo=Product.objects.get(name="Medido")))


class PreciosPropiosTest(PuntaTestCase):
    def test_reemplazan_a_la_tarifa_cargada(self):
        # 720 kWh x 200 + 1.000 fijo + 5 kW x 10.000 = 195.000
        self.equipo(potencia_w=1000, uso="SIEMPRE")
        local = self.cambiar(precio_kwh_propio=200, cargo_fijo_propio=1000, precio_kw_propio=10000)
        self.assertEqual(costos.calcular(local).total, Decimal(195000))
        self.assertIsNone(punta.diferencia_mensual(local))

    def test_un_precio_que_falta_no_cuenta_como_cero(self):
        costo = costos.calcular(self.cambiar(precio_kwh_propio=200))
        self.assertIsNone(costo.potencia)
        self.assertIsNone(costo.fijo)

    def test_el_formulario_detecta_contradicciones(self):
        base = {"nombre": "X", "rubro": "TALLER", "comuna": "Santiago", "punta": "PRESENTE",
                "instalacion_declarada": "NO_SE", "distribuidora": "CGE", "opcion_tarifa": "BT3"}

        def errores(**datos):
            return LocalForm({**base, **datos}, user=self.b["user"]).errors

        self.assertFalse(errores())
        self.assertEqual(len(errores(tarifa=self.tarifa.pk)["tarifa"]), 2)
        self.assertIn("precio_kwh_propio", errores(precio_kw_propio="10000"))


class PantallasPuntaTest(PuntaTestCase):
    def setUp(self):
        self.client.force_login(self.b["user"])

    def test_no_se_ve_el_local_de_otra_empresa(self):
        url = reverse("locales:punta", args=[self.a["local"].pk])
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_se_abre_con_cualquier_tarifa_y_distribuidora(self):
        self.equipo(potencia_w=2000, uso="PROPIO", horas_dia=2, dias_semana=5)
        for opcion, _ in Local.OPCIONES:
            for distribuidora in ("ENEL", "EDELMAG", "NO_SE"):
                self.cambiar(opcion_tarifa=opcion, distribuidora=distribuidora)
                self.assertEqual(self.client.get(reverse("locales:punta", args=[self.b["local"].pk])).status_code, 200)

    def test_el_menu_recuerda_el_local_elegido(self):
        otro = Local.objects.create(organization=self.b["org"], nombre="Zeta", rubro="OTRO", comuna="Talca")
        self.client.get(reverse("dashboard"), {"local": otro.pk})
        self.assertRedirects(self.client.get(reverse("locales:ir_punta")), reverse("locales:punta", args=[otro.pk]))
        self.assertRedirects(self.client.get(reverse("mediciones:inicio")), reverse("mediciones:panel", args=[otro.pk]))
