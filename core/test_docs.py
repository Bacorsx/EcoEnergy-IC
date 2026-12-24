"""La documentación nombra modelos y pruebas: aquí se comprueba que sigan existiendo."""
import re

from django.apps import apps
from django.conf import settings
from django.test import SimpleTestCase

APPS = ["core", "usuarios", "dispositivos", "locales", "mediciones"]
DOCS = settings.BASE_DIR / "docs"


class DocumentacionTest(SimpleTestCase):
    def test_el_diagrama_tiene_los_mismos_modelos_y_relaciones(self):
        texto = (DOCS / "arquitectura.md").read_text(encoding="utf-8")
        lineas = re.findall(r"^    (\w+) (\|\||\|o)--o\{ (\w+) :", texto, re.M)
        dibujadas = {(padre, hijo, extremo == "|o") for padre, extremo, hijo in lineas}
        reales = {
            (campo.related_model.__name__, modelo.__name__, campo.null)
            for app in APPS for modelo in apps.get_app_config(app).get_models()
            for campo in modelo._meta.fields if campo.many_to_one
        }
        self.assertEqual(dibujadas, reales)

        for modelo, cuerpo in re.findall(r"^    (\w+) \{\n(.*?)^    \}", texto, re.M | re.S):
            campos = {c.name for app in APPS for m in apps.get_app_config(app).get_models()
                      if m.__name__ == modelo for c in m._meta.fields}
            with self.subTest(modelo=modelo):
                self.assertLessEqual({linea.split()[1] for linea in cuerpo.splitlines()}, campos)

    def test_las_pruebas_citadas_existen(self):
        citadas = set(re.findall(r"`(test_\w+)`", (DOCS / "requisitos.md").read_text(encoding="utf-8")))
        existentes = set()
        for app in APPS:
            for ruta in (settings.BASE_DIR / app).glob("test*.py"):
                existentes |= set(re.findall(r"def (test_\w+)", ruta.read_text(encoding="utf-8")))
        self.assertTrue(citadas)
        self.assertEqual(citadas - existentes, set())
