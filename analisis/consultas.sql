-- Cada consulta empieza con "-- nombre:". Las ejecuta analizar.py.
-- La vista `consumo` suma las filas repetidas de una misma comuna, mes y tarifa.

-- nombre: calidad
SELECT COUNT(*) AS filas,
       COUNT(DISTINCT comuna) AS comunas,
       MIN(anio) AS desde, MAX(anio) AS hasta,
       SUM(kwh < 0) AS filas_con_consumo_negativo,
       SUM(clientes IS NULL OR clientes <= 0) AS filas_sin_clientes,
       (SELECT COUNT(*) FROM (SELECT 1 FROM facturacion
                              GROUP BY anio, mes, region, comuna, tipo, tarifa HAVING COUNT(*) > 1)) AS claves_repetidas
FROM facturacion;

-- nombre: meses_incompletos
-- Meses en que la cantidad de clientes BT2 y BT3 se aleja más de 10 % de sus meses vecinos.
WITH mensual AS (
    SELECT anio, mes, SUM(clientes) AS clientes
    FROM consumo WHERE tarifa IN ('BT2PP', 'BT2PPP', 'BT3PP', 'BT3PPP') AND tipo = 'No Residencial'
    GROUP BY anio, mes
), vecinos AS (
    SELECT *, (LAG(clientes) OVER orden + LEAD(clientes) OVER orden) / 2.0 AS esperado
    FROM mensual WINDOW orden AS (ORDER BY anio, mes)
)
SELECT anio, mes, clientes, ROUND(100 * (clientes / esperado - 1), 1) AS diferencia_pct
FROM vecinos WHERE ABS(clientes / esperado - 1) > 0.10 ORDER BY anio, mes;

-- nombre: tarifas_2024
-- "clientes" es el promedio de los doce meses.
SELECT SUBSTR(tarifa, 1, 3) AS tarifa,
       CASE WHEN tarifa LIKE '%PPP' THEN 'Parcialmente presente' ELSE 'Presente' END AS en_punta,
       ROUND(SUM(clientes) / 12.0) AS clientes,
       ROUND(SUM(kwh) / 1e6, 1) AS gwh_anio,
       ROUND(SUM(kwh) / SUM(clientes)) AS kwh_mes_por_cliente
FROM consumo
WHERE anio = 2024 AND tipo = 'No Residencial' AND tarifa IN ('BT2PP', 'BT2PPP', 'BT3PP', 'BT3PPP')
GROUP BY 1, 2 ORDER BY 1, 2 DESC;

-- nombre: punta_por_anio
SELECT anio,
       ROUND(100.0 * SUM(CASE WHEN tarifa = 'BT2PP' THEN clientes END)
             / SUM(CASE WHEN tarifa LIKE 'BT2%' THEN clientes END), 1) AS bt2_presente_pct,
       ROUND(100.0 * SUM(CASE WHEN tarifa = 'BT3PP' THEN clientes END)
             / SUM(CASE WHEN tarifa LIKE 'BT3%' THEN clientes END), 1) AS bt3_presente_pct
FROM consumo WHERE tipo = 'No Residencial' AND tarifa IN ('BT2PP', 'BT2PPP', 'BT3PP', 'BT3PPP')
GROUP BY anio ORDER BY anio;

-- nombre: punta_por_region
SELECT region,
       ROUND(100.0 * SUM(CASE WHEN tarifa = 'BT2PP' THEN clientes ELSE 0 END) / SUM(clientes), 1) AS presente_pct,
       ROUND(SUM(clientes) / 12.0) AS clientes
FROM consumo
WHERE anio = 2024 AND tipo = 'No Residencial' AND tarifa IN ('BT2PP', 'BT2PPP')
GROUP BY region ORDER BY presente_pct DESC;

-- nombre: series
-- Consumo mensual medio por cliente. Se piden 20 clientes para que uno solo no mueva el promedio.
SELECT comuna, tarifa, anio, mes, kwh / clientes AS kwh_cliente
FROM consumo
WHERE tipo = 'No Residencial' AND tarifa IN ('BT2PP', 'BT2PPP', 'BT3PP', 'BT3PPP')
  AND clientes >= 20 AND kwh > 0
ORDER BY comuna, tarifa, anio, mes;

-- nombre: consumo_comunal
-- Referencia que usa la app. Si la comuna no llega a 20 clientes en promedio, se usa su región.
-- Si la región tampoco llega, la fila no aparece.
WITH base AS (
    SELECT * FROM consumo
    WHERE anio = 2024 AND tipo = 'No Residencial'
      AND tarifa IN ('BT2PP', 'BT2PPP', 'BT3PP', 'BT3PPP', 'BT4.1', 'BT4.2', 'BT4.3')
), comunal AS (
    SELECT comuna, tarifa, SUM(clientes) / 12.0 AS clientes, SUM(kwh) / SUM(clientes) AS kwh
    FROM base GROUP BY comuna, tarifa
), regional AS (
    SELECT region, tarifa, SUM(clientes) / 12.0 AS clientes, SUM(kwh) / SUM(clientes) AS kwh
    FROM base GROUP BY region, tarifa
), lugares AS (SELECT DISTINCT region, comuna FROM base)
SELECT l.comuna, r.tarifa,
       CASE WHEN c.clientes >= 20 THEN 'COMUNA' ELSE 'REGION' END AS alcance,
       CAST(ROUND(CASE WHEN c.clientes >= 20 THEN c.clientes ELSE r.clientes END) AS INT) AS clientes,
       CAST(ROUND(CASE WHEN c.clientes >= 20 THEN c.kwh ELSE r.kwh END) AS INT) AS kwh_mes
FROM lugares l
JOIN regional r ON r.region = l.region
LEFT JOIN comunal c ON c.comuna = l.comuna AND c.tarifa = r.tarifa
WHERE c.clientes >= 20 OR r.clientes >= 20
ORDER BY l.comuna, r.tarifa;
