# Especificación técnica — `aza_sale_project_single_project`

**Destinatario:** Claude Code (desarrollo del módulo)
**Plataforma:** Odoo 18.0 Community · Python 3.10+ · PostgreSQL 16 · despliegue Docker
**Cliente:** Grupo AZA Animaciones (entorno multi-compañía: AZA Animaciones, Aguaflash, Trasteros Urbanos C.B.)
**Decisión de negocio tomada:** **un único proyecto por pedido de venta** (opción 1). Todas las líneas de servicio de un pedido que generen proyecto/tarea deben acabar en ese mismo proyecto.

---

## 1. Problema

Al confirmar un pedido de venta con varios servicios (servicios de alquiler/eventos) configurados para generar proyecto y tarea, Odoo crea **un proyecto por cada servicio** en lugar de agruparlos. El resultado es una proliferación de proyectos por pedido, difícil de gestionar para operaciones (cuadrantes de monitores, montajes, logística).

**Resultado deseado:** un pedido = un proyecto. Cada línea de servicio = una tarea dentro de ese proyecto.

---

## 2. Análisis del comportamiento nativo (Odoo 18, `addons/sale_project/models/sale_order_line.py`)

Verificado contra la rama `18.0` del repositorio oficial de Odoo.

### 2.1 Valores de `product.template.service_tracking`
| Valor | Comportamiento |
|---|---|
| `no` | No genera nada |
| `task_global_project` | Crea una tarea en el proyecto fijado en el producto (`product.project_id`); si el producto no tiene proyecto, usa `sale.order.project_id`; si tampoco, `UserError` |
| `task_in_project` | Crea proyecto (o reutiliza) + una tarea por línea |
| `project_only` | Crea proyecto (o reutiliza), sin tarea |

### 2.2 Lógica de `_timesheet_service_generation()`
- Las líneas `project_only` / `task_in_project` se procesan ordenadas por `(sequence, id)`.
- Se mantienen **dos mapas de reutilización**:
  - `map_so_project = {order_id: project}` → para productos **sin** `project_template_id`.
  - `map_so_project_templates = {(order_id, template_id): project}` → para productos **con** plantilla.
- La función local `_can_create_project(sol)` decide si se crea un proyecto nuevo:
  - Con plantilla: crea si `(order, template)` no está en el mapa.
  - Sin plantilla: crea si `order` no está en el mapa.
- Al crear el primer proyecto, si `order.project_id` está vacío, Odoo lo rellena con ese proyecto.
- Después procesa las líneas `task_global_project`.

### 2.3 Causa raíz
**Cada producto de servicio tiene una `project_template_id` distinta**, así que la clave `(pedido, plantilla)` es diferente en cada línea y Odoo crea un proyecto por plantilla. Sin plantillas, el nativo ya agrupa en un proyecto por pedido.

Además, aunque el usuario haya fijado manualmente `sale.order.project_id` antes de confirmar, las líneas `task_in_project` **no lo reutilizan** en el nativo (solo miran `so_line.project_id` y los mapas), por lo que también se crea un proyecto nuevo.

### 2.4 Por qué hace falta módulo (y no solo configuración)
Quitar las plantillas de los productos resolvería el agrupamiento, pero AZA necesita **mantener plantillas por servicio** (cada servicio aporta su propio set de tareas/etapas). Por eso se requiere un módulo que agrupe en un proyecto por pedido **respetando las tareas de cada plantilla**.

---

## 3. Requisitos funcionales

**RF-1 — Un proyecto por pedido.** Al confirmar un pedido, todas las líneas con `service_tracking in ('project_only', 'task_in_project')` deben quedar vinculadas (`sale.order.line.project_id`) al **mismo** proyecto, independientemente de si sus productos tienen plantillas iguales, distintas o ninguna.

**RF-2 — Primer proyecto según el nativo.** La primera línea (por `sequence, id`) que necesite proyecto lo crea con la lógica nativa (`super()`), incluida la copia de su plantilla si la tiene.

**RF-3 — Respetar `sale.order.project_id` manual.** Si el usuario fijó un proyecto en el pedido antes de confirmar, ese proyecto es "el proyecto asociado" y se reutiliza para todas las líneas (no se crea ninguno). Ver guarda en RF-8.

**RF-4 — Fusión de plantillas.** Cuando una línea reutiliza el proyecto existente y su producto tiene una `project_template_id` **distinta** de la que originó el proyecto (o el proyecto no venía de plantilla), se deben **copiar las tareas de esa plantilla** dentro del proyecto existente:
- Copiar `template.tasks` (tareas raíz y sus subtareas, preservando jerarquía) con `project_id = proyecto existente`.
- Asignar a las tareas copiadas `sale_line_id = línea actual`, `partner_id = cliente del pedido`; en subtareas, además `sale_order_id = pedido`.
- Añadir las etapas (`type_ids`) de la plantilla al proyecto existente para que las tareas no queden en etapas no vinculadas.
- No copiar dos veces la misma plantilla en el mismo proyecto (idempotencia ante re-confirmaciones).

