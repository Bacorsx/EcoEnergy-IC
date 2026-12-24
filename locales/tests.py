from datetime import datetime, time
from decimal import Decimal
from unittest import mock

from django.urls import reverse

from dispositivos.models import Device, Product
from dispositivos.test_empresas import EQUIPO, DosEmpresasTestCase
from locales import consejos, costos
from locales.models import ConsejoRevisado, Horario, Local, Tarifa


class LocalTestCase(DosEmpresasTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.tarifa = Tarifa.objects.get(
            distribuidora="ENEL", comuna="Santiago", codigo="BT2", red="AEREA")
        for nombre, datos in (("Alfa", cls.a), ("Beta", cls.b)):
            datos["local"] = Local.objects.create(
                organization=datos["org"], nombre=f"Local {nombre}", rubro="MINIMARKET",
                comuna="Santiago", tarifa=cls.tarifa, kw_contratados=5,
            )

    def equipo(self, **datos):
        base = {"name": "Equipo", "category": self.categoria, "organization": self.b["org"],
                "local": self.b["local"]}
        return Product.objects.create(**{**base, **datos})

    def abrir(self, dias, abre, cierra):
        for dia in dias:
            Horario.objects.create(local=self.b["local"], dia=dia, abre=abre, cierra=cierra)

    def claves(self):
        pendientes, _ = consejos.para_local(Local.objects.get(pk=self.b["local"].pk))
        return {c.clave for c in pendientes}


class CostoTest(LocalTestCase):
    """Cada resultado esperado se calculó a mano; la cuenta está en el comentario."""

    def test_costo_completo(self):
        # 1.000 W x 24 h x 30 días = 720 kWh
        # 720 x (162,041 + 20,489 + 0,911) = 720 x 183,441 = 132.077,52
        # + 738,10 fijo + 5 kW x 21.818,93 = 109.094,65  ->  241.910,27
        self.equipo(potencia_w=1000, uso="SIEMPRE")
        costo = costos.calcular(self.b["local"])
        self.assertEqual(costo.kwh, Decimal(720))
        self.assertEqual(costo.total, Decimal("241910.27"))

    def test_usa_el_horario_del_local(self):
        # 13 h x 7 días = 91 h por semana -> 91 x 30 / 7 = 390 h -> 100 W = 39 kWh
        self.abrir(range(7), time(8), time(21))
        self.equipo(potencia_w=100)
        self.assertEqual(costos.calcular(self.b["local"]).kwh, Decimal(39))

    def test_horario_propio_factor_de_uso_y_cantidad(self):
        # 2 x 3 kW x 50 % x 4 h x 7 días -> 12 kWh al día x 30 = 360 kWh
        self.equipo(potencia_w=3000, factor_uso=50, cantidad=2, uso="PROPIO", horas_dia=4, dias_semana=7)
        self.assertEqual(costos.calcular(self.b["local"]).kwh, Decimal(360))

    def test_el_consumo_diario_de_la_ficha_tiene_prioridad(self):
        # 2,3 kWh al día x 30 = 69 kWh
        self.equipo(potencia_w=260, consumo_kwh_dia=Decimal("2.3"), uso="SIEMPRE")
        self.assertEqual(costos.calcular(self.b["local"]).kwh, Decimal(69))

    def test_potencia_parcialmente_presente_en_punta(self):
        self.b["local"].punta = "PARCIAL"
        self.assertEqual(costos.calcular(self.b["local"]).potencia, Decimal(62430))

    def test_un_equipo_sin_datos_se_informa_y_no_cuenta_como_cero(self):
        self.equipo(name="Horno")
        costo = costos.calcular(self.b["local"])
        self.assertEqual([e.name for e in costo.sin_datos], ["Horno"])

    def test_horario_que_cruza_la_medianoche(self):
        self.assertEqual(Horario(abre=time(20), cierra=time(2)).horas, 6)
        self.assertEqual(Horario(abre=time(0), cierra=time(0)).horas, 24)

    def test_avisa_cuando_la_tarifa_puede_estar_desactualizada(self):
        for dia, esperado in ((datetime(2026, 12, 31), False), (datetime(2027, 3, 1), True)):
            with mock.patch("locales.models.timezone.now", return_value=dia):
                self.assertEqual(self.tarifa.puede_estar_desactualizada, esperado)


class ConsejosTest(LocalTestCase):
    def test_pide_el_certificado_solo_si_falta(self):
        self.assertIn("te1", self.claves())
        Local.objects.filter(pk=self.b["local"].pk).update(instalacion_declarada="SI")
        self.assertNotIn("te1", self.claves())

    def cambiar(self, **datos):
        Local.objects.filter(pk=self.b["local"].pk).update(**datos)

    def pendientes(self):
        return consejos.para_local(Local.objects.get(pk=self.b["local"].pk))[0]

    def test_cada_rubro_recibe_sus_propias_reglas(self):
        generales = {"te1", "diferencial", "rotulos", "matriz", "extintores", "mantencion"}
        casos = {
            "MINIMARKET": {"frio", "congelados", "autorizacion"},
            "PANADERIA": {"frio", "extraccion", "lamparas", "autorizacion"},
            "RESTAURANTE": {"frio", "extraccion", "lamparas", "autorizacion", "emergencia"},
            "SALUD": {"rayos-x", "autoclave", "tierra-sillon", "emergencia"},
            "TALLER": {"humos"}, "OFICINA": set(), "OTRO": set(),
        }
        self.assertEqual(set(casos), {clave for clave, _ in Local.RUBROS})
        for rubro, propias in casos.items():
            with self.subTest(rubro):
                self.cambiar(rubro=rubro)
                self.assertEqual(self.claves(), generales | propias)

    def test_obligaciones_segun_cantidad_de_trabajadores(self):
        laborales = {"matriz", "extintores", "mantencion", "maquinas"}
        self.equipo(partes_moviles=True)
        self.cambiar(trabajadores=0)
        self.assertFalse(laborales & self.claves())
        for personas, norma in ((None, "artículo 64"), (25, "artículo 64"), (26, "artículo 7")):
            with self.subTest(personas=personas):
                self.cambiar(trabajadores=personas)
                self.assertLessEqual(laborales, self.claves())
                matriz = next(c for c in self.pendientes() if c.clave == "matriz")
                self.assertTrue(matriz.fuentes[0][0].endswith(norma))

    def test_los_motores_chicos_no_piden_guardamotor(self):
        e = self.equipo(name="Amasadora", tiene_motor=True, potencia_w=260)
        self.assertNotIn("guardamotor", self.claves())
        for potencia in (None, 1500):  # sin el dato se pregunta igual
            Product.objects.filter(pk=e.pk).update(potencia_w=potencia)
            guardamotor = next(c for c in self.pendientes() if c.clave == "guardamotor")
            self.assertIn("Amasadora", guardamotor.porque)

    def test_los_pliegos_de_la_sec_avisan_que_dependen_de_la_fecha(self):
        for rubro, _ in Local.RUBROS:
            self.cambiar(rubro=rubro)
            for c in self.pendientes():
                usa_pliego = any("RIC" in texto for texto, _ in c.fuentes)
                self.assertEqual(usa_pliego, c.nivel == consejos.DEPENDE, c.clave)
            sec = next(g for g in consejos.agrupar(self.pendientes()) if g["titulo"].startswith("SEC"))
            self.assertIn("2021", sec["nota"])

    def test_primero_los_riesgos_y_luego_lo_del_rubro(self):
        self.equipo(usa_alargador=True)
        lista = self.pendientes()
        self.assertEqual(lista[0].grupo, consejos.RIESGO)
        self.assertTrue(lista[1].del_rubro)
        self.cambiar(rubro="RESTAURANTE")
        self.assertEqual(self.pendientes()[1].clave, "emergencia")
        lista = self.pendientes()
        self.assertEqual(consejos.agrupar(lista)[0]["titulo"], "Riesgos en tus equipos")
        self.assertEqual(sum(len(g["principales"]) + len(g["otros"]) for g in consejos.agrupar(lista)), len(lista))

    def test_alargador_y_sello(self):
        e = self.equipo(usa_alargador=True, sello_sec="NO_SE")
        self.assertLessEqual({f"alargador-{e.pk}", "sello"}, self.claves())
        Product.objects.filter(pk=e.pk).update(usa_alargador=False, sello_sec="SI")
        self.assertFalse({f"alargador-{e.pk}", "sello"} & self.claves())

    def test_medidor_inadecuado(self):
        medidor = Device.objects.create(
            name="Enchufe", organization=self.b["org"], zone=self.b["zone"],
            tipo="ENCHUFE", potencia_max_w=2500,
        )
        e = self.equipo(potencia_w=2501, tiene_motor=True, device=medidor)
        self.assertLessEqual({f"capacidad-{e.pk}", f"motor-{e.pk}"}, self.claves())
        Product.objects.filter(pk=e.pk).update(potencia_w=2500)
        Device.objects.filter(pk=medidor.pk).update(admite_motores="SI")
        self.assertFalse({f"capacidad-{e.pk}", f"motor-{e.pk}"} & self.claves())

    def test_potencia_contratada(self):
        def ahorros():
            return {c.clave for c in consejos.para_pagar_menos(Local.objects.get(pk=self.b["local"].pk))}

        e = self.equipo(potencia_w=6000)
        self.assertIn("potencia-alta", ahorros())
        self.assertNotIn("potencia-alta", self.claves())  # no se mezcla con las obligaciones
        Product.objects.filter(pk=e.pk).update(potencia_w=1000)
        self.assertIn("potencia-baja", ahorros())
        self.equipo(name="Sin potencia")  # con datos incompletos no se sugiere bajar
        self.assertNotIn("potencia-baja", ahorros())

    def test_todos_los_consejos_tienen_fuente_y_clave_unica(self):
        self.equipo(potencia_w=6000, usa_alargador=True, partes_moviles=True, tiene_motor=True)
        for rubro, _ in Local.RUBROS:
            self.cambiar(rubro=rubro)
            lista = self.pendientes()
            self.assertEqual(len({c.clave for c in lista}), len(lista))
            for c in lista:
                self.assertTrue(c.fuentes and all(url.startswith("https://") for _, url in c.fuentes), c.clave)

    def test_marcar_como_revisado_y_volver(self):
        url = reverse("locales:consejo_marcar", args=[self.b["local"].pk])
        self.client.post(url, {"clave": "te1"})
        self.assertNotIn("te1", self.claves())
        self.client.post(url, {"clave": "te1"})
        self.assertIn("te1", self.claves())


class PantallasLocalesTest(LocalTestCase):
    def formulario(self, **cambios):
        datos = {"nombre": "Taller", "rubro": "TALLER", "comuna": "Ñuñoa", "punta": "PRESENTE",
                 "distribuidora": "NO_SE", "opcion_tarifa": "NO_SE",
                 "instalacion_declarada": "NO_SE", "abre_0": "09:00", "cierra_0": "19:00"}
        return {**datos, **cambios}

    def test_las_pantallas_abren(self):
        self.abrir(range(6), time(9), time(19))
        self.equipo(potencia_w=1000)
        self.equipo(name="Sin datos")
        self.assertContains(self.client.get(reverse("dashboard")), "Estimado")
        self.assertContains(self.client.get(reverse("dashboard")), "enel.cl")
        # 1 kW x 60 h x 30 / 7 = 257,1 kWh -> $47.171, con punto de miles
        self.assertContains(self.client.get(reverse("dashboard")), "$47.171")
        for nombre in ("detalle", "editar", "eliminar", "consejos"):
            with self.subTest(pantalla=nombre):
                url = reverse(f"locales:{nombre}", args=[self.b["local"].pk])
                self.assertEqual(self.client.get(url).status_code, 200)
        for nombre in ("locales:lista", "locales:crear", "cuenta", "eliminar_cuenta"):
            with self.subTest(pantalla=nombre):
                self.assertEqual(self.client.get(reverse(nombre)).status_code, 200)

    def test_inicio_sin_locales(self):
        self.b["local"].delete()
        self.assertContains(self.client.get(reverse("dashboard")), "Empieza por tu local")

    def test_un_local_ajeno_responde_404(self):
        for nombre in ("detalle", "editar", "eliminar", "consejos"):
            with self.subTest(pantalla=nombre):
                url = reverse(f"locales:{nombre}", args=[self.a["local"].pk])
                self.assertEqual(self.client.get(url).status_code, 404)
        url = reverse("locales:consejo_marcar", args=[self.a["local"].pk])
        self.assertEqual(self.client.post(url, {"clave": "te1"}).status_code, 404)
        self.assertFalse(ConsejoRevisado.objects.exists())
        response = self.client.get(reverse("dashboard"), {"local": self.a["local"].pk})
        self.assertNotContains(response, "Alfa")

    def test_no_se_puede_asignar_un_equipo_a_un_local_ajeno(self):
        self.client.post(reverse("dispositivos:product_create"), {
            "name": "Intruso", "category": self.categoria.pk, "local": self.a["local"].pk, **EQUIPO,
        })
        self.assertFalse(Product.objects.filter(name="Intruso").exists())

    def test_crear_y_editar_un_local_con_otro_horario(self):
        self.client.post(reverse("locales:crear"), self.formulario())
        taller = Local.objects.get(nombre="Taller")
        self.assertEqual((taller.organization, taller.horas_semana), (self.b["org"], 10))
        self.client.post(reverse("locales:editar", args=[taller.pk]), self.formulario(abre_1="09:00", cierra_1="14:00"))
        self.assertEqual(Local.objects.get(pk=taller.pk).horas_semana, 15)

    def test_horario_incompleto_y_nombre_repetido_muestran_error(self):
        for cambios in ({"cierra_0": ""}, {"nombre": "Local Beta"}):
            with self.subTest(cambios=cambios):
                response = self.client.post(reverse("locales:crear"), self.formulario(**cambios))
                self.assertEqual(response.status_code, 200)
                self.assertEqual(Local.objects.filter(organization=self.b["org"]).count(), 1)

    def test_horario_propio_exige_sus_datos(self):
        response = self.client.post(reverse("dispositivos:product_create"), {
            "name": "Horno", "category": self.categoria.pk, **EQUIPO, "uso": "PROPIO",
        })
        self.assertContains(response, "Complétalo para usar un horario propio.", count=2)

    def test_eliminar_un_local_conserva_sus_equipos(self):
        e = self.equipo()
        self.client.post(reverse("locales:eliminar", args=[self.b["local"].pk]))
        e.refresh_from_db()
        self.assertIsNone(e.local)
