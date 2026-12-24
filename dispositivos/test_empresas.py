"""Una empresa no puede ver ni modificar los datos de otra."""
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from core.models import Organization
from dispositivos.models import (
    Alert, Category, Device, Measurement, Product, ProductAlert, ProductAlertEvent, Zone,
)

User = get_user_model()

# Campos que el navegador siempre envía
MEDIDOR = {"tipo": "ENCHUFE", "admite_motores": "NO_SE"}
EQUIPO = {"cantidad": 1, "factor_uso": 100, "uso": "HORARIO", "sello_sec": "NO_SE"}


class DosEmpresasTestCase(TestCase):
    """Crea dos empresas, cada una con su zona, dispositivo, producto y alerta."""

    @classmethod
    def setUpTestData(cls):
        cls.categoria = Category.objects.create(name="Categoría de prueba")
        cls.alerta = Alert.objects.create(severity="ALTO", message="Consumo alto")
        cls.a = cls.crear_empresa("Alfa")
        cls.b = cls.crear_empresa("Beta")

    @classmethod
    def crear_empresa(cls, nombre):
        org = Organization.objects.create(name=nombre)
        user = User.objects.create(username=f"persona_{nombre.lower()}", organization=org)
        zone = Zone.objects.create(name=f"Zona {nombre}", organization=org)
        device = Device.objects.create(name=f"Medidor {nombre}", organization=org, zone=zone)
        product = Product.objects.create(
            name=f"Vitrina {nombre}", category=cls.categoria, device=device
        )
        rule = ProductAlert.objects.create(
            product=product, alert=cls.alerta, range_min=1, range_max=5, unit="kWh"
        )
        measurement = Measurement.objects.create(
            product=product, value=2, unit="kWh", measured_at=timezone.now()
        )
        event = ProductAlertEvent.objects.get(measurement=measurement)
        return {
            "org": org, "user": user, "zone": zone, "device": device,
            "product": product, "rule": rule, "measurement": measurement, "event": event,
        }

    def setUp(self):
        self.client.force_login(self.b["user"])

    def url(self, name, obj=None):
        return reverse(f"dispositivos:{name}", args=[obj.pk] if obj else [])


class AislamientoLecturaTest(DosEmpresasTestCase):
    def test_los_listados_solo_muestran_lo_propio(self):
        for name in [
            "dashboard", "device_list", "product_list", "zone_list",
            "measurement_list", "alert_list", "device_create", "product_create",
        ]:
            with self.subTest(pantalla=name):
                response = self.client.get(self.url(name))
                self.assertEqual(response.status_code, 200)
                self.assertNotContains(response, "Alfa")

    def test_los_listados_si_muestran_lo_propio(self):
        for name in ["dashboard", "device_list", "product_list", "measurement_list", "alert_list"]:
            with self.subTest(pantalla=name):
                self.assertContains(self.client.get(self.url(name)), "Beta")

    def test_abrir_un_registro_ajeno_responde_404(self):
        casos = [
            ("device_detail", "device"), ("device_update", "device"), ("device_delete", "device"),
            ("product_detail", "product"), ("product_update", "product"),
            ("product_delete", "product"), ("zone_detail", "zone"),
        ]
        for name, key in casos:
            with self.subTest(pantalla=name):
                self.assertEqual(self.client.get(self.url(name, self.a[key])).status_code, 404)

    def test_las_categorias_cuentan_solo_productos_propios(self):
        response = self.client.get(self.url("category_list"))
        categoria = response.context["categories"].get(pk=self.categoria.pk)
        self.assertEqual(categoria.product_count, 1)

    def test_usuario_sin_empresa_no_ve_datos(self):
        self.client.force_login(User.objects.create(username="sin_empresa"))
        response = self.client.get(self.url("device_list"))
        self.assertNotContains(response, "Alfa")
        self.assertNotContains(response, "Beta")

    def test_superusuario_ve_todas_las_empresas(self):
        self.client.force_login(User.objects.create(username="admin", is_superuser=True))
        response = self.client.get(self.url("device_list"))
        self.assertContains(response, "Alfa")
        self.assertContains(response, "Beta")


class AislamientoEscrituraTest(DosEmpresasTestCase):
    def test_no_se_puede_borrar_un_dispositivo_ajeno(self):
        response = self.client.post(self.url("device_delete", self.a["device"]))
        self.assertEqual(response.status_code, 404)
        self.assertTrue(Device.objects.filter(pk=self.a["device"].pk).exists())

    def test_no_se_puede_borrar_un_producto_ajeno(self):
        response = self.client.post(self.url("product_delete", self.a["product"]))
        self.assertEqual(response.status_code, 404)
        self.assertTrue(Product.objects.filter(pk=self.a["product"].pk).exists())

    def test_no_se_puede_resolver_una_alerta_ajena(self):
        response = self.client.post(self.url("resolve_event", self.a["event"]))
        self.assertEqual(response.status_code, 404)
        self.a["event"].refresh_from_db()
        self.assertFalse(self.a["event"].is_resolved)

    def test_no_se_puede_crear_un_dispositivo_en_una_zona_ajena(self):
        self.client.post(self.url("device_create"), {
            "name": "Intruso", "zone": self.a["zone"].pk, "organization": self.a["org"].pk, **MEDIDOR,
        })
        self.assertFalse(Device.objects.filter(name="Intruso").exists())

    def test_no_se_puede_tomar_un_producto_ajeno(self):
        Product.objects.filter(pk=self.a["product"].pk).update(device=None)
        self.client.post(self.url("device_update", self.b["device"]), {
            "name": "Medidor Beta", "zone": self.b["zone"].pk,
            "organization": self.b["org"].pk, "products": [self.a["product"].pk], **MEDIDOR,
        })
        self.a["product"].refresh_from_db()
        self.assertIsNone(self.a["product"].device_id)

    def test_no_se_puede_mover_un_producto_a_un_dispositivo_ajeno(self):
        self.client.post(self.url("product_update", self.b["product"]), {
            "name": "Vitrina Beta", "category": self.categoria.pk, "device": self.a["device"].pk, **EQUIPO,
        })
        self.b["product"].refresh_from_db()
        self.assertEqual(self.b["product"].device, self.b["device"])

    def test_el_dispositivo_nuevo_queda_en_la_empresa_de_quien_lo_crea(self):
        self.client.post(self.url("device_create"), {
            "name": "Nuevo", "zone": self.b["zone"].pk, "organization": self.a["org"].pk, **MEDIDOR,
        })
        self.assertEqual(Device.objects.get(name="Nuevo").organization, self.b["org"])
