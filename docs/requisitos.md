# Requisitos

Cada requisito indica la prueba automática que lo comprueba. Ejecuta todas con `python manage.py test`.

## Problema

El dueño de una pyme recibe una boleta que mezcla energía, potencia y cargos fijos. No sabe qué equipo pesa más, si su clasificación de punta corresponde ni qué puede revisar una fiscalización.

**Usuarios:** dueño o encargado de una pyme chilena, y administrador de la plataforma.

**Fuera de alcance:** fabricar o controlar equipos, emitir certificados y reemplazar a un instalador autorizado.

## Funcionales

| N.º | La app debe… | Prueba |
|---|---|---|
| RF1 | Registrar una empresa con su primer usuario | `test_crea_usuario_y_empresa_e_inicia_sesion` |
| RF2 | Guardar locales con comuna, horario y tarifa | `test_crear_y_editar_un_local_con_otro_horario` |
| RF3 | Estimar el costo mensual por equipo y por local | `test_costo_completo` |
| RF4 | Informar los equipos sin datos en vez de contarlos como cero | `test_un_equipo_sin_datos_se_informa_y_no_cuenta_como_cero` |
| RF5 | Ofrecer tarifas oficiales con su fuente | `test_todas_tienen_fuente_y_precios_posibles` |
| RF6 | No elegir una tarifa cuando hay más de una posible | `test_si_hay_varias_redes_no_adivina` |
| RF7 | Aceptar los precios de la boleta | `test_reemplazan_a_la_tarifa_cargada` |
| RF8 | Indicar cuándo rigen las horas de punta | `test_limites_de_la_hora` |
| RF9 | Estimar si el local está presente en punta | `test_la_mitad_exacta_ya_es_presente` |
| RF10 | Aconsejar según el rubro, con la norma de cada punto | `test_cada_rubro_recibe_sus_propias_reglas` |
| RF11 | Cargar lecturas por hora desde un CSV | `test_guarda_la_hora_y_los_kwh` |
| RF12 | Avisar consumos fuera de lo habitual | `test_encuentra_las_fallas_insertadas_en_datos_simulados` |
| RF13 | Comparar el local con el promedio de su comuna | `test_inicio_muestra_la_comparacion_y_su_fuente` |
| RF14 | Permitir descargar los datos propios | `test_la_descarga_solo_incluye_lo_propio` |
| RF15 | Permitir eliminar la cuenta | `test_eliminar_borra_de_verdad_y_no_toca_a_la_otra_empresa` |

## No funcionales

| N.º | Requisito | Prueba o evidencia |
|---|---|---|
| RNF1 | Una empresa no puede ver datos de otra | `test_abrir_un_registro_ajeno_responde_404` |
| RNF2 | Una empresa no puede modificar datos de otra | `test_no_se_puede_mover_un_producto_a_un_dispositivo_ajeno` |
| RNF3 | Una carga se guarda completa o no se guarda | `test_una_fila_mala_impide_guardar_todo_y_dice_cual_es` |
| RNF4 | Repetir una carga no duplica datos | `test_subir_dos_veces_el_mismo_archivo_no_duplica` |
| RNF5 | Los datos simulados se muestran como simulados | `test_rotula_los_datos_simulados` |
| RNF6 | No se guardan datos personales sin autorización | `test_no_guarda_datos_sin_autorizacion` |
| RNF7 | Cada pliego nuevo conserva el anterior | `test_un_pliego_nuevo_mueve_los_locales_y_conserva_el_anterior` |
| RNF8 | Funciona en celular y computador | Revisión manual. No hay prueba automática. |

## Pendientes

- Boletas, gastos de mantención y proveedores.
- Permisos distintos por rol.
- Uso sin conexión a internet.
- Actualización mensual de tarifas con menos trabajo manual.
- Validación con dueños reales. Hasta ahora nadie externo la ha probado.
