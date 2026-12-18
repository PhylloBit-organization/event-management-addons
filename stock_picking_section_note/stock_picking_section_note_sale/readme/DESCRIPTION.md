Al confirmar el pedido de venta, sus secciones y notas pasan a la entrega en el
mismo orden que en el pedido.

- Una sección pasa con sus notas si la entrega lleva algún producto de esa
  sección; las secciones solo de servicios no pasan. Las notas de antes de la
  primera sección pasan siempre que la entrega lleve algún producto del pedido.
- Con varias entregas o varios pasos (picking, empaquetado, salida), cada albarán
  recibe las secciones de sus productos.
- Si luego se cambia el pedido confirmado: renombrar una sección la renombra en
  las entregas abiertas; borrarla la quita; una sección nueva aparece cuando se
  le añade un producto a entregar. Las líneas nuevas y el orden del pedido
  (arrastrar líneas) también pasan: la entrega vuelve a quedar en el orden del
  pedido. Las entregas hechas no se tocan.
- Las líneas libres del pedido (módulo `sale_free_line`) salen en la entrega y
  en el albarán, en su sitio, como texto con su cantidad (son servicios: no
  mueven stock).
- No cambia las cantidades entregadas ni la facturación.
