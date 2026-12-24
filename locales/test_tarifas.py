import shutil
import tempfile
from datetime import date, timedelta
from decimal import Decimal
from importlib import import_module
from io import StringIO
from pathlib import Path

from django.apps import apps
from django.core.management import CommandError, call_command
from django.test import TestCase
from django.urls import reverse

from locales import punta, tarifas
from locales.forms import LocalForm
from locales.models import Local, Tarifa
from locales.tests import LocalTestCase


def tarifa(distribuidora, comuna, codigo, red, **otros):
    return Tarifa.objects.get(distribuidora=distribuidora, comuna=comuna, codigo=codigo, red=red, **otros)


class DatosCargadosTest(TestCase):
    def test_valores_leidos_a_mano_en_los_pliegos(self):
        # fijo, energía, transporte, potencia presente y parcial, con IVA
        casos = [
            (("ENEL", "Santiago", "BT2", "AEREA"), "738.100 162.041 20.489 21818.930 12486.000"),
            (("ENEL_COLINA", "Colina", "BT2", "AEREA"), "1263.150 175.423 20.489 35180.080 23968.470"),
            (("EEPA", "Puente Alto", "BT3", "UNICA"), "2132.261 162.619 20.489 33992.963 23179.281"),
            (("CRELL", "Fresia", "BT2", "SUBTERRANEA"), "2882.385 125.748 31.335 97478.997 61464.310"),
            (("SOCOEPA", "Panguipulli", "BT2", "UNICA"), "3858.630 120.400 31.340 30427.640 21612.770"),
            (("COELCHA", "Yumbel", "BT2", "UNICA"), "5305.568 160.117 31.512 83945.982 75212.167"),
            (("CGE", "Chillán", "BT2", "BT_SUB"), "1080.410 157.744 31.512 42439.800 28964.100"),
            (("EDELMAG", "Porvenir", "BT2", "UNICA"), "1971.580 109.040 0 26586.400 17948.000"),
        ]
        for clave, esperado in casos:
            with self.subTest(clave=clave):
                t = tarifa(*clave)
                leido = [t.cargo_fijo, t.energia, t.transporte, t.potencia_presente, t.potencia_parcial]
                self.assertEqual(leido, [Decimal(v) for v in esperado.split()])

    def test_bt1_suma_la_potencia_dentro_del_kwh(self):
        # EEPA: 162,619 energía + 35,588 compras de potencia + 46,777 distribución = 244,984
        t = tarifa("EEPA", "Puente Alto", "BT1", "UNICA")
        self.assertEqual((t.energia, t.potencia_presente), (Decimal("244.984"), 0))
        # CGE: 157,744 energía + 31,502 compras de potencia + 66,987 distribución (tramo 6) = 256,233
        self.assertEqual(tarifa("CGE", "Chillán", "BT1", "BT_SUB").energia, Decimal("256.233"))

    def test_todas_tienen_fuente_y_precios_posibles(self):
        self.assertEqual(Tarifa.objects.values("distribuidora").distinct().order_by().count(), 23)
        for t in Tarifa.objects.all():
            self.assertTrue(t.fuente_url.startswith("https://"), t)
            # El menor es el de CGE en Mejillones: 31,913 de energía y 30,420 de transporte.
            self.assertTrue(60 < t.precio_kwh < 400, t)


