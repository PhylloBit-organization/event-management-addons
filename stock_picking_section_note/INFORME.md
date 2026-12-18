# Revisión de `stock_picking_section_note` (18.0.1.0.0 → 18.0.1.0.1)

Revisión desde cero de los 4 módulos contra el código de **Odoo 18.0 CE**
(`odoo/odoo`, rama 18.0) y **OCA `account-invoicing` 18.0**
(`stock_picking_invoicing` 18.0.2.0.2 y `sale_stock_picking_invoicing`).
No se ha tocado el core.

> **Tests sin ejecutar.** En esta máquina no hay Docker, WSL ni PostgreSQL, así
> que no he podido levantar Odoo. Los archivos Python compilan
> (`py_compile`, Python 3.12) y todas las API usadas se han comprobado contra el
> código del 18.0. Los tests deben ejecutarse en el entorno de pruebas antes de
> llegar a producción (sección «Despliegue», paso 4).

---

## 1. Causa del error

```
stock/models/stock_picking.py:762  _compute_products_availability
    float_compare(..., precision_rounding=move.product_id.uom_id.rounding)
AssertionError: precision_rounding must be positive, got 0.0
```

`products_availability` es un campo calculado sin almacenar que leen el
formulario y la lista de albaranes. Para cada entrega **saliente** en estado
`waiting`, `confirmed` o `assigned`, el core recorre **todos** los
`picking.move_ids` y compara cada uno con el redondeo de la unidad **del
producto**. Una sección o nota no tiene producto: `product_id.uom_id.rounding`
vale `0.0` y `float_compare` aborta.

El módulo ya había previsto que el core lee `product_uom.rounding` (por eso pone
Unidades a las secciones), pero esta línea lee el redondeo de
`product_id.uom_id`, que no se puede rellenar sin producto.

Por qué aparece al pulsar «Entregas» o al volver a abrir la entrega tras editar
la sección: confirmar la venta crea la entrega confirmada con sus secciones, y
cualquier apertura del albarán calcula el campo. Los tests originales nunca leían
`products_availability`, por eso no lo detectaban. También fallaba al **añadir
una sección a mano** en una entrega confirmada (lo calcula el onchange del
formulario).

**Corrección** (`stock_picking_section_note/models/stock_picking.py`): los
albaranes **sin** secciones pasan por `super()` sin cambios. Los que **tienen**
secciones o notas reciben el mismo cálculo del core, pero solo sobre sus líneas de
producto. Hay que reimplementarlo (unas 20 líneas) porque el core lee
`picking.move_ids` dentro de su propio bucle y no se puede filtrar antes. Los
textos («Disponible», «No disponible», «Esp. …») se traducen con las
traducciones del módulo `stock` (`get_translation("stock", …)`), así que lo que
ve el usuario no cambia.

---

## 2. Tabla de hallazgos

Gravedad: **Crítica** = bloquea el uso diario · **Alta** = bloquea una función ·
**Media** = datos o comportamiento incorrectos · **Baja** = estética o caso
límite.

### 2.1 Corregidos

