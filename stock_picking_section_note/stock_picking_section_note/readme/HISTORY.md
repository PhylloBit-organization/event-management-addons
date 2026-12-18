## 18.0.1.0.3

- La descripción de cada producto (la que viene del pedido) se ve debajo del
  producto en la lista de la transferencia, como en el pedido.
- Las secciones de varias líneas («Campaña… / Día… / Lugar…») se ven en varias
  líneas, no juntas en una.

## 18.0.1.0.2

- La entrega sigue el orden del pedido: una línea añadida al pedido confirmado
  ya no aparece arriba del todo, y arrastrar líneas en el pedido reordena la
  entrega.
- Las secciones se ven con una sola barra de color a la izquierda (salían dos).
- `_sync_display_moves` acepta líneas del pedido que se muestran como nota
  (lo usa el puente de ventas para las líneas libres).

## 18.0.1.0.1

- Corrige «precision_rounding must be positive, got 0.0» al abrir una entrega
  confirmada con secciones o notas (`products_availability`).
- «Dividir» un albarán ya no se lleva todas las secciones al nuevo albarán.
- Un albarán solo con secciones y notas se puede cancelar.
- El botón «Comprobar disponibilidad» y el indicador de trazabilidad ya no
  cuentan las secciones y notas.
- Las secciones añadidas a un albarán confirmado ya no quedan como
  «adicionales» (cada guardado volvía a confirmar el albarán y lanzaba el
  planificador). Script de migración que limpia las filas existentes.
- Un comercial o comprador sin permiso de borrar movimientos de stock puede
  borrar las secciones de un pedido confirmado.
