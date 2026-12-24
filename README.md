Proyecto usado para comprender los procesos bases de backend
🌿 EcoEnergy-IC
App web para que una pyme sepa cuánto gasta en luz, qué equipo pesa más y qué conviene revisar por ley y seguridad. Hecha con Django.

https://img.shields.io/badge/Python-3.10+-blue.svg
https://img.shields.io/badge/Django-5.2.6-green.svg
https://img.shields.io/badge/DB-SQLite-blue.svg
https://img.shields.io/badge/License-MIT-yellow.svg

📖 Descripción
Cada empresa registra sus locales, horarios y equipos. La app estima el costo mensual con una tarifa oficial y muestra de dónde sale cada cifra. No fabrica ni controla equipos: registra los medidores que la pyme ya tiene.

✨ Qué hace hoy

- Costo mensual estimado por local y por equipo, con la fuente de la tarifa.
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

⚠️ Límites

- El costo es una estimación por ficha y horas de uso. No es una medición ni una boleta.
- Faltan las tarifas de Mataquito, Coopersol, DESA y Enerblan: no encontramos sus pliegos. En esos casos se copian los precios de la boleta.
- Las tarifas rigen desde el 1 de diciembre de 2026, salvo Saesa, Frontel, Luz Osorno y Edelaysén (1 de noviembre) y Copelec (19 de agosto).
- La dirección no define la distribuidora ni la red: no hay un mapa oficial abierto y vigente. Se confirman con la boleta.
- No se incluye el recargo del Fondo de Estabilización sobre 350 kWh al mes.
- En BT4 y BT5 el costo incluye solo uno de los dos cargos de potencia.
- El calendario de punta está escrito en locales/punta.py. Hay que revisarlo cuando salga un nuevo decreto.
- Los consejos orientan. No certifican cumplimiento ni reemplazan a profesionales. No cubren gas, patente municipal ni construcción.
- La detección solo se ha evaluado con datos simulados. Falta probarla con un local real.
- Un aviso indica un cambio, no confirma una falla.
- Los rangos de alerta se configuran desde el administrador.
- El cambio de hora de abril repite una hora: el archivo debe traerla una sola vez, sumada.
- El campo de rol existe, pero todavía no cambia los permisos.

🛠️ Tecnologías utilizadas
Backend: Django 5.2.6

Base de datos: SQLite (desarrollo), compatible con PostgreSQL/MySQL en producción.

Frontend: Django Templates + CSS/JS estáticos.

Autenticación: modelo de usuario propio, asociado a una empresa.

📋 Requisitos previos
Python 3.10 o superior

pip

(Opcional) virtualenv

🚀 Instalación y configuración
Sigue estos pasos para levantar el proyecto en tu entorno local:

bash
# 1. Clonar el repositorio
git clone https://github.com/Bacorsx/EcoEnergy-IC.git
cd EcoEnergy-IC

# 2. Crear y activar un entorno virtual
python -m venv venv
source venv/bin/activate      # Linux/macOS
# venv\Scripts\activate     # Windows

# 3. Instalar dependencias
pip install -r requirements.txt

# 4. Configurar la clave: copia .env.example como .env y sigue sus instrucciones
cp .env.example .env          # Linux/macOS
# copy .env.example .env      # Windows

# 5. Ejecutar migraciones
python manage.py migrate

# 6. Crear un superusuario
python manage.py createsuperuser

# 7. Ejecutar las pruebas
python manage.py test

# 8. Iniciar servidor de desarrollo
python manage.py runserver
Accede a http://localhost:8000 y comienza a usar el sistema.

🧑‍💻 Uso básico
1. Regístrate con el nombre de tu empresa.
2. Crea un local con su horario y los datos de tu boleta.
3. Agrega equipos con la potencia o el consumo diario de su ficha.
4. Mira el costo y los consejos en Inicio.

🧮 Cómo se calcula
kWh al mes = kW × porcentaje de uso × horas al mes × cantidad (mes de 30 días).
Costo = kWh × precio por kWh + cargo fijo + kW contratados × precio de potencia.
Si la ficha indica consumo diario, se usa ese dato. El código está en locales/costos.py.

🗺️ Tarifas por comuna
Los precios están en locales/datos/tarifas.csv y su vigencia y enlace oficial, en locales/datos/fuentes.csv. Se cargan con python manage.py migrate.

