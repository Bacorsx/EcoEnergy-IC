# Arquitectura

EcoEnergy es una sola aplicación web en Django. El servidor arma las páginas y el navegador casi no ejecuta código propio. Los precios oficiales y los consumos de referencia vienen en archivos dentro del repositorio, así que la app no depende de otros servicios para funcionar.

## Vista general

```mermaid
flowchart LR
    dueno["Dueño de la pyme<br>navegador"]
    admin["Administrador"]
    subgraph app["EcoEnergy (Django)"]
        web["Páginas y formularios"]
        calculo["Costo, punta, consejos<br>y consumos fuera de lo habitual"]
        carga["Importador de lecturas"]
    end
    base[("SQLite")]
    pliegos["Pliegos de las distribuidoras<br>tarifas.csv y fuentes.csv"]
    cne["Facturación de la CNE<br>consumo_comunal.csv"]
    dueno --> web
    dueno -- "CSV de lecturas" --> carga
    admin -- "reglas de alerta" --> web
    web --> calculo
    calculo --> base
    carga --> base
    pliegos -- "cargar_tarifas" --> base
    cne -- "analizar.py" --> calculo
```

## Módulos

| Módulo | Responsabilidad |
|---|---|
| `core` | Empresa, borrado lógico y filtro por empresa. |
| `usuarios` | Registro, sesión, privacidad y eliminación de la cuenta. |
| `dispositivos` | Equipos, medidores, zonas, mediciones y alertas por rango. |
| `locales` | Locales, horarios, tarifas, costo estimado, punta, comparación y consejos. |
| `mediciones` | Carga de lecturas y consumos fuera de lo habitual. |
| `analisis` | Estudio de los datos de la CNE. La app no lo ejecuta: solo usa su resultado. |

Los cálculos están separados de las páginas. `costos.py`, `punta.py`, `comparacion.py` y `mediciones/analisis.py` no reciben la petición web, por eso se pueden probar solos.

**Deuda conocida:** `locales`, `dispositivos` y `mediciones` se importan entre sí. Funciona, pero no se podrían separar en servicios sin ordenar antes esas dependencias.

## Modelo de datos

Solo se muestran los campos principales. Casi todos los modelos heredan de `BaseModel`, que agrega estado, fechas de creación y cambio, y fecha de borrado.

```mermaid
erDiagram
    Organization |o--o{ User : "tiene"
    Organization ||--o{ Local : "tiene"
    Organization ||--o{ Zone : "tiene"
    Organization ||--o{ Device : "tiene"
    Organization |o--o{ Product : "tiene"
    Zone ||--o{ Device : "ubica"
    Device |o--o{ Product : "mide"
    Category ||--o{ Product : "clasifica"
    Tarifa |o--o{ Local : "fija precios de"
    Local ||--o{ Horario : "abre en"
    Local |o--o{ Product : "contiene"
    Local ||--o{ ConsejoRevisado : "registra"
    User |o--o{ ConsejoRevisado : "marca"
    Local ||--o{ Importacion : "recibe"
    User |o--o{ Importacion : "sube"
    Importacion |o--o{ Measurement : "trae"
    Product ||--o{ Measurement : "consume"
    Product ||--o{ ProductAlert : "vigila"
    Alert ||--o{ ProductAlert : "define"
    ProductAlert ||--o{ ProductAlertEvent : "dispara"
    Measurement ||--o{ ProductAlertEvent : "origina"

    Organization {
        string name UK
    }
    User {
        string username UK
        string role "aún sin efecto"
        datetime privacidad_aceptada_en
    }
    Local {
        string nombre "único por empresa"
        string rubro
        string comuna
        string punta
        decimal kw_contratados
    }
    Horario {
        int dia
        time abre
        time cierra
    }
    Tarifa {
        string distribuidora
        string comuna
        string sector
        string red
        string codigo
        date vigente_desde
        decimal energia
        decimal potencia_presente
    }
    Product {
        string name
        int potencia_w
        decimal consumo_kwh_dia
        string uso
        int cantidad
    }
    Device {
        string name
        string serial_number "único por empresa"
    }
    Measurement {
        datetime measured_at "inicio de la hora"
        float value
        string unit
    }
    Importacion {
        string archivo
        bool simulada
        int nuevas
        int repetidas
    }
    ProductAlert {
        float range_min
        float range_max
        string unit
    }
    ProductAlertEvent {
        bool is_resolved
    }
```

