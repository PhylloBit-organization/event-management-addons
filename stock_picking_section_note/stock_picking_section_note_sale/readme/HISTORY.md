## 18.0.1.0.3

- El texto escrito debajo del producto en la línea del pedido («Pantalla y
  mando») pasa a la entrega y al albarán. Si cambia en el pedido, la entrega
  abierta se actualiza.
- Script de migración que lo pasa a las entregas abiertas (sin tocar las que ya
  tienen una descripción escrita a mano) y vuelve a sincronizar sus secciones.

## 18.0.1.0.2

- Las líneas nuevas del pedido confirmado y el orden del pedido pasan a la
  entrega (antes los productos nuevos salían arriba).
- Las líneas libres (módulo `sale_free_line`) salen en la entrega y en el
  albarán, en su sitio, como texto con su cantidad. Si cambian el texto o la
  cantidad, la entrega se actualiza; con cantidad 0 desaparecen.
- Script de migración que vuelve a ordenar las entregas abiertas.

## 18.0.1.0.1

- Borrar una sección o nota de un pedido confirmado ya no da error de permisos
  a los comerciales.
