"""Las pantallas abren y muestran lo que prometen."""
from django.urls import reverse
from django.utils import timezone

from dispositivos.models import Device, Measurement, Product, Zone
from dispositivos.test_empresas import EQUIPO, MEDIDOR, DosEmpresasTestCase


class PantallasTest(DosEmpresasTestCase):
    def test_todas_las_pantallas_abren(self):
        casos = [
            ("dashboard", None), ("zone_list", None), ("zone_create", None),
            ("zone_detail", "zone"), ("category_list", None), ("device_list", None),
            ("device_create", None), ("device_detail", "device"), ("device_update", "device"),
            ("device_delete", "device"), ("product_list", None), ("product_create", None),
            ("product_detail", "product"), ("product_update", "product"),
            ("product_delete", "product"), ("measurement_list", None), ("alert_list", None),
        ]
        for name, key in casos:
            with self.subTest(pantalla=name):
                url = self.url(name, self.b[key] if key else None)
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_sin_sesion_se_pide_iniciar_sesion(self):
        self.client.logout()
        response = self.client.get(self.url("dashboard"))
        self.assertRedirects(response, f"{reverse('login')}?next={self.url('dashboard')}")

    def test_un_filtro_invalido_no_rompe_la_pantalla(self):
        for name in ["dashboard", "device_list", "product_list", "measurement_list"]:
            with self.subTest(pantalla=name):
                response = self.client.get(
                    self.url(name), {"category": "x", "zone": "x", "device": "x", "product": "x"}
                )
                self.assertEqual(response.status_code, 200)

    def test_alertas_muestra_pendientes_y_permite_ver_todas(self):
        self.assertContains(self.client.get(self.url("alert_list")), "Vitrina Beta")
        self.client.post(self.url("resolve_event", self.b["event"]))
        self.assertNotContains(self.client.get(self.url("alert_list")), "Vitrina Beta")
        self.assertContains(self.client.get(self.url("alert_list"), {"show": "all"}), "Resuelta")

    def test_mediciones_se_filtran_por_producto(self):
        otro = Product.objects.create(
            name="Horno Beta", category=self.categoria, device=self.b["device"]
        )
        Measurement.objects.create(product=otro, value=1, unit="kWh", measured_at=timezone.now())
        response = self.client.get(self.url("measurement_list"), {"product": otro.pk})
        self.assertContains(response, "Horno Beta")
        self.assertNotContains(response, "Vitrina Beta")

    def test_crear_zona_la_asigna_a_la_empresa_propia(self):
        self.client.post(self.url("zone_create"), {"name": "Bodega"})
        self.assertEqual(Zone.objects.get(name="Bodega").organization, self.b["org"])

    def test_zona_repetida_muestra_error_en_vez_de_caerse(self):
        response = self.client.post(self.url("zone_create"), {"name": "Zona Beta"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Zone.objects.filter(name="Zona Beta").count(), 1)

    def test_serie_repetida_muestra_error_en_vez_de_caerse(self):
        datos = {"name": "Uno", "serial_number": "S-1", "zone": self.b["zone"].pk, **MEDIDOR}
        self.client.post(self.url("device_create"), datos)
        response = self.client.post(self.url("device_create"), {**datos, "name": "Dos"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Device.objects.filter(serial_number="S-1").count(), 1)

    def test_producto_sin_dispositivo_queda_en_la_empresa_y_avisa_si_repite_serie(self):
        datos = {"name": "Suelto", "serial_number": "P-1", "category": self.categoria.pk, **EQUIPO}
        self.client.post(self.url("product_create"), datos)
        self.assertEqual(Product.objects.get(name="Suelto").organization, self.b["org"])
        response = self.client.post(self.url("product_create"), {**datos, "name": "Copia"})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Product.objects.filter(name="Copia").exists())


class BorradoTest(DosEmpresasTestCase):
    def test_borrar_un_dispositivo_tambien_oculta_sus_datos(self):
        self.client.post(self.url("device_delete", self.b["device"]))
        self.assertFalse(Product.objects.filter(pk=self.b["product"].pk).exists())
        # Es un borrado lógico: el registro sigue en la base.
        self.assertTrue(Product.all_objects.filter(pk=self.b["product"].pk).exists())
        for name in ["dashboard", "measurement_list", "alert_list"]:
            with self.subTest(pantalla=name):
                self.assertNotContains(self.client.get(self.url(name)), "Vitrina Beta")

    def test_se_puede_reutilizar_la_serie_de_un_dispositivo_borrado(self):
        datos = {"name": "Uno", "serial_number": "S-1", "zone": self.b["zone"].pk, **MEDIDOR}
        self.client.post(self.url("device_create"), datos)
        Device.objects.get(name="Uno").delete()
        self.client.post(self.url("device_create"), {**datos, "name": "Dos"})
        self.assertTrue(Device.objects.filter(name="Dos").exists())
