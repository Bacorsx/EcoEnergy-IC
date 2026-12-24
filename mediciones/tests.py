from datetime import datetime, time, timedelta
from decimal import Decimal
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.urls import reverse

from dispositivos.models import Alert, Measurement, Product, ProductAlert, ProductAlertEvent
from locales.models import Horario, Local
from locales.tests import LocalTestCase
from mediciones import analisis, importador
from mediciones.importador import ErrorDeImportacion
from mediciones.management.commands.evaluar_deteccion import evaluar
from mediciones.models import Importacion
from usuarios import cuentas

LUNES = datetime(2026, 11, 2)


def serie(dias, valor=1.0, inicio=LUNES):
    return [(inicio + timedelta(hours=h), valor) for h in range(dias * 24)]


class MedicionTestCase(LocalTestCase):
    def cargadas(self):
        """Los datos base ya incluyen mediciones sueltas: aquí solo cuentan las de un archivo."""
        return Measurement.all_objects.filter(importacion__isnull=False)

    def setUp(self):
        self.local = self.b["local"]
        self.vitrina = self.equipo(name="Vitrina", potencia_w=1000, uso="SIEMPRE")
        self.client.force_login(self.b["user"])

    def csv(self, *filas, cabecera="fecha_hora,equipo,kwh"):
        return "\n".join([cabecera, *filas]).encode()

    def importar(self, contenido, **opciones):
        lecturas = importador.leer_csv(contenido, self.local)
        return importador.guardar(lecturas, self.local, self.b["user"], "datos.csv", **opciones)

    def importar_serie(self, lecturas, nombre="Vitrina", **opciones):
        return self.importar(self.csv(*(f"{f:%Y-%m-%d %H:%M},{nombre},{v}" for f, v in lecturas)), **opciones)

    def error(self, contenido):
        with self.assertRaises(ErrorDeImportacion) as caso:
            self.importar(contenido)
        self.assertFalse(self.cargadas().exists())
        return " ".join(caso.exception.errores)


class ImportarTest(MedicionTestCase):
    def test_guarda_la_hora_y_los_kwh(self):
        carga, avisos = self.importar(self.csv("2026-11-02 08:00,Vitrina,0.25"))
        m = self.cargadas().get()
        self.assertEqual((m.product, m.measured_at, m.value, m.unit), (self.vitrina, datetime(2026, 11, 2, 8), 0.25, "kWh"))
        self.assertEqual((carga.nuevas, carga.repetidas, avisos), (1, 0, []))

    def test_acepta_el_csv_de_excel_en_espanol(self):
        self.vitrina.name = "Vitrina lácteos"
        self.vitrina.save()
        self.importar("fecha_hora;equipo;kwh\r\n02-11-2026 08:00;vitrina LÁCTEOS;1.000,5\r\n".encode("cp1252"))
        self.assertEqual(self.cargadas().get().value, 1000.5)

    def test_subir_dos_veces_el_mismo_archivo_no_duplica(self):
        archivo = self.csv("2026-11-02 08:00,Vitrina,0.25")
        self.importar(archivo)
        carga, _ = self.importar(archivo)
        self.assertEqual((carga.nuevas, carga.repetidas), (0, 1))
        self.assertEqual(self.cargadas().count(), 1)

    def test_no_reemplaza_en_silencio_un_valor_distinto(self):
        self.importar(self.csv("2026-11-02 08:00,Vitrina,0.25"))
        with self.assertRaises(ErrorDeImportacion):
            self.importar(self.csv("2026-11-02 08:00,Vitrina,0.9", "2026-11-02 09:00,Vitrina,0.1"))
        self.assertEqual(self.cargadas().get().value, 0.25)

    def test_una_fila_mala_impide_guardar_todo_y_dice_cual_es(self):
        self.assertIn("Fila 3", self.error(self.csv("2026-11-02 08:00,Vitrina,1", "2026-11-02 09:00,Vitrina,mucho")))

    def test_rechaza_valores_imposibles(self):
        casos = {
            "2026-11-02 08:00,Vitrina,-1": "negativo", "2026-11-02 08:00,Vitrina,nan": "no es un número",
            "2026-11-02 08:00,Vitrina,inf": "no es un número", "2026-11-02 08:00,Vitrina,": "no es un número",
            "2026-11-02 08:15,Vitrina,1": "hora exacta", "ayer,Vitrina,1": "fecha",
            "2099-01-01 08:00,Vitrina,1": "futuro", "2026-11-02 08:00,Otro,1": "no existe",
            "2026-11-02 08:00,Vitrina": "tres columnas",
        }
        for fila, motivo in casos.items():
            with self.subTest(fila):
                self.assertIn(motivo, self.error(self.csv(fila)))

    def test_rechaza_archivos_que_no_sirven(self):
        self.assertIn("primera fila", self.error(b"hola"))
        self.assertIn("no tiene lecturas", self.error(self.csv()))
        self.assertIn("primera fila", self.error(b""))
        self.assertIn("No se pudo leer", self.error(b"\x00\xff\x00"))
        self.assertIn("2 MB", self.error(b"a" * (importador.MAX_BYTES + 1)))

    def test_rechaza_horas_repetidas_y_nombres_ambiguos(self):
        fila = "2026-11-02 08:00,Vitrina,1"
        self.assertIn("repite", self.error(self.csv(fila, fila)))
        self.equipo(name="vitrina")
        self.assertIn("más de un equipo", self.error(self.csv(fila)))

    def test_no_encuentra_equipos_de_otra_empresa(self):
        Product.objects.create(name="Ajeno", category=self.categoria, organization=self.a["org"], local=self.a["local"])
        self.assertIn("no existe", self.error(self.csv("2026-11-02 08:00,Ajeno,1")))

    def test_avisa_si_el_consumo_supera_la_potencia(self):
        _, avisos = self.importar(self.csv("2026-11-02 08:00,Vitrina,250"))
        self.assertIn("Wh", avisos[0])

    def test_la_carga_tambien_evalua_las_alertas_por_rango(self):
        alerta = Alert.objects.create(severity="ALTO")
        ProductAlert.objects.create(product=self.vitrina, alert=alerta, range_min=0.8, range_max=9, unit="kWh")
        self.importar(self.csv("2026-11-02 08:00,Vitrina,0.9", "2026-11-02 09:00,Vitrina,0.1"))
        self.assertEqual(ProductAlertEvent.objects.filter(measurement__importacion__isnull=False).count(), 1)


