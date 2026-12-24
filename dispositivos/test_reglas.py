"""Cuándo una regla de rango genera una alerta."""
from django.utils import timezone

from dispositivos.models import Measurement
from dispositivos.test_empresas import DosEmpresasTestCase


class ReglasTest(DosEmpresasTestCase):
    def alertas(self, value, unit="kWh"):
        measurement = Measurement.objects.create(
            product=self.b["product"], value=value, unit=unit, measured_at=timezone.now()
        )
        return measurement.alert_events.count()

    def test_el_rango_incluye_sus_limites(self):
        self.assertEqual([self.alertas(v) for v in (0.9, 1, 5, 5.1)], [0, 1, 1, 0])

    def test_otra_unidad_no_genera_alerta(self):
        self.assertEqual(self.alertas(2, unit="kW"), 0)

    def test_una_regla_inactiva_no_genera_alerta(self):
        self.b["rule"].estado = "INACTIVO"
        self.b["rule"].save()
        self.assertEqual(self.alertas(2), 0)

    def test_una_regla_borrada_no_genera_alerta(self):
        self.b["rule"].delete()
        self.assertEqual(self.alertas(2), 0)
