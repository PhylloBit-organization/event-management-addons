# Horas de partes en la nómina

## Resumen

Paga en la nómina (módulo OCA `payroll`) las horas de los partes de horas, a
la tarifa por hora del contrato o del proyecto según el rol del trabajador.

- Cada compañía elige si solo se pagan las horas de **hojas aprobadas** o
  **todas las horas registradas** con proyecto (ver *Modo de liquidación*).
- La tarifa se **congela**: al aprobar la hoja, o al registrar la hora si no se
  exige aprobación. Los cambios posteriores de tarifas no afectan a esas horas.
- Las horas no pagadas quedan **pendientes** y entran en cualquier nómina
  posterior, sin duplicarse.
- Es una **pre-nómina interna** (horas y bruto): no calcula IRPF ni Seguridad
  Social.

La usan el responsable de nómina (configura y liquida) y los revisores de hojas
de horas. Las etiquetas citadas son las de Odoo en español con las traducciones
de OCA y del módulo cargadas; OCA llama **Hojas de Servicios** a las hojas de
horas. Sin el idioma español cargado, las verás en inglés (entre paréntesis en
esta guía cuando importa).

## Modo de liquidación (por compañía)

En *Nómina > Configuración > Configuración*, bloque **Horas de partes**, el
ajuste **Liquidar solo partes aprobados** se fija por compañía (activado por
defecto):

| | Activado (con aprobación) | Desactivado (sin aprobación) |
| --- | --- | --- |
| Qué horas se pagan | Las de hojas de servicios aprobadas | Todas las horas con proyecto, desde que se registran |
| Cuándo se fija la tarifa | Al aprobar la hoja | Al registrar la hora; se actualiza si cambian fecha, horas, empleado, proyecto, tarea o rol |
| Hojas de servicios | Obligatorias | No hacen falta |
| Usuario de Odoo del trabajador | Necesario (para tener hoja) | No necesario |
| Cuándo queda bloqueada para editar | Al aprobar la hoja | Al pagarse |
| Flujo | Registrar → enviar hoja → aprobar → liquidar | Registrar → liquidar |

Al **desactivarlo**, las horas registradas antes, que nunca se aprobaron, pasan a
*Bloqueada* y no se pagan solas: selecciona las que quieras pagar en *Horas
bloqueadas* y pulsa **Recalcular tarifa**. Al **activarlo**, las horas aún no
pagadas vuelven a necesitar una hoja aprobada.

## Configuración inicial (una sola vez)

Ocho pasos dejan el módulo listo; sin el paso 1 la nómina carga las horas pero
no suma el importe. Los pasos 5 y 6 solo hacen falta con aprobación.

1. **Añadir la regla a la estructura salarial.** El módulo instala la regla
   **Horas de partes** (*Timesheet hours*), código `PTS_PAY`, categoría
   **Horas de partes** (`PTS`), pero no la asigna a ninguna estructura.
   - Compruébala en *Nómina > Configuración > Reglas salariales* buscando
     `PTS_PAY` (la búsqueda mira nombre y código).
   - Abre *Nómina > Configuración > Estructuras salariales*, entra en la
     estructura de tus eventuales o contratos por horas, pestaña *Reglas
     salariales*, pulsa *Añadir una línea*, busca `PTS_PAY`, selecciónala y
     guarda.
   - Repite en cada estructura (y compañía) que deba pagar horas. La regla no
     tiene compañía, así que se ve desde todas.
   - Opcional: si tus reglas de bruto suman la categoría `BASIC`, cambia la
     categoría de la regla a `BASIC` para que las horas entren en el bruto.
2. **Contratos.** En cada contrato (*Empleados > Empleados > Contratos*), sección
   **Liquidación por horas**, elige *Origen de la tarifa por hora*:
   - **Contrato**: rellena *Tarifa bruta por hora* (obligatoria). Todas sus
     horas se pagan a esa tarifa.
   - **Proyecto / Evento**: la tarifa sale del proyecto donde se imputa cada
     hora (paso 3).
   - Comprueba que la *Estructura salarial* del contrato es la del paso 1 y que
     el contrato está *En curso*.