class LineaBaseTest(LocalTestCase):
    def evaluar(self, lecturas, dia):
        return analisis.evaluar(lecturas, lambda f: True, LUNES + timedelta(days=dia))

    def test_no_opina_sin_cinco_dias_parecidos(self):
        puntos = self.evaluar(serie(6), 0)
        self.assertIsNone(puntos[4 * 24].base)
        self.assertEqual(puntos[5 * 24].base, 1.0)

    def test_calculo_a_mano(self):
        # Historia 1,0 1,1 1,2 1,3 1,4: mediana 1,2; desviaciones 0,2 0,1 0 0,1 0,2 -> MAD 0,1
        # tolerancia = mayor entre 3 x 0,1 x 1,4826 = 0,44478 y 25 % de 1,2 = 0,30
        centro, tolerancia = analisis.referencia([1.0, 1.1, 1.2, 1.3, 1.4])
        self.assertEqual(centro, 1.2)
        self.assertAlmostEqual(tolerancia, 0.44478, places=5)

    def test_el_futuro_no_cambia_lo_ya_evaluado(self):
        antes = self.evaluar(serie(10), 6)
        despues = self.evaluar(serie(10) + serie(10, 9.0, LUNES + timedelta(days=10)), 6)
        self.assertEqual([p.base for p in antes], [p.base for p in despues[: len(antes)]])

    def test_agrupa_horas_seguidas_y_calcula_el_exceso(self):
        lecturas = serie(10)
        for h in (228, 229, 230):  # día 10, de 12:00 a 15:00
            lecturas[h] = (lecturas[h][0], 3.0)
        evento, = analisis.agrupar(self.evaluar(lecturas, 9), precio_kwh=Decimal(100))
        self.assertEqual((evento.tipo, evento.horas, evento.diferencia), ("ALTO", 3, 6.0))
        self.assertEqual(evento.costo, Decimal(600))
        self.assertEqual(evento.fin, LUNES + timedelta(days=9, hours=15))

    def test_ignora_una_hora_aislada_y_no_une_a_traves_de_un_hueco(self):
        lecturas = serie(10)
        for h in (228, 230):
            lecturas[h] = (lecturas[h][0], 3.0)
        self.assertEqual(analisis.agrupar(self.evaluar(lecturas, 9)), [])
        del lecturas[229]
        self.assertEqual(analisis.agrupar(self.evaluar(lecturas, 9)), [])

    def test_un_equipo_apagado_es_bajo_y_no_suma_costo(self):
        lecturas = serie(10)
        for h in (228, 229):
            lecturas[h] = (lecturas[h][0], 0.0)
        evento, = analisis.agrupar(self.evaluar(lecturas, 9), precio_kwh=Decimal(100))
        self.assertEqual((evento.tipo, evento.costo), ("BAJO", None))

    def test_no_compara_dias_con_distinto_horario(self):
        self.abrir(range(6), time(8), time(20))  # domingo cerrado
        clase = analisis.tipo_de_dia(Local.objects.get(pk=self.b["local"].pk))
        self.assertEqual(clase(LUNES), clase(LUNES + timedelta(days=5)))
        self.assertNotEqual(clase(LUNES), clase(LUNES + timedelta(days=6)))

    def test_encuentra_las_fallas_insertadas_en_datos_simulados(self):
        r = evaluar(range(5))
        self.assertGreater(r["cobertura"], 0.9)
        self.assertGreater(r["precision"], 0.9)
        # Una falla mucho más leve debe costarle: si no, la evaluación no mide nada
        self.assertLess(evaluar(range(5), 0.1)["cobertura"], 0.5)


