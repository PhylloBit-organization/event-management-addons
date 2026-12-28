# Lector de facturas de proveedor

## Para qué sirve

Lee el PDF de las facturas de proveedor, también escaneadas, y rellena la factura en Odoo: proveedor, número, fechas, líneas, IVA y retención. Después comprueba que las cuentas cuadran. **Nunca confirma una factura**: siempre lo hace una persona. No sirve para las facturas a clientes, que ya las genera Odoo.

## Leer facturas

1. Abra **Facturación › Proveedores › Lector de facturas**.
2. Suelte uno o varios PDF en el recuadro, o púlselo para elegirlos.
3. Espere unos segundos: la lista se actualiza sola.

También se leen las facturas que se suben desde **Facturas** o llegan por el correo del diario de compras, si está activado en los ajustes.

## Qué significa cada estado

- **Verificada**: las líneas, las bases, el IVA y el total cuadran. Solo queda mirarla y confirmarla.
- **Para revisar**: hay algo que comprobar, y el motivo aparece debajo del proveedor.
- **En cola**: se está leyendo.
- **Error** o **Sin leer**: no se ha podido leer el PDF, con el motivo.
- **No es una factura**: es un albarán, un presupuesto u otro documento.
- **Confirmada**: ya está publicada en Odoo.

## Comprobar una factura

Pulse la factura: a la izquierda se ve el PDF y a la derecha, lo leído. Las flechas pasan a la anterior y a la siguiente.

- **Por artículo** deja una línea por cada artículo; **Por tipo de IVA**, una línea por cada tipo. Odoo recuerda lo elegido para cada proveedor.
- **Volver a leer** sustituye las líneas por una lectura nueva.
- **Abrir la factura** lleva a la factura de Odoo, donde se corrige y se confirma.

## Avisos habituales

- **El IBAN no es ninguna de las cuentas del proveedor**: llame al proveedor antes de pagar, porque es un fraude frecuente.
- **Ya hay una factura de este proveedor con este número**: puede estar repetida.
- **Proveedor nuevo creado**: compruebe sus datos.
- **No hay ningún impuesto de compra** de ese tipo: elija el impuesto en las líneas.

## Ajustes

En **Facturación › Configuración › Ajustes**, apartado del lector: la clave de API, el modelo, el límite de documentos al mes y el consumo. La clave la pone un administrador. En **Informes › Consumo de la lectura con IA** se ve lo que ha costado cada lectura.
