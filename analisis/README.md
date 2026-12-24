# Qué dicen los datos eléctricos de Chile

Análisis de la facturación real de clientes regulados, publicada por la Comisión Nacional de Energía (CNE). Responde tres preguntas que importan para EcoEnergy:

1. ¿Cuántas pymes pagan la clasificación más cara de punta?
2. ¿Cuánto consume un cliente BT2 o BT3?
3. ¿Sirve el método de detección de la app con consumos reales?

## Resultados

**1. La clasificación cara es la regla.** En 2024, el 86 % de los clientes BT2 y el 67 % de los BT3 estaban como "presente en punta". Casi no cambia desde 2015, y ocurre en todas las regiones.

![Clientes BT2 presentes en punta, por región](graficos/punta_por_region.svg)

Con las tarifas cargadas en la app, estar "presente" cuesta una mediana de $10.273 más al mes por cada kW. Para un local con 5 kW contratados serían cerca de $51.000 mensuales. Esto no prueba que esos clientes estén mal clasificados, pero sí que vale la pena revisarlo.

**2. Consumo medio por cliente en 2024.**

| Tarifa | En punta | Clientes | kWh al mes por cliente |
|---|---|---:|---:|
| BT2 | Presente | 34.329 | 1.052 |
| BT2 | Parcialmente presente | 5.757 | 1.619 |
| BT3 | Presente | 36.720 | 2.924 |
| BT3 | Parcialmente presente | 18.397 | 2.686 |

Son promedios: unos pocos clientes grandes los suben. Un local pequeño puede estar muy por debajo.

**3. El método de la app da pocos avisos, pero no es claramente mejor.** Se aplicó la misma función de la app (`referencia`, mediana y MAD) a 50.114 meses reales. Cada mes se comparó con los 12 anteriores. Luego se cambió artificialmente ese mes para medir si el método lo notaba.

| Método | Avisos en datos reales | Nota una baja a la mitad | Nota un alza de 50 % | Nota el doble |
|---|---:|---:|---:|---:|
| **App: mediana y MAD** | 3,9 % | 66 % | 64 % | 91 % |
| Promedio ± 3 desviaciones | 2,6 % | 66 % | 59 % | 88 % |
| Mismo mes del año anterior ± 25 % | 15,8 % | 98 % | 88 % | 97 % |
| Mes anterior ± 25 % | 11,3 % | 98 % | 91 % | 99 % |

Un método que avisa más también nota más. Para compararlos en igualdad, se ajustó cada uno hasta avisar en 5 % de los meses reales:

| Método, con 5 % de avisos | Baja a la mitad | Alza de 50 % | El doble |
|---|---:|---:|---:|
| **App: mediana y MAD** | 74 % | 69 % | 93 % |
| Promedio ± 3 desviaciones | 81 % | 70 % | 92 % |
| Mismo mes del año anterior | 63 % | 51 % | 93 % |
| Mes anterior | 91 % | 72 % | 97 % |

Con datos mensuales, comparar con el mes anterior funcionó igual o mejor para cambios grandes. Para alzas de 30 %, en cambio, la app notó 42 % y el mes anterior, 27 %.

![Caso de Santiago](graficos/ejemplo_santiago.svg)

El caso de Santiago muestra una debilidad: tras varios saltos, el rango habitual se ensancha tanto que el método deja de avisar. No se sabe si esos saltos son consumo real o errores de facturación.

## Qué cambia para la app

- La pantalla de inicio compara cada local con el promedio de su comuna y su tarifa. Si hay menos de 20 clientes, usa la región. Los datos están en [consumo_comunal.csv](../locales/datos/consumo_comunal.csv) y los genera este mismo análisis.
- Se mantiene la revisión de punta como función principal: afecta a la mayoría de los clientes BT2.
- No se afirma que la detección sea superior a métodos simples.
- Queda por probar una regla que combine la mediana con el último período.

## Calidad de los datos

- 5.211 combinaciones de comuna, mes y tarifa aparecen repetidas con valores distintos. Se sumaron: lo más probable es que correspondan a distintas distribuidoras, pero el archivo no lo dice.
- Se descartaron las filas con consumo negativo (1.191) o sin clientes (6.625).
- En 18 meses, la cantidad de clientes BT2 y BT3 se aleja más de 10 % de los meses vecinos. Parecen reportes incompletos o duplicados. Por eso se usa el consumo **por cliente** y no el total. En 2024 no hay ninguno.
- Los nombres de tarifa mezclan mayúsculas y minúsculas (`BT1A`, `BT1a`). Se unificaron.

## Límites

- Son promedios **mensuales por comuna**, no lecturas por hora de un local. No validan la detección por hora de la app.
- Los avisos en datos reales no se pueden clasificar como aciertos o errores: nadie registró qué pasó en cada caso.
- Los cambios de la prueba son artificiales, aunque los consumos sean reales.
- La diferencia por kW usa tarifas de 2026 y la clasificación es de 2024.

No se encontró un conjunto público chileno con consumo por hora de comercios. Para validar esa parte hacen falta lecturas de un local que dé su permiso.

## Repetir el análisis

1. Entra a [Energía Abierta, Electricidad](https://energiaabierta.cl/categorias-estadistica/electricidad/) y busca "Facturación Clientes Regulados" ([enlace directo](https://3b9x.short.gy/Ix5GCH)). El archivo pesa 40 MB.
2. Guárdalo como `analisis/datos/facturacion.csv`. Esa carpeta no se sube a Git.
3. Ejecuta `python analisis/analizar.py`. Tarda unos segundos.

Las consultas están en [consultas.sql](consultas.sql) y las tablas completas en [resultados/](resultados/).

## Fuente

Comisión Nacional de Energía, *Facturación Clientes Regulados*, portal Energía Abierta. Archivo del 9 de septiembre de 2025, consultado el 24 de diciembre de 2026. El portal [describe sus datos](https://energiaabierta.cl/que-es-energia-abierta/) como "descargables, reutilizables y gratuitos".