En pantalla, `Product` se llama Equipo y `Device` se llama Medidor.

Reglas que cuida la propia base de datos:

- Un equipo no puede tener dos lecturas importadas de la misma hora.
- Una tarifa es única por distribuidora, comuna, sector, red, código y fecha de vigencia. Por eso conviven la vigente y las anteriores.
- El nombre de un local y la serie de un medidor no se repiten dentro de una empresa. Si se borran, se pueden volver a usar.

## Cómo se calcula el costo

```mermaid
flowchart TD
    A["Equipo"] --> B{"¿La ficha indica<br>kWh por día?"}
    B -- Sí --> C["kWh al día × días × cantidad"]
    B -- No --> D{"¿Tiene potencia<br>y horas de uso?"}
    D -- Sí --> E["kW × % de uso × horas × cantidad"]
    D -- No --> F["Se informa como<br>«sin calcular»"]
    C --> G["Suma de kWh del local"]
    E --> G
    G --> H{"¿Copió precios<br>de su boleta?"}
    H -- Sí --> I["Precios de la boleta"]
    H -- No --> J["Tarifa oficial de su comuna"]
    I --> K["Energía + cargo fijo + potencia"]
    J --> K
```

Si falta un dato, la app lo pide. Nunca lo cuenta como cero.

## Cómo se carga un archivo de lecturas

```mermaid
sequenceDiagram
    actor D as Dueño
    participant V as Página de carga
    participant I as Importador
    participant B as Base de datos
    D->>V: Sube el CSV
    V->>B: Busca el local dentro de su empresa
    V->>I: leer_csv
    I->>I: Revisa tamaño, columnas, fechas, equipos y valores
    alt Hay errores
        I-->>D: Lista de filas por corregir, sin guardar nada
    else Archivo correcto
        I->>B: Abre una transacción
        I->>B: Busca lecturas que ya existan
        alt Otra lectura con distinto valor a la misma hora
            I-->>D: Aviso y no se guarda nada
        else Sin conflictos
            I->>B: Guarda la carga, las lecturas nuevas y sus alertas
            I-->>D: Cuántas se guardaron y cuántas ya estaban
        end
    end
```

## Cómo se decide que un consumo es raro

Se compara cada hora con la misma hora de hasta 20 días anteriores que tengan igual horario de apertura.

1. El valor habitual es la mediana. La variación normal se mide con la desviación absoluta mediana (MAD).
2. La tolerancia es la mayor entre 3 desviaciones, 25 % del valor habitual y 0,03 kWh.
3. Se avisa solo si dos horas seguidas quedan fuera.
4. Con menos de 5 días parecidos, no se opina.

Los resultados de esta detección, incluidos los que no la favorecen, están en el [análisis](../analisis/README.md).

## Seguridad y privacidad

| Riesgo | Cómo se controla |
|---|---|
| Ver datos de otra empresa | Las consultas pasan por `limitar_a_empresa`. Un registro ajeno responde 404, igual que si no existiera. |
| Usuario sin empresa | No ve nada. Ante la duda se niega el acceso. |
| Claves en el repositorio | `SECRET_KEY` se lee de `.env`, que no se sube. Sin ella la app no parte. |
| Formularios falsos | Protección CSRF de Django. |
| Archivos dañinos o enormes | Límite de 2 MB y 20.000 filas. Se leen como texto y no se guardan. |
| Conexión sin cifrar | Con `DEBUG` apagado se exige HTTPS y cookies seguras. |
| Datos personales | Se pide autorización al registrarse. Cada persona puede descargar sus datos y eliminar su cuenta. |

**Pendiente antes de abrirla al público:** límite de intentos de inicio de sesión, permisos por rol, correo real, PostgreSQL, copias de seguridad y registro de errores.
