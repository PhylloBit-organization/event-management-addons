# Contexto de traspaso — `sale_project_single_project`

Fecha: 2026-12-02 · Repo: `D:\GitHub\event-management-addons` · Odoo 18.0 Community

## 1. Requerimiento del cliente
> "Cada vez que usamos varios servicios que generan proyecto y tarea, se crean tantos proyectos como servicios de alquiler se seleccionan. ¿Es posible programar que se engloben solo en el proyecto asociado?"

La especificación técnica completa está en `sale_project_single_project_SPEC.md`: requisitos RF-1 a RF-10, tests T1 a T12 y criterios de aceptación.

## 2. Reglas del repo que hay que respetar (memoria del usuario)
- **Módulos genéricos:** nada de "AZA", Aguaflash ni Trasteros en nombres, campos, textos o README, aunque el SPEC y el CLAUDE.md usen `aza_`. Se usa `author: "andressmmc"` y licencia LGPL-3. Comprobar con `grep -ri aza <modulo>`.
- Prefijo de campos y métodos de este módulo: **`sps_`** (lo eligió el usuario).
- **Hacer commit al terminar cada tarea:** solo de los ficheros de esa tarea, nunca `oca/`, mensaje estilo OCA (`[ADD]/[IMP]/[FIX] modulo: ...`) con la línea `Co-Authored-By`. Sin push.
- Responder en español. Textos del código en inglés, traducción en `i18n/es.po`.
- En Windows no hay Docker, pero **sí hay Docker Engine dentro de WSL** (Ubuntu 24.04), y Claude puede lanzar los tests desde su shell. Ver el comando en la sección 7.

## 3. Estado actual
| Elemento | Estado |
|---|---|
| Código del módulo | Hecho |
| Lint (`py_compile` + `ruff` con reglas tipo OCA, 88 columnas) | Pasa |
| `grep -ri aza` | Sin coincidencias |
| Tests T1–T12 (+T6b) | **Escritos, NO ejecutados** |
| Commit | Hecho: `567f9b2 [ADD] sale_project_single_project: un proyecto por pedido de venta` (módulo + este informe), en `main`, sin push |
| Instalación/actualización en Odoo | No probada |

En el working tree hay otros cambios **ajenos a esta tarea**: `payroll_timesheet/models/*.py` modificados, `docker-compose.yml` y `odoo.conf` sin seguimiento. No incluirlos en los commits de este módulo.

## 4. Archivos del módulo
```
sale_project_single_project/
├── __init__.py, __manifest__.py      # 18.0.1.0.0, depends ["sale_project"], data []
├── models/project_project.py         # campo sps_merged_template_ids
├── models/sale_order_line.py         # toda la lógica
├── tests/test_single_project.py      # T1–T12 + T6b
├── i18n/es.po
└── README.rst                        # en español
```
No hay vistas, ACL ni record rules: no se crean modelos nuevos, solo un campo técnico en `project.project`.

## 5. Análisis del código nativo (verificado en odoo/odoo rama 18.0)
- `sale_project/models/sale_order.py::_action_confirm` llama a `order_line.sudo().with_company(company)._timesheet_service_generation()`. `sale.order.line.create()` también la llama para las líneas en estado `sale` (líneas añadidas a un pedido ya confirmado).
- `_timesheet_service_generation` reutiliza proyectos con dos mapas: `map_so_project[order]`, para productos sin plantilla, y `map_so_project_templates[(order, template)]`, para productos con plantilla.
  - **Causa raíz:** cada plantilla distinta da una clave distinta, así que se crea un proyecto por plantilla.
  - Tampoco reutiliza un `order.project_id` puesto a mano para las líneas `task_in_project`.
- Procesa primero las líneas `project_only`/`task_in_project` y **después** las `task_global_project`, que son las que rellenan `order.project_id` con el proyecto global.
- `_timesheet_create_project()` es el único sitio donde se crea un proyecto o se copia una plantilla, y solo se llama cuando el nativo decide crear uno.
- `project.map_tasks()` no sirve para fusionar porque hace `Command.set` sobre `tasks`. Su patrón sí se replica: `tasks.with_context(copy_project=True).copy(project._map_tasks_default_values(project))`, y después mover las subtareas que se quedaron en la plantilla.
- `sale.order.project_id` no tiene `check_company`. `project_account_id` es `related='project_id.account_id'`.

## 6. Diseño implementado (`models/sale_order_line.py`)
- **`_timesheet_create_project()` (override):**
  - Si `_sps_get_order_single_project()` devuelve un proyecto: escribe `project_id` en la línea, fusiona la plantilla y devuelve ese proyecto.
  - Si no: llama a `super()` y, si la línea tiene plantilla, la registra en `sps_merged_template_ids`.
- **`_timesheet_service_generation()` (override):** llama a `super()` y después a `_sps_rename_grouped_projects()` (RF-6). Se hace aquí porque las líneas con la misma plantilla no pasan por `_timesheet_create_project`.
- **`_sps_get_order_single_project()`:** busca primero una línea hermana del mismo pedido que ya tenga proyecto. Si no hay, usa `order.project_id` cuando sea reutilizable. **RF-9:** si el proyecto es de otra compañía, escribe en el chatter del pedido y devuelve vacío, de modo que se aplica el comportamiento nativo.
- **`_sps_order_project_is_reusable()` (RF-8):** rechaza `order.project_id` si coincide con el proyecto global de alguna línea `task_global_project` (`product.with_company(...).project_id` o el proyecto de su tarea).
  - En la primera pasada, el bucle global aún no ha rellenado `order.project_id`, así que un valor presente es manual o viene de una pasada anterior.