3. **Tarifas de proyecto.** En el formulario del proyecto, pestaña **Tarifas de
   personal**:
   - *Tarifa horaria general del personal*: respaldo cuando no hay tarifa para
     el rol.
   - Lista *Tarifas de personal por rol*: una línea por *Rol* (puesto de
     trabajo) con su tarifa, mayor que cero y sin repetir rol.
   - La pestaña solo la ven los grupos de nómina y solo el *Responsable* de
     nómina la edita. Al duplicar un proyecto se copian sus tarifas.
4. **Roles.** Rellena el *Puesto de trabajo* de cada empleado: es el rol que
   reciben por defecto sus líneas de parte.
5. **Usuarios** (solo con aprobación). Cada trabajador que imputa horas necesita un usuario vinculado
   a su empleado para tener hoja de servicios.
6. **Revisores** (solo con aprobación). Quién aprueba las hojas lo decide la *Política de revisión*
   de los ajustes de Partes de horas (por defecto, los oficiales de RRHH). El
   revisor debe tener un empleado vinculado.
7. **Permisos de nómina** (*Ajustes > Usuarios y compañías > Usuarios*, sección *Nómina*):
   - **Oficial**: liquida horas en nóminas y ve todos los partes de horas (el
     módulo le añade ese permiso).
   - **Responsable**: además edita tarifas de proyecto y recalcula tarifas.
8. **Modo de liquidación**: elige con o sin aprobación (sección anterior). Lo
   cambia un usuario con acceso a *Ajustes* (administrador).

| Origen de la tarifa del contrato | Tarifa que se aplica, por orden |
| --- | --- |
| Contrato | *Tarifa bruta por hora* del contrato |
| Proyecto / Evento | Tarifa del proyecto para el rol de la línea → *Tarifa horaria general del personal* del proyecto |

El contrato se busca en la fecha de cada línea, entre los contratos *En curso*
o *Vencido* de la misma compañía que la línea. Si no hay contrato o falta la
tarifa, la línea queda **bloqueada**.

## Día a día sin aprobación

1. **Registra las horas** en la tarea (pestaña *Partes de horas*) o en *Partes
   de horas*: empleado, proyecto, horas y, si hace falta, el *Rol*. No hace
   falta hoja de servicios ni que el trabajador tenga usuario.
2. La línea queda al momento **Pendiente** con su tarifa, o **Bloqueada** si
   falta tarifa (se corrige igual que en el paso 4 de abajo).
3. Puedes corregir horas, fecha, proyecto o rol mientras no esté pagada: la
   tarifa e importe se recalculan solos.
4. Liquida en la nómina (sección *Liquidar en la nómina*).

## Día a día con aprobación

La tarifa se fija al aprobar la hoja de servicios; antes de eso las horas no
cuentan para nómina.

1. **El trabajador imputa.** En *Partes de horas > Mis partes de horas > Mis
   Hojas de Servicios* abre (o crea) la hoja del periodo y registra horas en la
   pestaña *Resumen* (cuadrícula) o *Detalles* (lista), siempre con
   **proyecto**.
   - En *Detalles* tiene la columna **Rol**, rellena con su puesto. Si ese día
     trabajó en otro puesto, lo cambia ahí.
   - Las horas sin proyecto nunca se liquidan.
2. **Envía la hoja** con *Enviar a Revisor*. Pasa a *Esperando revisión*.
3. **El revisor la aprueba.** En *Partes de horas > Para Revisar > Hojas de
   Servicios para Revisar* abre la hoja y pulsa *Aprobar*.
   - Cada línea recibe su tarifa congelada y pasa a *Pendiente*, o a
     *Bloqueada* si falta tarifa. Una línea bloqueada no impide aprobar la
     hoja.
   - *Rechazar* devuelve la hoja al trabajador (estado *Abierto*) sin fijar
     tarifas.
