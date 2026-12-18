Secciones y notas entre los productos de los albaranes (entregas, recepciones y
transferencias internas), como en los pedidos de venta.

- **En pantalla:** en la pestaña Operaciones, «Añadir una sección» y «Añadir una
  nota» junto a «Añadir un producto». Las filas se arrastran por el asa para
  ordenarlas. La sección ocupa toda la fila, en negrita; la nota, en cursiva.
- **En el albarán PDF:** las secciones y notas salen en su sitio, entre los
  productos. Una sección solo se imprime si alguno de sus productos se imprime.
  En los albaranes hechos con paquetes se mantiene el formato estándar por
  paquete.
- **No tocan el stock:** son movimientos sin producto, con cantidad 0 y siempre
  cancelados, así que no reservan, no cuentan como demanda, no se validan y no
  cambian el estado del albarán.
- **Entregas parciales:** el pendiente se lleva las secciones (y sus notas) de
  los productos que pasan a él; el albarán original las conserva.
- **Al desinstalar se borran estas filas** (no tienen producto), también las de
  albaranes hechos. Para actualizar el módulo usa `-u`; no lo desinstales.

Módulos puente, que se instalan solos si está el módulo correspondiente:

- `stock_picking_section_note_sale`: secciones y notas del pedido de venta.
- `stock_picking_section_note_purchase`: secciones y notas del pedido de compra.
- `stock_picking_section_note_invoicing`: con «Facturar desde albarán» (OCA),
  las secciones y notas nunca quedan «A facturar».
