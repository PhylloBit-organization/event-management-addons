18.0.1.0.1 (7 de noviembre de 2026) - Guiovany Abril
----------------------------------------------------

* [FIX] Sucursales (p. ej. AGUAFLASH, que cobra con el Stripe de AZA): si el cliente
  pertenece solo a la sucursal, Odoo rechazaba el pago («Empresas incompatibles») y el
  cobro de Stripe no se registraba. Ahora el pago se crea en la empresa de la factura.
* [IMP] El asistente avisa de que el primer cobro de «hoy» llega en aproximadamente una
  hora: Stripe espera una hora antes de cobrar cada cuota.

18.0.1.0.0 (5 de noviembre de 2026) - Guiovany Abril
----------------------------------------------------

Reescritura del módulo para que funcione de verdad. Correcciones:

* [FIX] Se cobraba sin IVA y sin descuentos (precio unitario de cada línea, céntimos
  truncados). Ahora Stripe cobra el total de la factura, impuestos incluidos.
* [FIX] Stripe hacía un cobro prorrateado al crear la suscripción. Ahora no se cobra
  nada antes del primer cobro elegido.
* [FIX] Los botones «Process» y «Save» creaban cada uno una suscripción (cobro doble).
  Ahora hay un solo botón, una sola recurrencia viva por factura (también a nivel de
  base de datos) y se comprueba en Stripe que la factura no tenga ya una suscripción.
* [FIX] El webhook aceptaba avisos de cualquiera. Ahora solo acepta avisos firmados por
  Stripe (secreto de firma en el proveedor de pago).
* [FIX] Cada cobro de Stripe crea ahora su pago en Odoo (transacción + pago conciliado):
  la primera cuota paga la factura original y las siguientes crean y pagan una copia.
* [FIX] El calendario de cuotas se duplicaba (asistente + webhook) y la primera cuota se
  marcaba «Pagada» sin haberse cobrado. Ahora se crea una vez y cada cuota se marca al
  cobrarse, sin depender de importes ni fechas.
* [FIX] El correo de «pago realizado» usaba la factura equivocada (id de otro modelo).
* [FIX] «Interval Count» se ignoraba al calcular el fin de la suscripción.
* [FIX] Los errores de Stripe se ocultaban y se guardaba una suscripción falsa
  (SUB_TEST_LOCAL).
* [FIX] Los cobros fallidos y los estados de Stripe (impago, cancelación) se ignoraban.
  Ahora se marcan, se avisa al responsable con una actividad y Stripe reintenta.
* [FIX] Los registros nacían archivados (active = False).
* [FIX] Permisos: solo usuarios de facturación; reglas multiempresa.
* [IMP] Ya no hace falta instalar la librería «stripe» de Python: se usa la conexión de
  Odoo con Stripe.
* [IMP] Sincronización con Stripe (botón y tarea cada 6 horas) por si se pierde un aviso.
* [IMP] Botón «Cobro recurrente» y botón inteligente en la factura; menú en
  Facturación > Clientes; formularios y correos en español.
* [IMP] Pruebas automáticas.

18.0.0.1 (26 de diciembre de 2025) - Creyox Technologies
---------------------------------------------------------

* [ADD] Primera versión del módulo.