**RF-5 — Tareas por línea (`task_in_project`).** Debe seguir creándose la tarea de la línea dentro del proyecto único (comportamiento nativo tras resolver el proyecto).

**RF-6 — Nombre del proyecto.** Si el proyecto se creó desde una plantilla, el nativo lo nombra `"<pedido> - <plantilla>"`. Cuando el pedido acaba conteniendo **más de una** línea que genera proyecto, renombrar el proyecto al nombre base nativo (`"<ref cliente> - <pedido>"` o `"<pedido>"`), sin sufijo de plantilla ni de producto. Con una sola línea, dejar el nombre nativo intacto.

**RF-7 — Re-confirmación / líneas añadidas.** Si el pedido se cancela, pasa a borrador y se reconfirma, o se añaden líneas a un pedido ya confirmado, las nuevas líneas deben ir al proyecto ya existente del pedido; nunca duplicar proyectos ni tareas.

**RF-8 — Guarda con proyectos globales.** `order.project_id` también puede haberlo rellenado el nativo desde una línea `task_global_project` (proyecto fijo del producto). En ese caso **no** debe usarse como proyecto del pedido para las líneas `task_in_project`/`project_only`. Criterio sugerido: reutilizar `order.project_id` solo si:
- fue fijado por el usuario antes de confirmar, **o**
- es un proyecto generado por este pedido (`project.reinvoiced_sale_order_id == order` o `project.sale_line_id.order_id == order`),

y **no** coincide con el `project_id` de producto de ninguna línea `task_global_project` del pedido. Claude Code debe implementar la detección más robusta posible y documentarla en el código.

**RF-9 — Multi-compañía.** El proyecto reutilizado debe pertenecer a la misma compañía que la línea (`company_id`). Si no coincide, caer en el comportamiento nativo (crear proyecto) y dejar traza en el chatter del pedido.

**RF-10 — Fuera de alcance: `task_global_project`.** Las líneas con proyecto fijo en el producto conservan el comportamiento nativo (su proyecto fijo es intencionado). No se redirigen al proyecto del pedido.

---

## 4. Diseño técnico

### 4.1 Estructura del módulo
```
aza_sale_project_single_project/
├── __init__.py
├── __manifest__.py
├── models/
│   ├── __init__.py
│   └── sale_order_line.py
├── tests/
│   ├── __init__.py
│   └── test_single_project.py
├── i18n/
│   └── es.po
└── README.rst
```

### 4.2 Manifest
```python
{
    "name": "AZA - Un proyecto por pedido de venta",
    "summary": "Agrupa en un único proyecto todas las líneas de servicio de un pedido, fusionando plantillas",
    "version": "18.0.1.0.0",
    "category": "Sales/Sales",
    "license": "LGPL-3",
    "author": "AZA Animaciones",
    "depends": ["sale_project"],
    "data": [],
    "installable": True,
    "application": False,
}
```
**Dependencia única: `sale_project`.** No depender de ningún módulo de alquiler: en Odoo 18 Community el alquiler nativo (`sale_renting`) es Enterprise, así que el módulo debe ser agnóstico al módulo de alquiler que se use (OCA o productos de servicio propios). Funciona sobre cualquier `sale.order.line` de servicio.

### 4.3 Punto de herencia recomendado
`_can_create_project` es una función **local** dentro de `_timesheet_service_generation`, no un método heredable. Evitar reescribir el método completo (rompería compatibilidad con parches de Odoo). Punto de entrada recomendado: **`_timesheet_create_project()`**, que el nativo solo llama cuando ha decidido crear un proyecto. Interceptarlo y devolver el proyecto del pedido si ya existe.

Boceto orientativo (Claude Code debe completarlo, refactorizar en métodos privados y cubrir RF-4, RF-6, RF-8 y RF-9):

```python
from odoo import models


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    def _aza_get_order_single_project(self):
        """Devuelve el proyecto único del pedido si ya existe, o vacío."""
        self.ensure_one()
        sibling = self.search([
            ("order_id", "=", self.order_id.id),
            ("id", "!=", self.id),
            ("project_id", "!=", False),
            ("product_id.service_tracking", "in", ["project_only", "task_in_project"]),
        ], order="sequence, id", limit=1)
        project = sibling.project_id
        if not project and self._aza_order_project_is_reusable():
            project = self.order_id.project_id
        if project and project.company_id and project.company_id != self.company_id:
            return self.env["project.project"]
        return project

    def _aza_order_project_is_reusable(self):
        """RF-8: no reutilizar proyectos globales de productos task_global_project."""
        ...

    def _aza_merge_template_into_project(self, project):
        """RF-4: copia tareas/subtareas y etapas de la plantilla de la línea."""
        ...

    def _timesheet_create_project(self):
        self.ensure_one()
        project = self._aza_get_order_single_project()
        if not project:
            return super()._timesheet_create_project()
        self.project_id = project
        if self.product_id.project_template_id:
            self._aza_merge_template_into_project(project)
        self._aza_rename_project_if_grouped(project)  # RF-6
        return project
```