class CompararTest(MedicionTestCase):
    def test_medido_contra_ficha(self):
        # Ficha: 1 kW x 720 h = 720 kWh. Medido: 0,5 kWh cada hora x 720 = 360 kWh -> -50 %
        self.importar_serie(serie(28, 0.5))
        fila, = analisis.analizar(self.local).comparacion
        self.assertEqual((fila.cobertura, fila.medido, fila.estimado, fila.diferencia), (100, 360, 720, -50))

    def test_no_proyecta_con_pocas_lecturas(self):
        self.importar_serie(serie(10))
        fila, = analisis.analizar(self.local).comparacion
        self.assertEqual((fila.cobertura, fila.medido), (35, None))

    def test_ignora_mediciones_sueltas_del_administrador(self):
        Measurement.objects.create(product=self.vitrina, value=70, unit="°C", measured_at=LUNES)
        self.assertEqual(analisis.analizar(self.local).puntos, {})


class PantallasTest(MedicionTestCase):
    def test_carga_desde_el_formulario_y_muestra_el_cambio(self):
        lecturas = serie(35, 0.5)
        for h in range(800, 806):
            lecturas[h] = (lecturas[h][0], 1.0)
        filas = self.csv(*(f"{f:%Y-%m-%d %H:%M},Vitrina,{v}" for f, v in lecturas))
        r = self.client.post(reverse("mediciones:cargar", args=[self.local.pk]),
                             {"archivo": SimpleUploadedFile("a.csv", filas)}, follow=True)
        self.assertContains(r, "Se guardaron 840 lecturas")
        # 6 h x 0,5 kWh = 3 kWh x 183,441 = $550
        self.assertContains(r, "$550")
        # La hora 800 de 840 cae en la última de las cuatro semanas
        self.assertContains(r, f"?equipo={self.vitrina.pk}&semana=3#grafico")
        self.assertNotContains(r, "Datos simulados")

    def test_un_archivo_malo_muestra_la_fila(self):
        r = self.client.post(reverse("mediciones:cargar", args=[self.local.pk]),
                             {"archivo": SimpleUploadedFile("a.csv", self.csv("x,Vitrina,1"))})
        self.assertContains(r, "Fila 2")

    def test_rotula_los_datos_simulados(self):
        self.importar_serie(serie(6), simulada=True)
        self.assertContains(self.client.get(reverse("mediciones:panel", args=[self.local.pk])), "Datos simulados")

    def test_parametros_extranos_no_rompen_la_pantalla(self):
        self.importar_serie(serie(6))
        url = reverse("mediciones:panel", args=[self.local.pk])
        for consulta in ("?equipo=x&semana=y", "?equipo=999&semana=99", "?equipo=²&semana=-1", "?semana=0"):
            with self.subTest(consulta):
                self.assertEqual(self.client.get(url + consulta).status_code, 200)

    def test_pantallas_sin_lecturas(self):
        for ruta in ("panel", "cargar", "plantilla"):
            self.assertEqual(self.client.get(reverse(f"mediciones:{ruta}", args=[self.local.pk])).status_code, 200)

    def test_eliminar_una_carga_borra_solo_sus_lecturas(self):
        carga, _ = self.importar(self.csv("2026-11-02 08:00,Vitrina,1"))
        self.importar(self.csv("2026-11-02 09:00,Vitrina,1"))
        self.client.post(reverse("mediciones:eliminar", args=[carga.pk]))
        self.assertEqual(self.cargadas().get().measured_at.hour, 9)

    def test_otra_empresa_no_ve_ni_modifica_nada(self):
        carga, _ = self.importar(self.csv("2026-11-02 08:00,Vitrina,1"))
        self.client.force_login(self.a["user"])
        for ruta in ("panel", "cargar", "plantilla"):
            self.assertEqual(self.client.get(reverse(f"mediciones:{ruta}", args=[self.local.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("mediciones:eliminar", args=[carga.pk])).status_code, 404)
        self.assertTrue(Importacion.objects.filter(pk=carga.pk).exists())

    def test_pide_iniciar_sesion(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse("mediciones:panel", args=[self.local.pk])).status_code, 302)

    def test_eliminar_la_cuenta_borra_tambien_las_lecturas(self):
        self.importar(self.csv("2026-11-02 08:00,Vitrina,1"))
        self.assertEqual(len(cuentas.datos_de(self.b["user"])["empresa"]["cargas_de_lecturas"]), 1)
        type(self.b["user"]).objects.filter(organization=self.b["org"]).exclude(pk=self.b["user"].pk).delete()
        cuentas.eliminar(self.b["user"])
        self.assertFalse(Importacion.objects.exists() or self.cargadas().exists())

    def test_local_de_ejemplo(self):
        with mock.patch("sys.stdout"):
            call_command("crear_ejemplo", self.b["user"].username)
        local = Local.objects.get(nombre="Minimarket simulado")
        resultado = analisis.analizar(local)
        self.assertTrue(resultado.simulado and resultado.eventos)
        self.assertEqual(Horario.objects.filter(local=local).count(), 7)