| # | Dónde (core / OCA) | Escenario que lo dispara | Gravedad | Corrección |
|---|---|---|---|---|
| 1 | `stock/models/stock_picking.py:762` `_compute_products_availability` | Abrir (o listar) una entrega saliente confirmada o reservada con secciones o notas; añadir una sección a una entrega confirmada | **Crítica** | Cálculo solo sobre las líneas de producto en los albaranes con secciones (`stock_picking.py`) |
| 2 | OCA `stock_picking_invoicing/wizards/stock_invoice_onshipping.py:124` (`get_partner_sum`) → `models/stock_move.py:35` `product.ensure_one()` | «Facturar desde albarán» agrupando por **Cliente** o **Cliente/Producto** con un albarán que tiene secciones: `Expected singleton: product.product()` | **Alta** | `_get_price_unit_invoice` devuelve 0 para secciones y notas (`_invoicing/models/stock_move.py`) |
| 3 | Permisos: `sale_stock/security/ir.model.access.csv:3`, `purchase_stock/…:7`, `stock/…:16` (sin `unlink` en `stock.move`) | Un comercial, comprador o usuario de inventario **borra una sección** de un pedido confirmado, o la sincronización elimina una fila obsoleta: `AccessError` | **Media‑Alta** | Nuevo `stock.move._unlink_display_moves()`: borra **solo** filas `display_type` con `sudo()`. Lo usan la sincronización y los `unlink` de las líneas de venta y compra |
| 4 | `stock/models/stock_picking.py:1506` `action_split_transfer` (`backorder_moves += …quantity == 0`) | «Dividir» un albarán: todas las secciones y notas se iban al albarán nuevo y el original se quedaba sin ellas | **Media** | `_create_backorder` quita las secciones de `backorder_moves`; luego se copian por producto, como en cualquier backorder |
| 5 | `stock/models/stock_move.py:698` (`default_get` → `additional=True`) + `stock_picking.py:1594` `_autoconfirm_picking` | Secciones creadas en un albarán ya confirmado (desde la venta o compra, en backorders o a mano): quedaban `additional=True`, así que **cada guardado del albarán volvía a ejecutar `action_confirm`** y el planificador (`_trigger_scheduler`) | **Media‑Baja** | `create()` también fuerza `additional=False`. **Script de migración** `18.0.1.0.1/post-migration.py` que limpia las filas existentes |
| 6 | `stock/models/stock_picking.py:932` `_compute_show_check_availability` | Todas las líneas de producto recogidas: el botón «Comprobar disponibilidad» seguía visible porque las secciones nunca están `picked` | Baja | Ajuste tras `super()` |
| 7 | `stock/models/stock_picking.py:715` `_compute_has_tracking` | `has_tracking` de una sección es `False`, y `False != 'none'`, así que todo albarán con secciones parecía trazado (botón «Trazabilidad» en albaranes hechos sin lotes) | Baja | Recalcula solo con las líneas de producto |
| 8 | `stock/models/stock_picking.py:1209` `action_cancel` | Un albarán solo con secciones y notas no se podía cancelar (seguía en borrador) | Baja | Se fuerza `cancel`, igual que hace el core con los albaranes vacíos |
| 9 | OCA `stock_invoice_onshipping.py:401` `_group_moves` | Una sección marcada «A facturar» por importación o escritura directa (sin pasar por `_update_invoice_state`) se convertía en una línea de factura sin producto | Baja | El asistente descarta las secciones antes de agrupar (`_invoicing/wizards/stock_invoice_onshipping.py`) |

### 2.2 Revisados y seguros («no aplica»)

| Área | Dónde | Por qué no rompe |
|---|---|---|
| Pronóstico de la línea | `stock/models/stock_move.py:491-523` `_compute_forecast_information` | Sin producto almacenable cae en `not_product_moves`: `forecast_availability = product_qty = 0`. Nunca llega a la rama con `product_id.uom_id.rounding` |
| Cantidades y conversiones | `stock_move.py:344` `_compute_product_qty`, `stock_picking.py:889` `_compute_shipping_volume`, `stock_account` analítica | `uom.uom._compute_quantity` (`uom_uom.py:219`) devuelve `qty` si `to_unit` está vacío o `qty == 0` |
| Estado del albarán | `stock_picking.py:799` `_compute_state`, `stock_move.py:1289` `_get_relevant_state_among_moves` | Lo resuelve el `_compute_state` del módulo; el estado relevante ignora las líneas canceladas. Las dependencias del override se heredan (`fields.py:576`, `resolve_mro`) |
| Confirmar, reservar, validar | `stock_picking.py:1184, 1197, 1263`; `stock_move.py:2090` | Filtros del módulo en `_action_confirm/_assign/_done`, y además el core excluye `cancel` |
| Unir líneas | `_merge_moves` solo desde `_action_confirm` | Filtrado |
| Backorders estándar | `stock_picking.py` `_get_moves_to_backorder` (excluye `cancel`) | El módulo copia las secciones de los productos que pasan al pendiente |
| Devoluciones | `stock/wizard/stock_picking_return.py:114` | Salta las líneas canceladas; el albarán de devolución se copia con `move_ids: []` |
| Valoración | `stock_account/models/stock_move.py:341` | Cantidad 0: no se valora; la analítica salta `cancel` |
| Informe de recepción | `stock/report/report_stock_reception.py:200` | Filtra productos almacenables y no canceladas |
| Albarán PDF | Plantillas del módulo; tabla de pendientes del core (`report_deliveryslip.xml:176`) filtra `product_uom_qty` | Sin cambios |
| sale_stock | `sale_stock/models/stock.py:137` (líneas añadidas en la entrega), `qty_delivered` por `sale_line_id` | Las secciones no están recogidas y no tienen `sale_line_id` (usan `sale_display_line_id`) |
| purchase_stock | `qty_received` por `purchase_line_id`; `picking.purchase_id` es un related a través de `move_ids.purchase_line_id` | Las secciones no tienen `purchase_line_id` |
| Facturación OCA por albarán | `stock_invoice_onshipping.py:178` `first(x.move_ids).location_*` | Las secciones llevan las ubicaciones del albarán, así que el resultado es el mismo |
| Facturación OCA de venta | `sale_stock_picking_invoicing/wizards/…` | Las secciones de la factura salen del **pedido**, no del albarán |
| Cambiar el tipo de una línea de pedido | `sale_order_line.py:1303`, `purchase_order_line.py:214` | El core lo prohíbe; la sincronización no tiene que seguirlo |