class CargadorTest(LocalTestCase):
    def setUp(self):
        self.carpeta = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.carpeta)
        for nombre in ("tarifas.csv", "fuentes.csv"):
            shutil.copy(tarifas.DATOS / nombre, self.carpeta)

    def cambiar(self, nombre, antes, despues):
        ruta = self.carpeta / nombre
        texto = ruta.read_text(encoding="utf-8")
        self.assertIn(antes, texto)
        ruta.write_text(texto.replace(antes, despues, 1), encoding="utf-8")

    def cargar(self, *args):
        salida = StringIO()
        call_command("cargar_tarifas", self.carpeta, *args, stdout=salida)
        return salida.getvalue()

    def test_repetir_la_carga_no_duplica(self):
        antes = Tarifa.objects.count()
        self.assertIn("0 tarifas nuevas, 0 corregidas y 0 locales", self.cargar())
        self.assertEqual(Tarifa.objects.count(), antes)

    def test_un_pliego_nuevo_mueve_los_locales_y_conserva_el_anterior(self):
        self.cambiar("fuentes.csv", "ENEL,2026-12-01", f"ENEL,{date.today() - timedelta(days=1)}")
        self.cargar()
        local = Local.objects.get(pk=self.b["local"].pk)
        self.assertNotEqual(local.tarifa, self.tarifa)
        self.assertEqual((local.tarifa.comuna, local.tarifa.red), ("Santiago", "AEREA"))
        self.assertTrue(Tarifa.objects.filter(pk=self.tarifa.pk).exists())
        self.assertNotIn(self.tarifa, Tarifa.objects.vigentes())

    def test_una_tarifa_futura_no_se_usa_todavia(self):
        self.cambiar("fuentes.csv", "ENEL,2026-12-01", f"ENEL,{date.today() + timedelta(days=9)}")
        self.cargar()
        self.assertEqual(Local.objects.get(pk=self.b["local"].pk).tarifa, self.tarifa)
        self.assertIn(self.tarifa, Tarifa.objects.vigentes())

    def test_un_archivo_con_errores_no_carga_nada(self):
        fila = "ENEL,Santiago,,AEREA,BT2,738.100,162.041"
        malas = ["ENEL,Santiago,,AEREA,BT2,738.100,NaN", "ENEL,Santiago,,AEREA,BT2,738.100,-1",
                 "ENEL,Santiago,,AEREA,BT2,738.100,x", "OTRO,Santiago,,AEREA,BT2,738.100,162.041",
                 "ENEL,Santiago,,SUBTERRANEA,BT2,738.100,162.041"]
        antes = Tarifa.objects.count()
        for mala in malas:
            with self.subTest(mala=mala):
                shutil.copy(tarifas.DATOS / "tarifas.csv", self.carpeta)
                self.cambiar("tarifas.csv", fila, mala)
                with self.assertRaisesMessage(CommandError, "Línea"):
                    self.cargar()
        self.assertEqual(Tarifa.objects.count(), antes)

    def test_la_migracion_conserva_los_locales_que_usaban_la_tarifa_anterior(self):
        Local.objects.filter(pk=self.b["local"].pk).update(comuna="nunoa")
        Tarifa.objects.exclude(pk=self.tarifa.pk).hard_delete()
        Tarifa.objects.update(distribuidora="Enel", sector="Santiago, red aérea", comuna="", red="")
        import_module("locales.migrations.0006_cargar_tarifas").cargar(apps, None)
        a, b = Local.objects.get(pk=self.a["local"].pk), Local.objects.get(pk=self.b["local"].pk)
        self.assertEqual((a.tarifa_id, a.tarifa.distribuidora, a.tarifa.comuna), (self.tarifa.pk, "ENEL", "Santiago"))
        self.assertEqual((b.comuna, b.tarifa.comuna, b.tarifa.codigo), ("Ñuñoa", "Ñuñoa", "BT2"))