**Atención:** tras el `return` de `_timesheet_create_project`, el nativo guarda el proyecto en `map_so_project` o en `map_so_project_templates[(order, template)]`. Como cada línea con plantilla distinta tiene una clave diferente, el nativo seguirá llamando a `_timesheet_create_project` por cada plantilla nueva, que es justo donde el override intercepta. Verificar con tests que no queda ningún camino en el que se llame a `project.create`/`template.copy` fuera de ese método.

### 4.4 Idempotencia de la fusión (RF-4)
Para no copiar dos veces una misma plantilla, registrar qué plantillas se han fusionado en el proyecto. Opciones (Claude Code elige y justifica):
- a) Campo técnico `aza_merged_template_ids = fields.Many2many('project.project')` en `project.project` (requiere `_inherit` de `project.project`; añadir `project` a depends si hace falta, aunque ya viene vía `sale_project`).
- b) Detectar por existencia de tareas con `sale_line_id = línea actual` en el proyecto.

Preferencia: **(a)**, explícita y trazable.

---

## 5. Tests (`TransactionCase`, tag `post_install`, `-at_install`)

Partir de `odoo.addons.sale_project.tests.common.TestSaleProjectCommon` si encaja; si no, montar datos propios.

| # | Escenario | Resultado esperado |
|---|---|---|
| T1 | 3 líneas `task_in_project` **sin** plantilla | 1 proyecto, 3 tareas (no regresión del nativo) |
| T2 | 3 líneas `task_in_project` con **3 plantillas distintas** | 1 proyecto; 3 tareas de línea + tareas de las 3 plantillas; etapas de las 3 plantillas en `type_ids` |
| T3 | 2 líneas con la **misma** plantilla | 1 proyecto; tareas de plantilla copiadas una sola vez |
| T4 | Mezcla `project_only` + `task_in_project` con y sin plantilla | 1 proyecto |
| T5 | `order.project_id` fijado manualmente antes de confirmar | 0 proyectos nuevos; todo en el proyecto manual |
| T6 | Pedido con línea `task_global_project` (proyecto fijo en producto) + 2 líneas `task_in_project` | Tarea global en su proyecto fijo; las otras 2 en un proyecto propio del pedido (RF-8, RF-10) |
| T7 | Confirmar → cancelar → borrador → confirmar | Sin proyectos ni tareas duplicados |
| T8 | Añadir una línea nueva a pedido ya confirmado | Va al proyecto existente |
| T9 | Una sola línea con plantilla | Nombre nativo `"<pedido> - <plantilla>"` intacto |
| T10 | Varias líneas | Proyecto renombrado al nombre base del pedido (RF-6) |
| T11 | Dos pedidos distintos confirmados a la vez (`(so1 | so2).action_confirm()`) | Un proyecto por pedido, sin mezclar |
| T12 | Proyecto del pedido en otra compañía | Comportamiento nativo + mensaje en chatter (RF-9) |

---

## 6. Criterios de aceptación
1. Todos los tests T1–T12 pasan: `odoo-bin -d <db> -i aza_sale_project_single_project --test-enable --test-tags /aza_sale_project_single_project --stop-after-init`.
2. Instalar el módulo no altera pedidos ya confirmados (sin migración retroactiva).
3. Desinstalar el módulo devuelve el comportamiento nativo sin errores.
4. Código conforme a pylint-odoo/OCA (pre-commit), sin `print`, sin `sudo()` innecesarios, docstrings en métodos nuevos.
5. Cadenas traducibles con `_()` / `self.env._()` y `i18n/es.po` generado.
6. `README.rst` con: problema, comportamiento, configuración necesaria (ninguna), limitaciones (RF-10) y créditos.

---

## 7. Fuera de alcance (posibles iteraciones futuras)
- Redirigir líneas `task_global_project` al proyecto del pedido.
- Opción configurable por compañía/producto para activar o desactivar el agrupamiento (si en el futuro alguna filial quiere el comportamiento nativo, añadir un booleano en `res.config.settings` por compañía).
- Agrupar por cliente o por proyecto fijo (opciones 2 y 3 descartadas).

---

## 8. Instrucciones operativas para Claude Code
1. Antes de codificar, leer el fuente real de `addons/sale_project/models/sale_order_line.py` de la versión 18.0 instalada en el contenedor (puede haber parches menores respecto a lo descrito en §2) y ajustar el punto de herencia si algo difiere.
2. Commits atómicos y descriptivos (estructura → modelo → fusión de plantillas → tests → i18n/README).
3. Ejecutar los tests contra una base de datos de prueba, nunca contra producción.
4. Al terminar, entregar un resumen de decisiones tomadas en RF-8 y §4.4.