### 2.3 No corregidos (bajo impacto, decisión consciente)

| Dónde | Escenario | Gravedad | Motivo |
|---|---|---|---|
| `stock_picking.py:1392` `_sanity_check` | Validar un albarán **solo** con secciones da «no hay cantidades» en vez de «albarán vacío» | Baja | Se bloquea igual; solo cambia el mensaje |
| Análisis de movimientos (`read_group` por producto) | Las secciones aparecen como un grupo «Ninguno» y canceladas | Baja | Estético; los informes SQL del core usan `INNER JOIN` o filtros de estado |
| Vista kanban (móvil) de líneas | La sección se muestra como una tarjeta sin producto | Baja | Estético; habría que cambiar una vista del core |
| `show_details_visible` / `show_lots_*` en secciones | `has_tracking = False ≠ 'none'` | Baja | El widget del módulo solo pinta el texto de la fila; nunca se ven |

---

## 3. Lógica propia de los módulos

| Tema | Resultado |
|---|---|
| Editar, añadir y borrar secciones del pedido | Correcto. El borrado daba `AccessError` a usuarios no responsables (**#3, corregido**) |
| **Reordenar** líneas del pedido confirmado | No se sincroniza (diseño del autor: «se renumera solo al añadir una fila»). Si se arrastra un producto a otra sección del pedido, la entrega no cambia hasta que haya otra sincronización. **Riesgo pendiente**, no lo cambio para no alterar el comportamiento |
| Varias entregas y varios pasos | Cada albarán recibe las secciones de sus productos; en ventas sigue `move_dest_ids` hasta 5 niveles. En compras con 2 o 3 pasos solo la **recepción** (primer paso) recibe secciones, porque solo ahí está `purchase_line_id` |
| Backorders | Correctos. El enlace (`copy=True`) mantiene el pendiente sincronizado con el pedido. «Dividir» estaba mal (**#4, corregido**) |
| Cancelar y duplicar el pedido | Correcto (test añadido): el albarán cancelado se queda como está y la copia crea sus propias secciones enlazadas a sus líneas |
| Devoluciones abiertas de una venta | Sus líneas conservan `sale_line_id`, así que una sincronización posterior también les añade secciones. Inofensivo; queda anotado |
| Multiempresa | Las filas se crean con la compañía del albarán; la unidad es global. El `sudo()` del borrado solo actúa sobre filas que el usuario ya ha encontrado con su `search` (respeta las reglas de registro) |
| `uninstall_hook` | **Necesario**: sin él quedarían movimientos sin producto que el core (p. ej. el #1) no soporta, y no se podría restaurar el `NOT NULL` de `product_id`. Pero **borra también las secciones de los albaranes hechos** (historial). No lo cambio; aviso en el README y en el despliegue |
| Rendimiento | La disponibilidad mantiene el prefetch del core. `_has_display_move` es lineal sobre `move_ids` (ya en caché). La sincronización crea las filas una a una y renumera con escrituras individuales solo al añadir; es aceptable, pero con pedidos de cientos de líneas y muchos albaranes abiertos puede notarse (**riesgo pendiente**) |

---

## 4. Cambios por módulo

Todos pasan de **18.0.1.0.0 a 18.0.1.0.1**. Ningún cambio de estructura (ni
campos ni columnas nuevas).

### `stock_picking_section_note`
- `models/stock_picking.py`
  - `_compute_products_availability`: **corrige el error de producción** (#1).
  - `_compute_has_tracking`, `_compute_show_check_availability` (#6, #7).
  - `action_cancel` (#8).
  - `_create_backorder`: no pasa las secciones de «Dividir» al albarán nuevo (#4).
  - `_sync_display_moves`: borra las filas obsoletas con `_unlink_display_moves` (#3).
- `models/stock_move.py`
  - `_unlink_display_moves()` (#3).
  - `create()`: también `additional=False` (#5).
- `migrations/18.0.1.0.1/post-migration.py`: limpia `additional`, `picked` y `state` de las secciones existentes (#5).
- Tests (`tests/common.py`, `tests/test_stock_picking_section_note.py`): +9 tests y uno ampliado: disponibilidad confirmada, reservada y «No disponible» comparada con un albarán gemelo sin secciones; disponibilidad tras editar la sección; botón «Comprobar disponibilidad»; trazabilidad; «Dividir»; devolución; cancelar un albarán solo con secciones; `additional`; backorder que se abre sin error.
- `readme/DESCRIPTION.md` (aviso de desinstalación), `readme/HISTORY.md`.

### `stock_picking_section_note_sale`
- `models/sale_order_line.py`: `unlink` usa `_unlink_display_moves` (#3).
- Tests: +6: botón «Entregas» con sección y nota (**reproduce el error**); «Entregas» tras editar la sección; entrega parcial con backorder (y sincronización posterior, `qty_delivered`); devolución (`qty_delivered` baja); cancelar y duplicar el pedido; comercial que renombra y borra una sección.

### `stock_picking_section_note_purchase`
- `models/purchase_order.py`: `unlink` usa `_unlink_display_moves` (#3).
- Tests: +3: abrir la recepción; recepción parcial con backorder y sincronización (`qty_received`); comprador que renombra y borra una sección.

### `stock_picking_section_note_invoicing`
- `models/stock_move.py`: `_get_price_unit_invoice` (#2).
- `wizards/stock_invoice_onshipping.py` (nuevo): `_group_moves` (#9).
- Tests: +4, sobre la base de tests de OCA (`TestStockPickingInvoicingCommon`): facturar con agrupación por albarán, por cliente y por cliente/producto (**reproduce #2**), y sección forzada a «A facturar».

---

## 5. Riesgos pendientes

1. **Tests no ejecutados aquí.** Hay que pasarlos en el entorno de pruebas (paso 4). Si alguno falla por algún detalle de los datos de demo o del plan contable, avísame con la salida.
2. **Desinstalar borra las secciones**, también las de albaranes hechos. Nunca desinstales para «reinstalar»; usa siempre `-u`.
3. **Reordenar el pedido confirmado** no reordena ni reagrupa la entrega (diseño original).
4. **Compras multipaso**: solo la recepción recibe las secciones.
5. **Rendimiento de la sincronización** con pedidos muy grandes (creaciones una a una).
6. `_compute_products_availability` es una copia del core 18.0: si Odoo cambia ese método en una versión menor, hay que revisar el override (está comentado en el código).
7. Otros módulos que recorran `picking.move_ids` usando `product_id.uom_id.rounding` (p. ej. `mrp`, `stock_picking_batch` o módulos de terceros que no estén en la lista instalada) pueden fallar igual. La auditoría cubre los módulos indicados en el encargo.

---

## 6. Despliegue con Docker

> ⚠️ **No desinstales ninguno de los 4 módulos.** El `uninstall_hook` borra todas
> las secciones y notas de los albaranes, también los hechos. Se actualizan con
> `-u`.

Nombres de ejemplo, adáptalos: contenedor de Odoo `odoo`, de PostgreSQL `db`,
usuario `odoo`, carpeta de addons montada en el host como `./extra-addons`
(`/mnt/extra-addons` en el contenedor).

### A. Entorno de pruebas

1. **Copia de seguridad de producción** (base de datos y filestore):
   ```bash
   docker exec db pg_dump -U odoo -Fc <bd> > backup_<bd>_$(date +%F_%H%M).dump
   docker cp odoo:/var/lib/odoo/filestore/<bd> ./filestore_<bd>_$(date +%F)
   ```
2. **Restaurar en una base de pruebas** `<bd>_test`:
   ```bash
   docker exec db createdb -U odoo <bd>_test
   docker exec -i db pg_restore -U odoo -d <bd>_test --no-owner < backup_<bd>_*.dump
   docker cp ./filestore_<bd>_<fecha> odoo:/var/lib/odoo/filestore/<bd>_test
   ```
   (Si pruebas en un servidor aparte, mejor: así el entorno de pruebas no envía correos ni ejecuta acciones planificadas reales.)
3. **Sustituir las carpetas** en `extra-addons` (borrar las 4 antiguas y descomprimir los zip):
   ```bash
   cd ./extra-addons
   rm -rf stock_picking_section_note stock_picking_section_note_sale \
          stock_picking_section_note_purchase stock_picking_section_note_invoicing
   for z in /ruta/entregables/stock_picking_section_note*-18.0.1.0.1.zip; do unzip -o "$z"; done
   ```
4. **Actualizar y ejecutar los tests en la base de pruebas** (solo aquí, nunca en producción):
   ```bash
   docker exec -it odoo odoo -c /etc/odoo/odoo.conf -d <bd>_test --no-http \
     -u stock_picking_section_note,stock_picking_section_note_sale,stock_picking_section_note_purchase,stock_picking_section_note_invoicing \
     --test-tags /stock_picking_section_note,/stock_picking_section_note_sale,/stock_picking_section_note_purchase,/stock_picking_section_note_invoicing \
     --stop-after-init 2>&1 | tee test_secciones.log
   grep -E "ERROR|FAIL|tests? .* (failed|error)" test_secciones.log
   ```
   `--no-http` evita el conflicto con el puerto 8069 del servidor que ya está en marcha. En el log debe aparecer
   `stock_picking_section_note: N section/note rows cleaned` (la migración).
5. **Reiniciar y probar a mano**: `docker restart odoo`. Abre un pedido de venta con sección y nota → Confirmar → «Entregas» (sin error); edita el texto de la sección y vuelve a abrir la entrega; haz una entrega parcial; factura desde el albarán agrupando por cliente.

### B. Producción (en una ventana de mantenimiento)

1. Repite el **paso A.1** justo antes de empezar (backup nuevo).
2. Repite el **paso A.3** (sustituir las carpetas).
3. Para el servicio y actualiza **sin tests**:
   ```bash
   docker stop odoo
   docker run --rm --network <red_compose> --volumes-from odoo <imagen_odoo:18> \
     odoo -c /etc/odoo/odoo.conf -d <bd> \
     -u stock_picking_section_note,stock_picking_section_note_sale,stock_picking_section_note_purchase,stock_picking_section_note_invoicing \
     --stop-after-init
   docker start odoo
   ```
   Con Odoo en marcha también vale
   `docker exec -it odoo odoo -c /etc/odoo/odoo.conf -d <bd> -u <modulos> --stop-after-init --no-http`
   y luego `docker restart odoo`.
4. Comprueba lo mismo que en el paso A.5.
5. **Vuelta atrás**: restaurar el dump y el filestore del paso B.1 y volver a poner las carpetas 18.0.1.0.0. **No** desinstalar.

---

## 7. Entregables (`entregables/`)

- `INFORME.md`: este informe.
- `cambios_18.0.1.0.1.diff`: diff completo frente al original 18.0.1.0.0.
- `stock_picking_section_note-18.0.1.0.1.zip`
- `stock_picking_section_note_sale-18.0.1.0.1.zip`
- `stock_picking_section_note_purchase-18.0.1.0.1.zip`
- `stock_picking_section_note_invoicing-18.0.1.0.1.zip`