- **`_sps_merge_template_into_project(project)` (RF-4):**
  - Idempotente: no hace nada si la plantilla ya está en `sps_merged_template_ids` o si es el propio proyecto.
  - Añade las etapas (`type_ids`) de la plantilla.
  - Copia las tareas raíz y sus subtareas y las enlaza a la línea con `sale_line_id`, `partner_id` y, en las subtareas, `sale_order_id`.
  - Quita los enlaces a los hitos de la plantilla.
- **`_sps_project_base_name()`:** devuelve `"<ref cliente> - <pedido>"` o `"<pedido>"`. No llama a `_timesheet_create_project_prepare_values()` porque esa función crea cuentas analíticas.
- **`_sps_rename_grouped_projects()`:** solo renombra si el proyecto lo generó el pedido (`reinvoiced_sale_order_id == order`) y agrupa 2 o más líneas. Un proyecto elegido a mano nunca se renombra.
- **Decisión §4.4 del SPEC:** se eligió la opción (a), el campo Many2many `sps_merged_template_ids` (tabla `project_project_sps_merged_template_rel`, `copy=False`).

## 7. Tests (`TestSaleProjectCommon`, `post_install`, `-at_install`)
- Las fixtures propias son 3 plantillas (A, B, C), cada una con una etapa, una tarea raíz y una subtarea, y productos `task_in_project`/`project_only` con y sin plantilla.
- La línea global usa `product_delivery_manual2` del common, con su proyecto `project_global`.
- Escenarios cubiertos: T1–T12 del SPEC, más T6b (una línea añadida a un pedido cuyo `project_id` ya es el proyecto global).
- En T12, el proyecto de la otra compañía se crea con `allow_timesheets=False` si `hr_timesheet` está instalado, para que no herede una cuenta analítica de esa compañía.

Comando local, desde la herramienta Bash, a través de WSL. `docker-compose.yml` y `odoo.conf` están en la raíz del repo. Los logs van a `~/odoo-logs/`, no a `/tmp`, porque WSL puede reiniciarse entre llamadas. Al leer el log, pasarlo por `tr -d '\0'`.
```bash
wsl.exe -e bash -lc 'mkdir -p ~/odoo-logs && cd /mnt/d/GitHub/event-management-addons && docker compose run --rm -T odoo odoo -d sps_test -i sale_project_single_project --test-enable --test-tags /sale_project_single_project --stop-after-init --without-demo=all --load-language=es_ES > ~/odoo-logs/sps_test.log 2>&1'
```
Las bases de test (`sps_test`) son desechables. Equivalente en el servidor: `docker compose exec odoo odoo -d <db_test> -i sale_project_single_project --test-enable --test-tags /sale_project_single_project --stop-after-init`.

## 8. Puntos de riesgo a revisar si fallan los tests
- **T7:** para cancelar se usa `order._action_cancel()` en lugar de `action_cancel()`, para evitar el asistente. Confirmar que existe en la 18.0.
- **T2:** asume que las subtareas copiadas quedan con `parent_id` igual a la raíz copiada, dentro del proyecto. Las subtareas pueden quedar con `display_in_project=True`, igual que en el nativo.
- **T2/T3:** los nombres de las tareas de plantilla se conservan gracias al contexto `copy_project=True`. Si no, aparecería el sufijo "(copy)".
- La comparación de `assertIn(template.type_ids, project.type_ids)` se hace sobre recordsets de un elemento.

## 9. Limitaciones conocidas (documentadas en el README)
- Las líneas `task_global_project` mantienen el comportamiento nativo (RF-10).
- No se fusionan los hitos de las plantillas añadidas.
- Si el proyecto manual del pedido no tiene cuenta analítica, el nativo puede crear una cuenta huérfana antes de llamar al override.
- No hay migración retroactiva de pedidos ya confirmados.

## 10. ¿Cumple el requerimiento? (respuesta dada al usuario)
Sí, siempre que la causa sea la del SPEC: **servicios con plantillas de proyecto distintas**. Hay que verificarlo en los productos reales (pestaña Ventas: *Crear en pedido* y *Plantilla de proyecto*). Sin plantillas, Odoo ya agrupa por pedido, así que si el problema aparece sin plantillas la causa es otra. Los servicios "Tarea en proyecto existente" no se agrupan; hacerlo sería una ampliación.

## 11. Próximos pasos
1. Ejecutar los tests en local vía WSL (sección 7) y corregir lo que falle (ver sección 8). Hacer commit de cada corrección.
2. Comprobar que el módulo instala (`-i`) y actualiza (`-u`) sin errores, con `es_ES` cargado.
3. Hacer una prueba manual con un pedido de varios servicios de alquiler de su catálogo.
4. Confirmar la configuración real de los productos (punto 10).
