## Configurar (una vez)

1. Proveedor de pago **Stripe** con sus claves y «Permitir guardar métodos de pago».
2. En Stripe → Workbench → Webhooks, crear un destino hacia
   `https://TU-DOMINIO/stripe/webhook` con los eventos:
   `invoice.payment_succeeded`, `invoice.payment_failed`,
   `customer.subscription.created`, `customer.subscription.updated`,
   `customer.subscription.deleted`.
3. Copiar el **secreto de firma** (`whsec_…`) de ese destino en el proveedor Stripe de
   Odoo, campo «Secreto del webhook de cobros recurrentes».

## Usar

1. El cliente guarda su tarjeta: portal → Mi cuenta → Métodos de pago (o al pagar una
   factura en línea).
2. En la factura publicada, botón **Cobro recurrente**: elegir cada cuánto, cuántas
   cuotas y el día del primer cobro (hoy = en aproximadamente una hora: Stripe espera una hora antes de cobrar).
3. Cada cobro de Stripe:
   - marca la cuota como cobrada;
   - paga la factura original (1.ª cuota) o crea y paga una copia (siguientes);
   - avisa al cliente por correo si tiene correo y la opción está activa.
4. Si un cobro falla, la cuota queda «Fallida», el responsable recibe una actividad y
   Stripe lo reintenta solo.
5. **Cancelar cobro recurrente** detiene la suscripción en Stripe.
6. **Sincronizar con Stripe** trae lo que falte (también se hace solo cada 6 horas).

Menú: Facturación → Clientes → Cobros recurrentes Stripe.
