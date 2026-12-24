import csv
import tempfile
from pathlib import Path

from django.test import SimpleTestCase

from analisis import analizar


class ConDatos(SimpleTestCase):
    def cargar(self, *filas, columnas=analizar.COLUMNAS):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        ruta = Path(carpeta.name) / "datos.csv"
        with open(ruta, "w", encoding="utf-8", newline="") as archivo:
            csv.writer(archivo, delimiter=";").writerows([columnas, *filas])
        base = analizar.cargar(ruta)
        self.addCleanup(base.close)
        return base


class AnalisisTest(ConDatos):
    def test_suma_repetidas_y_descarta_filas_imposibles(self):
        lugar = [2024, 1, "R", "Talca", "No Residencial"]
        base = self.cargar(
            [*lugar, "BT2PP", 30, 100, 0, 100], [*lugar, "bt2pp", 10, 60, 0, 60],
            [*lugar, "BT3PP", 5, -1, 0, -1], [*lugar, "BT3PP", 0, 9, 0, 9], [*lugar, "BT3PP", "", 9, "", 9])
        filas = [tuple(f) for f in base.execute("SELECT tarifa, clientes, kwh FROM consumo")]
        self.assertEqual(filas, [("BT2PP", 40, 160)])

    def test_porcentaje_presente_en_punta(self):
        base = self.cargar(*[[2024, mes, "R", "Talca", "No Residencial", tarifa, clientes, 1, 0, 1]
                             for mes in range(1, 13) for tarifa, clientes in (("BT2PP", 30), ("BT2PPP", 10))])
        fila = base.execute(analizar.consultas()["punta_por_region"]).fetchone()
        self.assertEqual((fila["presente_pct"], fila["clientes"]), (75, 40))

    def test_todas_las_consultas_se_ejecutan(self):
        base = self.cargar()
        for nombre, sql in analizar.consultas().items():
            with self.subTest(nombre=nombre):
                base.execute(sql).fetchall()

    def test_rechaza_un_archivo_con_otras_columnas(self):
        with self.assertRaises(SystemExit):
            self.cargar(columnas=["a", "b"])

    def test_un_mes_nunca_se_compara_consigo_mismo_ni_con_meses_faltantes(self):
        serie = {mes: float(mes) for mes in range(1, 15)}
        self.assertEqual([v for _, v in analizar.casos({"x": serie})], [13, 14])
        self.assertEqual(next(analizar.casos({"x": serie}))[0], [float(m) for m in range(1, 13)])
        del serie[6]
        self.assertEqual(list(analizar.casos({"x": serie})), [])

    def test_mide_avisos_y_cambios_notados(self):
        estable = [([100.0, 101, 99, 100, 102, 98] * 2, 100.0)] * 20
        app = analizar.evaluar(estable)[0]
        self.assertEqual((app["avisos_en_datos_reales_pct"], app["nota_x1.5_pct"]), (0, 100))


class ReferenciaComunalTest(ConDatos):
    def test_usa_la_region_si_la_comuna_tiene_pocos_clientes(self):
        filas = []
        for mes in range(1, 13):
            for region, comuna, clientes, kwh in (("R", "Grande", 30, 3000), ("R", "Chica", 10, 5000),
                                                  ("S", "Sola", 5, 500)):
                filas.append([2024, mes, region, comuna, "No Residencial", "BT2PP", clientes, kwh, 0, kwh])
        base = self.cargar(*filas)
        referencias = [tuple(f) for f in base.execute(analizar.consultas()["consumo_comunal"])]
        # Región R: (3.000 + 5.000) / (30 + 10) = 200. La región S no llega a 20 clientes.
        self.assertEqual(referencias, [("Chica", "BT2PP", "REGION", 40, 200), ("Grande", "BT2PP", "COMUNA", 30, 100)])