4. **Revisa las bloqueadas** en *Nómina > Horas de partes > Horas bloqueadas*.
   La columna *Motivo del bloqueo* dice qué falta:
   - *El contrato X sigue en estado Nuevo: pásalo a En curso* → abre el
     contrato y cámbialo a *En curso*. Un contrato en *Nuevo* no cuenta.
   - *Sin contrato vigente en la fecha de la línea* → crea o corrige el
     contrato (fechas y compañía).
   - *El contrato no tiene tarifa por hora* → rellena la *Tarifa bruta por
     hora* del contrato.
   - *El proyecto X no tiene tarifa para el rol Y* → añade la tarifa del rol o
     la tarifa general en el proyecto.
5. **Recalcula.** No hace falta si vas a liquidar ya: *Cargar horas
   pendientes* en la nómina vuelve a calcular antes las líneas bloqueadas del
   empleado. Para recalcular sin nómina, marca las líneas corregidas y pulsa
   **Recalcular tarifa** en la cabecera de la lista (o *Acciones > Recalcular
   tarifa*). Solo lo puede hacer el *Responsable* de nómina; sirve para líneas
   bloqueadas y pendientes.

Una línea con tarifa congelada no se puede editar ni borrar (fecha, horas,
empleado, proyecto, tarea ni rol). Para corregirla, abre la hoja aprobada y
pulsa *Cambiar a borrador*: se borran las tarifas y se recalculan al volver a
aprobar. No se puede si alguna línea de la hoja ya está pagada.

## Liquidar en la nómina

Una nómina paga las horas pendientes del empleado y de su compañía con fecha
hasta el final del periodo, incluidas las de meses anteriores.

**Nómina individual**

1. *Nómina > Nóminas del empleado > Nuevo*: elige empleado y periodo. El
   contrato y la estructura se rellenan solos.
2. Pestaña **Horas de partes** > **Cargar horas pendientes** (en *Borrador* o
   *En espera*). Antes vuelve a calcular las líneas bloqueadas del empleado
   (por si ya corregiste el contrato o la tarifa) y las que se desbloquean
   entran también. Se excluyen las líneas ya seleccionadas en otra nómina
   abierta del mismo empleado. También puedes añadir líneas pendientes a mano.
3. ¿Liquidación parcial? Quita de la lista las líneas que no quieras pagar
   ahora; siguen pendientes para otra nómina. Debajo ves el total de horas e
   importe.
4. **Calcular hoja**. La nómina pasa a *En espera* y:
   - en *Días trabajados y entradas* aparece la línea `PTS_HOURS` (horas y días
     distintos) y en *Otras entradas* `PTS_PAY` con el importe; si recalculas,
     se actualizan sin duplicarse;
   - en *Cálculo de la nómina* aparece la línea **Horas de partes** con el
     importe (si la regla está en la estructura).
   - Si pulsas *Refrescar datos externos*, vuelve a pulsar *Calcular hoja*.
5. **Confirmar** (solo en *En espera*). La nómina pasa a *Hecho* y sus líneas a
   *Pagada*, vinculadas a ella.

Si hay líneas bloqueadas del empleado hasta el final del periodo, la pestaña
muestra un aviso y su lista al final: no se pagan hasta corregirlas.

**Nómina por lote**: al generar las nóminas desde un lote (*Generar nóminas*),
las horas pendientes se cargan solas antes del cálculo. Revisa cada nómina
antes de confirmar.

1. *Nómina > Procesamientos de nóminas > Nuevo*: nombre y periodo.
2. Pulsa *Generar nóminas*, elige los empleados y pulsa *Generar*.
3. Cada nómina se crea ya calculada y con sus horas pendientes cargadas. Abre
   las que quieras ajustar (pasos 2 a 4 de arriba) y confirma.

**Deshacer**: *Cancelar nómina* (estado *Rechazada*) o *Cambiar a borrador*
liberan sus líneas, que vuelven a *Pendiente* con la misma tarifa. Una nómina
*Hecho* solo se puede cancelar si está activo *Permitir la anulación de nóminas
confirmadas* en *Nómina > Configuración > Configuración*. La *Factura
rectificativa* (*Refund*) **no** libera las horas.

