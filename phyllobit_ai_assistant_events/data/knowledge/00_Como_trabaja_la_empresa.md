# Cómo trabaja la empresa con este Odoo

## A qué se dedica

Alquila y monta material para eventos: hinchables, sillas, mesas, sonido, catering y animación. En la misma base de datos hay varias compañías; cada persona ve los datos de las que tiene marcadas arriba a la derecha.

## El recorrido de un evento

1. **Ventas**: se hace el presupuesto y, cuando el cliente acepta, se confirma como pedido.
2. **Inventario**: el pedido genera la orden de entrega. En el móvil se escanea con NFC el material que sale, y así no falta nada.
3. **Proyecto**: las tareas y las horas del personal del evento.
4. **Facturación**: la factura al cliente. Las facturas de proveedor llegan en PDF y las lee el **Lector de facturas**.
5. **Nómina**: las horas de los partes se pagan en la nómina del trabajador.

## Las palabras de la empresa

- **Tarjeta**, **pegatina** o **chip**: la etiqueta NFC que lleva cada pieza de material. Todas dicen la referencia del producto.
- **Por pieza**: cada unidad tiene su tarjeta y cuenta una sola vez. **A granel**: una tarjeta para todo el montón (sillas, mesas), y el móvil pregunta cuántas.
- **Albarán**: la orden de entrega o la recepción de Inventario.
- **Horas bloqueadas**: horas que no se pueden pagar porque falta el contrato en curso o la tarifa.

## Reglas que conviene recordar

- Las facturas que lee el programa quedan siempre en borrador: las confirma una persona.
- Un producto sin **referencia interna** no puede tener tarjeta NFC.
- Una tarjeta rota o perdida se da de baja; nunca se borra.
