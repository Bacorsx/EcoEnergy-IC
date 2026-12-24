# Decisiones técnicas

Por qué el proyecto es como es, qué se descartó y qué costo tiene cada decisión.

## 1. Una sola aplicación Django, sin framework de JavaScript

- **Motivo:** la app muestra formularios, tablas y pocos gráficos. Un solo proyecto se instala, prueba y explica con facilidad.
- **Se descartó:** una API con un frontend separado. Duplicaría validaciones sin aportar algo visible al dueño.
- **Costo:** si más adelante hay una app de celular, habrá que crear la API.

## 2. SQLite por ahora

- **Motivo:** no requiere instalar un servidor y basta para desarrollo y demostración.
- **Costo:** permite una sola escritura a la vez. Antes de publicar la app hay que pasar a PostgreSQL y repetir las pruebas ahí.

## 3. Todas las empresas en la misma base

- **Motivo:** es lo más simple de mantener para muchas pymes pequeñas.
- **Riesgo:** olvidar el filtro en una consulta mostraría datos ajenos. Por eso hay una sola función para filtrar y pruebas que intentan entrar a los datos de otra empresa.
- **Se descartó:** una base por empresa. Aísla mejor, pero complica cada cambio de estructura.

## 4. Borrado lógico, salvo al eliminar una cuenta

- **Motivo:** ocultar un equipo por error se puede revertir.
- **Excepción:** al eliminar la cuenta se borra de verdad. Ocultar los datos personales no sería eliminarlos.

## 5. Tarifas en archivos CSV dentro del repositorio

- **Motivo:** cada cambio de precio queda en el historial de Git y se puede comparar con el pliego.
- **Se descartó:** leer los sitios automáticamente. Algunas distribuidoras lo bloquean y los formatos cambian.
- **Costo:** alguien debe actualizar los archivos cuando sale un pliego nuevo.

## 6. No adivinar la tarifa

- **Motivo:** en una misma comuna puede haber varias distribuidoras y tipos de red. Con una sola opción, la app la elige. Con varias, la persona confirma con su boleta.
- **Costo:** el registro pide un paso más.

## 7. Mediana y MAD para detectar consumos raros

- **Motivo:** un día extraño casi no mueve la mediana, y el resultado se puede explicar al dueño. Un modelo entrenado necesitaría historial con fallas confirmadas, que no existe.
- **Resultado:** con consumos mensuales reales de Chile no superó claramente a métodos simples. Se mantiene porque da pocos avisos, y el [análisis](../analisis/README.md) muestra los números.
- **Costo:** falta validarla con lecturas por hora de un local real.

## 8. Solo datos públicos chilenos

- **Motivo:** los precios, horarios y consumos de otro país llevarían a conclusiones equivocadas.
- **Costo:** no se encontró un conjunto público chileno con consumo por hora de comercios. Esa parte se prueba con datos simulados, siempre rotulados.

## 9. Comparación por comuna con un mínimo de 20 clientes

- **Motivo:** con pocos clientes, uno grande cambia todo el promedio. Bajo ese mínimo se usa la región, y si tampoco alcanza, no se compara.
- **Costo:** 20 es un criterio propio, no una norma. El promedio sigue mezclando rubros y tamaños.
