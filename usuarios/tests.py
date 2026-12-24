from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils.crypto import get_random_string

from core.models import Organization
from dispositivos.models import Product
from dispositivos.test_empresas import DosEmpresasTestCase
from locales.models import Local

User = get_user_model()


class RegistroTest(TestCase):
    def registrar(self, **cambios):
        clave = get_random_string(16)
        datos = {
            "username": "duena", "email": "duena@example.com",
            "organization_name": "Panadería Uno", "password1": clave, "password2": clave,
            "acepta_privacidad": "on",
        }
        return self.client.post(reverse("signup"), {**datos, **cambios})

    def test_crea_usuario_y_empresa_e_inicia_sesion(self):
        response = self.registrar()
        self.assertRedirects(response, reverse("dashboard"))
        self.assertEqual(User.objects.get().organization.name, "Panadería Uno")
        self.assertIn("_auth_user_id", self.client.session)

    def test_guarda_cuando_se_acepto_la_politica_de_privacidad(self):
        self.registrar()
        self.assertIsNotNone(User.objects.get().privacidad_aceptada_en)

    def test_no_guarda_datos_sin_autorizacion(self):
        self.registrar(acepta_privacidad="")
        self.assertFalse(User.objects.exists())

    def test_rechaza_una_contrasena_debil(self):
        response = self.registrar(password1="1", password2="1")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.exists())

    def test_rechaza_contrasenas_distintas(self):
        self.registrar(password2=get_random_string(16))
        self.assertFalse(User.objects.exists())

    def test_rechaza_el_nombre_de_una_empresa_existente_aunque_este_borrada(self):
        Organization.objects.create(name="Panadería Uno").delete()
        response = self.registrar()
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.exists())


class UsuarioTest(TestCase):
    def test_un_usuario_borrado_no_puede_iniciar_sesion(self):
        clave = get_random_string(16)
        user = User.objects.create_user("ana", password=clave)
        user.delete()
        self.assertFalse(self.client.login(username="ana", password=clave))


class DatosPropiosTest(DosEmpresasTestCase):
    def setUp(self):
        super().setUp()
        self.clave = get_random_string(16)
        self.b["user"].set_password(self.clave)
        self.b["user"].save()
        self.client.force_login(self.b["user"])

    def test_la_politica_de_privacidad_es_publica(self):
        self.client.logout()
        self.assertContains(self.client.get(reverse("privacidad")), "Ley 19.628")

    def test_la_descarga_solo_incluye_lo_propio(self):
        response = self.client.get(reverse("descargar_datos"))
        self.assertContains(response, "Vitrina Beta")
        self.assertNotContains(response, "Alfa")

    def test_eliminar_exige_la_contrasena(self):
        self.client.post(reverse("eliminar_cuenta"), {"password": "incorrecta"})
        self.assertTrue(User.objects.filter(pk=self.b["user"].pk).exists())

    def test_eliminar_borra_de_verdad_y_no_toca_a_la_otra_empresa(self):
        Local.objects.create(organization=self.b["org"], nombre="Local Beta", rubro="OTRO", comuna="Santiago")
        self.client.post(reverse("eliminar_cuenta"), {"password": self.clave})
        # all_objects también muestra los borrados lógicos: no debe quedar nada.
        self.assertFalse(User.all_objects.filter(pk=self.b["user"].pk).exists())
        self.assertFalse(Organization.all_objects.filter(pk=self.b["org"].pk).exists())
        self.assertFalse(Product.all_objects.filter(name="Vitrina Beta").exists())
        self.assertFalse(Local.all_objects.filter(nombre="Local Beta").exists())
        self.assertTrue(Product.objects.filter(name="Vitrina Alfa").exists())

    def test_si_hay_mas_personas_la_empresa_se_conserva(self):
        User.objects.create(username="colega", organization=self.b["org"])
        self.client.post(reverse("eliminar_cuenta"), {"password": self.clave})
        self.assertFalse(User.all_objects.filter(pk=self.b["user"].pk).exists())
        self.assertTrue(Product.objects.filter(name="Vitrina Beta").exists())
