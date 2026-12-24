# EcoEnergy

[![Pruebas](https://github.com/Bacorsx/EcoEnergy-IC/actions/workflows/pruebas.yml/badge.svg)](https://github.com/Bacorsx/EcoEnergy-IC/actions/workflows/pruebas.yml)
![Python 3.12](https://img.shields.io/badge/Python-3.12-blue.svg)
![Django 5.2](https://img.shields.io/badge/Django-5.2-green.svg)
[![Licencia MIT](https://img.shields.io/badge/Licencia-MIT-yellow.svg)](LICENSE)

App web para que una pyme chilena sepa cuánto gasta en luz, qué equipo pesa más y qué conviene revisar por ley y seguridad.

Cada empresa registra sus locales, horarios y equipos. La app estima el costo mensual con una tarifa oficial y muestra de dónde sale cada cifra. No fabrica ni controla equipos.

![Inicio: costo mensual estimado y qué revisar](docs/capturas/inicio.png)

| Consumo fuera de lo habitual | Horas de punta |
|---|---|
| ![Lecturas y avisos](docs/capturas/mediciones.png) | ![Horas de punta](docs/capturas/punta.png) |

Las capturas usan un local de ejemplo con consumos simulados.

## Qué hace

- Costo mensual estimado por local y por equipo, con la fuente de la tarifa.
- Comparación del consumo de cada local con el promedio real de su comuna y su tarifa, con datos de la CNE.
- Tarifas oficiales BT1, BT2 y BT3 de 23 distribuidoras en 330 comunas, separadas por comuna, distribuidora y tipo de red.
- Qué revisar sobre electricidad y equipos según el rubro: riesgos, lo que puede pedir la SEC, la Seremi de Salud y la Dirección del Trabajo, con la norma de cada punto.
- Horas de punta: cuándo son, cuánto abre el local en ellas y si la clasificación de la boleta BT2 parece corresponder.
- Precios de la propia boleta, para usar la app con cualquier distribuidora.
- Empresas separadas: nadie puede ver ni modificar datos de otra.
- Registro de equipos con ficha técnica y de medidores con sus límites.
- Carga de lecturas por hora desde un CSV, sin duplicar ni guardar archivos a medias.
- Aviso de consumos fuera de lo habitual, con su costo en energía.
- Comparación entre lo estimado y lo medido.
- Alertas cuando una medición cae dentro de un rango configurado.
- Privacidad: autorización al registrarse, descarga de datos propios y eliminación de la cuenta.

## Instalación

Necesitas Python 3.12, la versión con la que se prueba el proyecto.

Windows (PowerShell):

```powershell
git clone https://github.com/Bacorsx/EcoEnergy-IC.git
cd EcoEnergy-IC
py -3.12 -m venv venv
.\venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env
```

Linux o macOS:

```bash
git clone https://github.com/Bacorsx/EcoEnergy-IC.git
cd EcoEnergy-IC
python3.12 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Abre `.env` y completa `SECRET_KEY` siguiendo sus instrucciones. Luego crea la base, que ya incluye las tarifas, e inicia la app. En Windows escribe `.\venv\Scripts\python` en lugar de `python`:

```bash
python manage.py migrate
python manage.py runserver
```

Entra a http://localhost:8000.

## Ejemplo rápido

1. Regístrate con el nombre de tu empresa.
2. Carga un local con 70 días de consumo simulado: `python manage.py crear_ejemplo TU_USUARIO`
3. Mira el costo en Inicio y los avisos en Mediciones.

Para usar tus datos, crea un local con los datos de tu boleta y agrega equipos con la potencia o el consumo diario de su ficha.

## Cómo funciona

**Costo.** kWh al mes = kW × porcentaje de uso × horas al mes × cantidad, con un mes de 30 días. Costo = kWh × precio por kWh + cargo fijo + kW contratados × precio de potencia. Si la ficha indica consumo diario, se usa ese dato. Código: [locales/costos.py](locales/costos.py).

**Detección.** Compara cada hora con la misma hora de hasta 20 días anteriores con igual horario, con la mediana y la desviación absoluta mediana. Código: [mediciones/analisis.py](mediciones/analisis.py). Para medirla con fallas insertadas en datos simulados: `python manage.py evaluar_deteccion`

**Punta.** Sistema nacional: 18:00 a 22:00, de abril a septiembre, todos los días para clientes regulados. En 2026 se excluyó septiembre. Aysén y Magallanes tienen otro horario. Se considera presente en punta si el uso medio llega a 50 % de la potencia contratada, o si una hora supera 85 % en cinco días hábiles del mes. La app lo estima con las fichas y, si hay lecturas, con las últimas cuatro semanas. Código: [locales/punta.py](locales/punta.py).

**Tarifas.** Los precios están en [tarifas.csv](locales/datos/tarifas.csv), y su vigencia y enlace oficial en [fuentes.csv](locales/datos/fuentes.csv).

![Tarifas por comuna](docs/capturas/tarifas.png)

### Actualizar las tarifas

Cambia ambos archivos con los valores del nuevo pliego y ejecuta:

```bash
python manage.py cargar_tarifas --revisar
python manage.py cargar_tarifas
```

El primer comando solo comprueba. El segundo guarda la nueva versión, conserva la anterior y pasa los locales a la más reciente.

Los sitios de CGE y Edelmag no permiten la lectura automática: descarga sus pliegos con el navegador. En CGE, el sector termina en A (red aérea), S1 (alta tensión subterránea), S2 (baja tensión subterránea) o S3 (ambas).

## Documentación

- [Arquitectura](docs/arquitectura.md): módulos, modelo de datos, flujos y seguridad, con diagramas.
- [Requisitos](docs/requisitos.md): qué debe hacer la app y qué prueba lo comprueba.
- [Decisiones técnicas](docs/decisiones.md): por qué se hizo así y qué costo tiene.

## Análisis con datos de Chile

[analisis/](analisis/README.md) estudia 490.758 registros de facturación eléctrica de la Comisión Nacional de Energía (2015 a 2024, 330 comunas) con SQL y Python. Entre otros resultados, el 86 % de los clientes BT2 paga como "presente en punta", la clasificación más cara.

## Límites

- El costo es una estimación por ficha y horas de uso. No es una medición ni una boleta.
- Faltan las tarifas de Mataquito, Coopersol, DESA y Enerblan: no encontramos sus pliegos. En esos casos se copian los precios de la boleta.
- Las tarifas rigen desde el 1 de diciembre de 2026, salvo Saesa, Frontel, Luz Osorno y Edelaysén (1 de noviembre) y Copelec (19 de agosto).
- La dirección no define la distribuidora ni la red: no hay un mapa oficial abierto y vigente. Se confirman con la boleta.
- No se incluye el recargo del Fondo de Estabilización sobre 350 kWh al mes.
- En BT4 y BT5 el costo incluye solo uno de los dos cargos de potencia.
- El calendario de punta está escrito en locales/punta.py. Hay que revisarlo cuando salga un nuevo decreto.
- Los consejos orientan. No certifican cumplimiento ni reemplazan a profesionales. No cubren gas, patente municipal ni construcción.
- La detección por hora solo se ha evaluado con datos simulados. Con consumos mensuales reales de Chile da pocos avisos, pero no supera claramente a métodos más simples: ver el [análisis](analisis/README.md). Falta probarla con un local real.
- Un aviso indica un cambio, no confirma una falla.
- Los rangos de alerta se configuran desde el administrador.
- El cambio de hora de abril repite una hora: el archivo debe traerla una sola vez, sumada.
- El campo de rol existe, pero todavía no cambia los permisos.

## Pruebas

```bash
python manage.py test
```

GitHub las ejecuta en cada pull request y en cada cambio de `main`.

## Estructura

```text
EcoEnergy-IC/
├── analisis/               # Análisis de consumos reales de Chile (CNE), con SQL
├── core/                   # Modelos base (BaseModel, Organization, soft delete)
├── dispositivos/           # Lógica de negocio (dispositivos, productos, mediciones, alertas)
├── locales/                # Locales, horarios, tarifas, costo estimado, punta y consejos
├── mediciones/             # Carga de lecturas, línea base y consumos fuera de lo habitual
├── monitoreo/              # Configuración del proyecto Django (settings, urls, wsgi)
├── usuarios/               # Modelo de usuario personalizado y vistas de autenticación
├── templates/              # Plantillas HTML globales
├── docs/                   # Arquitectura, requisitos, decisiones y capturas
├── static/                 # Archivos estáticos (CSS, JS, imágenes)
├── manage.py               # Script de gestión de Django
└── requirements.txt        # Lista de dependencias
```

<details>
<summary>Modelos de datos</summary>

| Modelo | Descripción |
|---|---|
| Organization | Empresa o entidad que agrupa usuarios y dispositivos. |
| User | Usuario del sistema, asociado a una organización y con roles. |
| Zone | Zona dentro de una organización (ej. planta, oficina). |
| Category | Categoría para clasificar productos. |
| Device | Dispositivo físico que contiene productos. |
| Product | Producto o equipo específico (ej. motor, compresor). |
| Measurement | Medición de consumo (valor, unidad, fecha). |
| Alert | Definición de alerta con severidad (Grave, Alto, Mediano). |
| ProductAlert | Asociación entre un producto y una alerta, con rango de valores. |
| ProductAlertEvent | Evento de alerta disparado por una medición concreta. |
| Local | Local de una empresa, con comuna, tarifa y potencia contratada. |
| Horario | Horas de apertura de un local por día. |
| Tarifa | Precios de una distribuidora en una comuna y tipo de red, con vigencia y fuente oficial. |
| Importacion | Archivo de lecturas cargado, quién lo subió y si es simulado. |
| ConsejoRevisado | Quién revisó un consejo y cuándo. |

En pantalla, `Product` se llama Equipo y `Device` se llama Medidor. Los modelos principales heredan de `BaseModel`, que agrega fechas de creación y cambio, y borrado lógico.

</details>

## Tecnologías

Python, Django, SQLite, plantillas de Django, CSS y JavaScript sin librerías.

## Licencia

[MIT](LICENSE)