Para actualizar un mes, cambia ambos archivos con los valores del nuevo pliego y ejecuta:
python manage.py cargar_tarifas --revisar
python manage.py cargar_tarifas

Los sitios de CGE y Edelmag no permiten la lectura automática: descarga sus pliegos con el navegador.
En CGE, el sector termina en A (red aérea), S1 (alta tensión subterránea), S2 (baja tensión subterránea) o S3 (ambas).

El primer comando solo comprueba. El segundo guarda la nueva versión, conserva la anterior y pasa los locales a la más reciente.

⏰ Cómo evalúa la punta
Sistema nacional: 18:00 a 22:00, de abril a septiembre, todos los días para clientes regulados. En 2026 se excluyó septiembre. Aysén y Magallanes tienen otro horario.
Se considera presente en punta si el uso medio llega a 50 % de la potencia contratada, o si una hora supera 85 % en cinco días hábiles del mes. La app lo estima con las fichas y, si hay lecturas, con las últimas cuatro semanas. El código está en locales/punta.py.

📈 Cómo detecta cambios
Compara cada hora con la misma hora de hasta 20 días anteriores con igual horario. Usa la mediana y la desviación absoluta mediana. El código está en mediciones/analisis.py.

Para ver un local con consumo simulado:
python manage.py crear_ejemplo TU_USUARIO

Para medir la detección con fallas insertadas en datos simulados:
python manage.py evaluar_deteccion

📁 Estructura del proyecto
text
EcoEnergy-IC/
├── core/                   # Modelos base (BaseModel, Organization, soft delete)
├── dispositivos/           # Lógica de negocio (dispositivos, productos, mediciones, alertas)
├── locales/                # Locales, horarios, tarifas, costo estimado, punta y consejos
├── mediciones/             # Carga de lecturas, línea base y consumos fuera de lo habitual
├── monitoreo/              # Configuración del proyecto Django (settings, urls, wsgi)
├── usuarios/               # Modelo de usuario personalizado y vistas de autenticación
├── templates/              # Plantillas HTML globales
├── static/                 # Archivos estáticos (CSS, JS, imágenes)
├── manage.py               # Script de gestión de Django
└── requirements.txt        # Lista de dependencias
📊 Modelos de datos principales
Modelo	Descripción
Organization	Empresa o entidad que agrupa usuarios y dispositivos.
User	Usuario del sistema, asociado a una organización y con roles.
Zone	Zona dentro de una organización (ej. planta, oficina).
Category	Categoría para clasificar productos.
Device	Dispositivo físico que contiene productos.
Product	Producto o equipo específico (ej. motor, compresor).
Measurement	Medición de consumo (valor, unidad, fecha).
Alert	Definición de alerta con severidad (Grave, Alto, Mediano).
ProductAlert	Asociación entre un producto y una alerta, con rango de valores.
ProductAlertEvent	Evento de alerta disparado por una medición concreta.
Local	Local de una empresa, con comuna, tarifa y potencia contratada.
Horario	Horas de apertura de un local por día.
Tarifa	Precios de una distribuidora en una comuna y tipo de red, con vigencia y fuente oficial.
Importacion	Archivo de lecturas cargado, quién lo subió y si es simulado.
ConsejoRevisado	Quién revisó un consejo y cuándo.

En pantalla, Product se llama Equipo y Device se llama Medidor.

Los modelos principales heredan de BaseModel, que añade automáticamente created_at, updated_at y soporte para soft delete (deleted_at y estado).

🤝 Contribución
Las contribuciones son bienvenidas. Si deseas mejorar el proyecto:

Haz un fork del repositorio.

Crea una rama con tu nueva funcionalidad (git checkout -b feature/nueva-funcionalidad).

Realiza tus cambios y haz commit (git commit -m 'Agrega nueva funcionalidad').

Sube tus cambios (git push origin feature/nueva-funcionalidad).

Abre un Pull Request.

📄 Licencia
Este proyecto está bajo la licencia MIT. Consulta el archivo LICENSE para más detalles.

📧 Contacto
Para dudas o sugerencias, puedes abrir un issue en el repositorio o contactar al equipo de desarrollo.

¡Gracias por usar EcoEnergy-IC! 🌱
