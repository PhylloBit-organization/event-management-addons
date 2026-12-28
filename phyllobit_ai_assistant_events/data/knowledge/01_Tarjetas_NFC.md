# Tarjetas NFC del material

## Para qué sirven

Cada pieza de material lleva una pegatina NFC con la referencia de su producto. Al preparar una entrega se acerca el móvil a cada pieza y Odoo la cuenta en el albarán.

## Qué hace falta

Un móvil Android con NFC activado y el navegador Chrome. En un ordenador o en un iPhone se puede escribir la referencia a mano.

## Grabar una tarjeta

1. El producto necesita una **Referencia interna**, por ejemplo HIN-001.
2. En el móvil, abra el producto y pulse **Grabar tarjeta NFC** (en el menú de acciones de la ficha) y después **Grabar**.
3. Acerque la pegatina a la parte de atrás del móvil hasta que vibre.
4. **Grabar otra tarjeta** sigue con la pieza siguiente del mismo producto.

Todas las tarjetas de un producto dicen lo mismo; el número de serie del chip distingue una pieza de otra.

## Contar por pieza o a granel

En la ficha del producto, **Contar con NFC** tiene dos valores:

- **Por pieza**: cada unidad lleva su tarjeta y se cuenta una sola vez. Es lo adecuado para hinchables, altavoces o máquinas.
- **A granel**: una sola tarjeta para todo el montón, el carro o la estantería. Es lo adecuado para sillas, mesas o vallas. Al escanearla, Odoo pregunta **¿Cuántas?** con lo que falta ya escrito. Por ejemplo, con 200 sillas pedidas se escanea una vez y se confirma 200. Se puede escanear otra vez para sumar un segundo viaje.

También se cambia con un clic en el **Tablero NFC**, al abrir el producto.

## Preparar una entrega

1. Abra el albarán en el móvil y pulse **Escanear NFC**.
2. Acerque el móvil a cada pieza: avisa con un sonido, una vibración y un mensaje, y la línea avanza.
3. Si el producto no está en el pedido o hay más de lo pedido, Odoo lo pregunta en la misma ventana.
4. La flecha de **Últimos escaneos** deshace un escaneo, con su cantidad entera.
5. Con todo escaneado, pulse **Validar**. Si falta algo, pulse **Terminar** y valide el albarán: Odoo ofrece dejar lo que falta en un albarán pendiente.

Sin tarjeta, escriba la referencia y la cantidad en la parte de abajo de la ventana y pulse **Contar**.

## El Tablero NFC

En **Inventario › Productos › Tablero NFC** se ve qué productos tienen tarjeta, cuáles no, cuáles van a granel y las tarjetas de baja. Cada cifra filtra la lista. Al pulsar un producto se abren sus tarjetas, con la fecha, quién las grabó y los últimos escaneos.

## Tarjetas rotas o perdidas

En el tablero o en **Inventario › Productos › Tarjetas NFC**, pulse **Dar de baja**: esa tarjeta deja de contar. Grabe una nueva para la pieza. **Recuperar** la devuelve si aparece.