## Estados y menús

Cada línea de parte con proyecto tiene un estado de liquidación, visible solo
para nómina:

| Estado | Llega desde | Sale hacia |
| --- | --- | --- |
| No aprobada (solo con aprobación) | Hoja sin aprobar, o hoja devuelta a borrador | Pendiente o Bloqueada, al aprobar la hoja |
| Bloqueada | Aprobar o registrar sin tarifa resoluble; horas antiguas al desactivar la aprobación | Pendiente, con *Recalcular tarifa* |
| Pendiente | Aprobar o registrar con tarifa, recalcular, o cancelar la nómina | Pagada, al confirmar la nómina |
| Pagada | Confirmar la nómina | Pendiente, al cancelar la nómina |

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
| No encuentro la regla «Horas de partes» | Sin traducciones cargadas se llama *Timesheet hours*; o buscas en la estructura, que solo lista sus reglas | Busca `PTS_PAY` en *Nómina > Configuración > Reglas salariales* o en *Añadir una línea* de la estructura |
| Menús y campos en inglés | El español no está instalado o no se cargaron las traducciones del módulo | Añade el español en *Ajustes*, sección *Idiomas*, y actualiza las traducciones |
| La nómina carga horas pero el total no sube | `PTS_PAY` no está en la estructura salarial del contrato | Añádela a la estructura y pulsa *Calcular hoja* |
| Línea *Bloqueada* | Falta tarifa en el contrato o el proyecto, el contrato sigue en *Nuevo*, o no hay contrato vigente en esa fecha y compañía | Corrige según el *Motivo del bloqueo* y pulsa *Cargar horas pendientes* en la nómina (o **Recalcular tarifa**) |
| La nómina no tiene contrato ni estructura | Se creó cuando el contrato aún estaba en *Nuevo* | Pasa el contrato a *En curso*, cancela esa nómina y crea otra |
| *Cargar horas pendientes* no trae nada | Hoja no aprobada, líneas sin proyecto, de otra compañía, posteriores al periodo o ya en otra nómina abierta | Aprueba la hoja o revisa la otra nómina del empleado |
| No veo la columna *Rol* | Es una columna opcional | Actívala en el selector de columnas de la lista |
| No veo la pestaña *Tarifas de personal* o no puedo editarla | Verla requiere grupo de nómina; editarla, *Responsable* | Ajusta el grupo en *Ajustes > Usuarios y compañías > Usuarios* |
| No deja editar ni borrar una línea | Tiene tarifa congelada o está pagada | *Cambiar a borrador* la hoja; si está pagada, cancela antes la nómina |
| No deja cambiar a borrador la hoja | Alguna línea ya está pagada | Cancela la nómina que la pagó |
| Error al confirmar: «ya están liquidadas en otra nómina» o «ya no están pendientes» | Otra nómina pagó esas líneas o se reabrió su hoja | Quita esas líneas y vuelve a calcular |
| Error al confirmar: «Las horas de partes a liquidar han cambiado desde el último cálculo» | Está activo *Confirmar nóminas sin volver a calcular* y cambiaste las horas tras calcular | Pulsa *Calcular hoja* y confirma |
| Las horas siguen *No aprobada* aunque no quiero aprobar hojas | La compañía de la línea tiene activado *Liquidar solo partes aprobados* | Desactívalo para esa compañía y recalcula las horas antiguas que quieras pagar |
| Tras desactivar la aprobación, las horas antiguas salen bloqueadas | Nunca se les fijó tarifa; no se pagan solas a propósito | Selecciona las que quieras pagar en *Horas bloqueadas* y **Recalcular tarifa** |
| Tras instalar, las horas antiguas salen bloqueadas | Las hojas aprobadas antes de instalar no tienen tarifa | Selecciónalas en *Horas bloqueadas* y **Recalcular tarifa** |

Una *Factura rectificativa* no libera las horas: para volver a pagarlas, cancela
la nómina original.
