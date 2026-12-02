Paga en la nómina (módulo OCA `payroll`) las horas de los partes de horas
aprobados, a la tarifa por hora del contrato o del proyecto según el rol del
trabajador.

- La tarifa se **congela al aprobar** la hoja de horas; cambios posteriores de
  tarifas no afectan a horas ya aprobadas.
- Las horas no pagadas quedan **pendientes** y entran en cualquier nómina
  posterior, sin duplicarse.
- Es una **pre-nómina interna** (horas y bruto): no calcula IRPF ni Seguridad
  Social.

La usan el responsable de nómina (configura y liquida) y los aprobadores de
hojas de horas.

## Configuración inicial (una sola vez)

Cinco pasos dejan el módulo listo; el 1 es imprescindible o la nómina no sumará
las horas.

1. **Estructura salarial.** En *Nómina > Configuración > Estructuras
   salariales*, añade la regla **Horas de partes** (`PTS_PAY`) a las
   estructuras de eventuales y contratos por horas. El módulo la crea pero no la
   asigna.
   - Opcional: cambia su categoría (por defecto `PTS`) a `BASIC` si quieres que
     sume en el bruto.
2. **Contratos.** En *Empleados > Contratos*, sección *Liquidación por horas*,
   elige el *Origen de la tarifa*:
   - **Contrato**: rellena la *Tarifa bruta por hora* (obligatoria).
   - **Proyecto / Evento**: la tarifa sale del proyecto donde se imputan las
     horas.
3. **Tarifas de proyecto.** En el proyecto, pestaña *Tarifas de personal*: una
   tarifa por rol (puesto de trabajo) y una *Tarifa horaria general* de
   respaldo. Solo el responsable de nómina puede editarlas.
4. **Roles.** Asigna el *Puesto de trabajo* a cada empleado: es el rol por
   defecto de sus líneas de parte.
5. **Permisos.** Da a quien liquida el grupo *Nómina: usuario* (ve todos los
   partes) o *Nómina: responsable* (además edita tarifas y recalcula).

| Origen del contrato | Tarifa que se aplica, por orden |
| --- | --- |
| Contrato | Tarifa por hora del contrato |
| Proyecto / Evento | Tarifa del proyecto para el rol de la línea → tarifa general del proyecto |

Si no encuentra tarifa (o no hay contrato vigente de esa compañía en la fecha),
la línea queda **bloqueada**.

## Día a día: imputar y aprobar

La tarifa se fija en el momento de aprobar la hoja; antes de eso las horas no
cuentan para nómina.

1. **El trabajador imputa** sus horas en su hoja de horas, siempre con
   **proyecto**. Puede cambiar el campo *Rol* de una línea si ese día trabajó en
   otro puesto.
2. **Envía la hoja** a aprobar.
3. **El aprobador la aprueba.** En ese momento cada línea recibe su tarifa
   congelada y pasa a *Pendiente* (o a *Bloqueada* si falta tarifa). Una línea
   bloqueada no impide aprobar la hoja.
4. **Revisa las bloqueadas** en *Nómina > Horas de partes > Horas bloqueadas*:
   la columna *Motivo* dice qué falta. Corrige (tarifa del contrato, tarifa del
   proyecto o contrato) y usa **Acción > Recalcular tarifa** sobre esas líneas.

Una línea con tarifa congelada no se puede editar ni borrar. Para corregirla,
reabre la hoja (vuelve a borrador): se borra la tarifa y al aprobar de nuevo se
recalcula. No se puede reabrir si alguna línea ya está pagada.

## Liquidar en la nómina

Una nómina paga todas las horas pendientes del empleado hasta el final del
periodo, incluidas las de meses anteriores.

**Nómina individual**

1. Crea la nómina del empleado y abre la pestaña **Horas de partes**.
2. Pulsa **Cargar horas pendientes**. Se seleccionan las líneas pendientes del
   empleado y la compañía, salvo las que ya estén en otra nómina abierta.
3. ¿Liquidación parcial? Quita de la lista las líneas que no quieras pagar
   ahora; siguen pendientes.
4. **Calcular nómina**. Se crea la línea de días trabajados `PTS_HOURS` (horas
   y días) y la entrada `PTS_PAY` (importe), sin duplicar si recalculas.
5. **Confirmar**. Las líneas pasan a *Pagadas* y quedan vinculadas a esa
   nómina.

**Nómina por lote**: al generar las nóminas desde un lote (*Generar nóminas*),
las horas pendientes se cargan solas antes del cálculo. Revisa cada nómina
antes de confirmar.

**Deshacer**: cancelar la nómina o devolverla a borrador libera sus líneas, que
vuelven a *Pendiente* con la misma tarifa.

## Estados y menús

Cada línea de parte con proyecto tiene un estado de liquidación, visible solo
para nómina:

| Estado | Llega desde | Sale hacia |
| --- | --- | --- |
| No aprobada | Hoja sin aprobar, o hoja reabierta | Pendiente o Bloqueada, al aprobar la hoja |
| Bloqueada | Aprobar sin tarifa resoluble | Pendiente, con *Recalcular tarifa* |
| Pendiente | Aprobar con tarifa, recalcular, o cancelar la nómina | Pagada, al confirmar la nómina |
| Pagada | Confirmar la nómina | Pendiente, al cancelar la nómina o volverla a borrador |

Solo las líneas *Pendiente* entran en una nómina; *Bloqueada* espera a que se
corrija la tarifa.

| Menú (*Nómina > Horas de partes*) | Para qué |
| --- | --- |
| Pendientes de liquidar | Horas aprobadas con tarifa, aún sin pagar |
| Horas bloqueadas | Horas aprobadas sin tarifa, con el motivo; desde aquí se recalcula |
| Horas liquidadas | Horas pagadas, con su nómina |
| Análisis | Pivot empleado × proyecto con horas e importe |

## Problemas frecuentes

| Síntoma | Causa | Solución |
| --- | --- | --- |
| La nómina carga horas pero el total no sube | La regla `PTS_PAY` no está en la estructura del contrato | Añádela a la estructura y vuelve a calcular |
| Línea *Bloqueada* | Falta tarifa en contrato o proyecto, o no hay contrato vigente en esa fecha y compañía | Corrige el dato y usa **Recalcular tarifa** |
| "Cargar horas pendientes" no trae nada | Hoja sin aprobar, líneas sin proyecto o ya incluidas en otra nómina abierta | Aprueba la hoja o revisa la otra nómina |
| No deja editar ni borrar una línea | Tiene tarifa congelada o está pagada | Reabre la hoja; si está pagada, cancela antes la nómina |
| No deja reabrir la hoja | Alguna línea ya está pagada | Cancela la nómina que la pagó |
| Error al confirmar la nómina | Una línea se pagó en otra nómina, o cambiaron las horas tras calcular con *Evitar el cálculo al confirmar* | Quita la línea o vuelve a calcular |
| Tras instalar, las horas antiguas salen bloqueadas | Las hojas aprobadas antes de instalar no tienen tarifa | Selecciónalas en *Horas bloqueadas* y **Recalcular tarifa** |

Una nómina rectificativa (*Reembolso*) no libera las horas: para volver a
pagarlas, cancela la nómina original.