class ElegirTarifaTest(LocalTestCase):
    def setUp(self):
        self.client.force_login(self.b["user"])

    def form(self, **datos):
        base = {"nombre": "X", "rubro": "TALLER", "comuna": "Santiago", "punta": "PRESENTE",
                "instalacion_declarada": "NO_SE", "distribuidora": "NO_SE", "opcion_tarifa": "NO_SE"}
        return LocalForm({**base, **datos}, user=self.b["user"])

    def test_reconoce_la_comuna_sin_tildes(self):
        form = self.form(comuna=" nunoa ")
        self.assertTrue(form.is_valid())
        self.assertEqual(form.cleaned_data["comuna"], "Ñuñoa")

    def test_acepta_una_comuna_que_no_esta_en_la_lista(self):
        form = self.form(comuna="Juan Fernández")
        self.assertTrue(form.is_valid())
        self.assertEqual(form.cleaned_data["comuna"], "Juan Fernández")

    def test_si_hay_una_sola_tarifa_posible_la_elige(self):
        form = self.form(comuna="Puente Alto", distribuidora="EEPA", opcion_tarifa="BT3")
        self.assertTrue(form.is_valid())
        self.assertEqual(form.cleaned_data["tarifa"], tarifa("EEPA", "Puente Alto", "BT3", "UNICA"))

    def test_si_hay_varias_redes_no_adivina(self):
        form = self.form(distribuidora="ENEL", opcion_tarifa="BT2")
        self.assertTrue(form.is_valid())
        self.assertIsNone(form.cleaned_data["tarifa"])

    def test_la_tarifa_completa_la_distribuidora_y_el_tipo(self):
        form = self.form(tarifa=self.tarifa.pk)
        self.assertTrue(form.is_valid())
        self.assertEqual((form.cleaned_data["distribuidora"], form.cleaned_data["opcion_tarifa"]), ("ENEL", "BT2"))

    def test_rechaza_la_tarifa_de_otra_comuna(self):
        self.assertEqual(self.form(comuna="Maipú", tarifa=self.tarifa.pk).errors["tarifa"],
                         ["Esa tarifa no es de tu comuna. Elige otra."])

    def test_dos_locales_de_la_misma_comuna_pueden_tener_otra_distribuidora(self):
        # Osorno tiene Saesa y Luz Osorno: decide la dirección, y la confirma la boleta.
        for empresa, direccion in (("SAESA", "Calle 1"), ("LUZ_OSORNO", "Calle 2")):
            t = Tarifa.objects.filter(distribuidora=empresa, comuna="Osorno", codigo="BT2").first()
            form = self.form(nombre=empresa, comuna="osorno", direccion=direccion, tarifa=t.pk)
            self.assertTrue(form.is_valid(), form.errors)
            self.assertEqual(form.save().tarifa.distribuidora, empresa)

    def test_opciones_en_json(self):
        datos = self.client.get(reverse("locales:tarifa_opciones"), {"comuna": "puente alto"}).json()
        self.assertEqual({e["codigo"] for e in datos["empresas"]}, {"CGE", "EEPA"})
        self.assertEqual({t["codigo"] for t in datos["tarifas"]}, {"BT1", "BT2", "BT3"})
        self.assertEqual(self.client.get(reverse("locales:tarifa_opciones")).json(), {"empresas": [], "tarifas": []})

    def test_la_pantalla_abre_en_todas_las_comunas(self):
        url = reverse("locales:tarifas")
        self.assertContains(self.client.get(url), "Tarifas en Santiago")
        self.assertContains(self.client.get(url, {"comuna": "Talca"}), "Sector STxE-7-S1")
        self.assertContains(self.client.get(url, {"comuna": "Atlantis"}), "No conocemos")
        self.assertContains(self.client.get(url, {"comuna": "<script>"}), "&lt;script&gt;")
        self.client.logout()
        self.assertEqual(self.client.get(url).status_code, 302)

    def test_porvenir_y_cabo_de_hornos_estan_exentas_de_iva(self):
        url = reverse("locales:tarifas")
        for comuna, exenta in (("Porvenir", True), ("Cabo de Hornos", True), ("Punta Arenas", False)):
            with self.subTest(comuna=comuna):
                response = self.client.get(url, {"comuna": comuna})
                (self.assertContains if exenta else self.assertNotContains)(response, "exenta por ley")
                (self.assertNotContains if exenta else self.assertContains)(response, "Con IVA")

    def test_dos_sectores_de_cge_en_la_misma_comuna_no_se_adivinan(self):
        form = self.form(comuna="Peñaflor", distribuidora="CGE", opcion_tarifa="BT2")
        self.assertTrue(form.is_valid())
        self.assertIsNone(form.cleaned_data["tarifa"])

    def test_no_muestra_locales_de_otra_empresa(self):
        response = self.client.get(reverse("locales:tarifas"), {"comuna": "Santiago"})
        self.assertContains(response, "Local Beta")
        self.assertNotContains(response, "Alfa")

    def test_avisa_si_podria_ser_un_sistema_aislado(self):
        local = self.b["local"]
        self.assertFalse(punta.sistema_por_confirmar(local))
        local.tarifa = Tarifa.objects.filter(distribuidora="SAESA", comuna="Cochamó").first()
        self.assertTrue(punta.sistema_por_confirmar(local))
