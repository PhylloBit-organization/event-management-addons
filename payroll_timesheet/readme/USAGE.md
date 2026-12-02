Paga en la nómina (módulo OCA `payroll`) las horas de los partes de horas
aprobados, a la tarifa por hora del contrato o del proyecto según el rol del
trabajador.

- La tarifa se **congela al aprobar** la hoja de horas; cambios posteriores de
  tarifas no afectan a horas ya aprobadas.
- Las horas no pagadas quedan **pendientes** y entran en cualquier nómina
  posterior, sin duplicarse.
- Es una **pre-nómina interna** (horas y bruto): no calcula IRPF ni Seguridad
  Social.

La usan el responsable de nómina (configura y liquida) y los revisores de hojas
de horas. Las etiquetas citadas son las de Odoo en español con las traducciones
de OCA y del módulo cargadas; OCA llama **Hojas de Servicios** a las hojas de
horas. Sin el idioma español cargado, las verás en inglés (entre paréntesis en
esta guía cuando importa).

## Configuración inicial (una sola vez)

Siete pasos dejan el módulo listo; sin el paso 1 la nómina carga las horas pero
no suma el importe.

1. **Añadir la regla a la estructura salarial.** El módulo instala la regla
   **Horas de partes** (*Timesheet hours*), código `PTS_PAY`, categoría
   **Horas de partes** (`PTS`), pero no la asigna a ninguna estructura.
   - Compruébala en *Nómina > Configuración > Reglas salariales* buscando
     `PTS_PAY` (la búsqueda mira nombre y código).
   - Abre *Nómina > Configuración > Estructuras salariales*, entra en la
     estructura de tus eventuales o contratos por horas, pestaña *Reglas
     salariales*, pulsa *Agregar una línea*, busca `PTS_PAY`, selecciónala y
     guarda.
   - Repite en cada estructura (y compañía) que deba pagar horas. La regla no
     tiene compañía, así que se ve desde todas.
   - Opcional: si tus reglas de bruto suman la categoría `BASIC`, cambia la
     categoría de la regla a `BASIC` para que las horas entren en el bruto.
2. **Contratos.** En cada contrato (*Empleados > Contratos*), sección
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
5. **Usuarios.** Cada trabajador que imputa horas necesita un usuario vinculado
   a su empleado para tener hoja de servicios.
6. **Revisores.** Quién aprueba las hojas lo decide la *Política de revisión*
   de los ajustes de Partes de horas (por defecto, los oficiales de RRHH). El
   revisor debe tener un empleado vinculado.
7. **Permisos de nómina** (*Ajustes > Usuarios*, sección *Nómina*):
   - **Oficial**: liquida horas en nóminas y ve todos los partes de horas (el
     módulo le añade ese permiso).
   - **Responsable**: además edita tarifas de proyecto y recalcula tarifas.

| Origen de la tarifa del contrato | Tarifa que se aplica, por orden |
| --- | --- |
| Contrato | *Tarifa bruta por hora* del contrato |
| Proyecto / Evento | Tarifa del proyecto para el rol de la línea → *Tarifa horaria general del personal* del proyecto |

El contrato se busca en la fecha de cada línea, entre los contratos *En curso*
o *Vencido* de la misma compañía que la línea. Si no hay contrato o falta la
tarifa, la línea queda **bloqueada**.

## Día a día: imputar y aprobar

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
   - *Sin contrato vigente en la fecha de la línea* → crea o corrige el
     contrato.
   - *El contrato no tiene tarifa por hora* → rellena la *Tarifa bruta por
     hora* del contrato.
   - *El proyecto X no tiene tarifa para el rol Y* → añade la tarifa del rol o
     la tarifa general en el proyecto.
5. **Recalcula.** Marca las líneas corregidas y pulsa **Recalcular tarifa** en
   la cabecera de la lista (o *Acciones > Recalcular tarifa*). Solo lo puede
   hacer el *Responsable* de nómina; sirve para líneas bloqueadas y pendientes.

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
   *En espera*). Se excluyen las líneas ya seleccionadas en otra nómina abierta
   del mismo empleado. También puedes añadir líneas pendientes a mano.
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
| No aprobada | Hoja sin aprobar, o hoja devuelta a borrador | Pendiente o Bloqueada, al aprobar la hoja |
| Bloqueada | Aprobar sin tarifa resoluble | Pendiente, con *Recalcular tarifa* |
| Pendiente | Aprobar con tarifa, recalcular, o cancelar la nómina | Pagada, al confirmar la nómina |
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
| No encuentro la regla «Horas de partes» | Sin traducciones cargadas se llama *Timesheet hours*; o buscas en la estructura, que solo lista sus reglas | Busca `PTS_PAY` en *Nómina > Configuración > Reglas salariales* o en *Agregar una línea* de la estructura |
| Menús y campos en inglés | El español no está instalado o no se cargaron las traducciones del módulo | Instala el español en *Ajustes > Idiomas* y actualiza las traducciones |
| La nómina carga horas pero el total no sube | `PTS_PAY` no está en la estructura salarial del contrato | Añádela a la estructura y pulsa *Calcular hoja* |
| Línea *Bloqueada* | Falta tarifa en el contrato o el proyecto, o no hay contrato vigente en esa fecha y compañía | Corrige según el *Motivo del bloqueo* y usa **Recalcular tarifa** |
| *Cargar horas pendientes* no trae nada | Hoja no aprobada, líneas sin proyecto, de otra compañía, posteriores al periodo o ya en otra nómina abierta | Aprueba la hoja o revisa la otra nómina del empleado |
| No veo la columna *Rol* | Es una columna opcional | Actívala en el selector de columnas de la lista |
| No veo la pestaña *Tarifas de personal* o no puedo editarla | Verla requiere grupo de nómina; editarla, *Responsable* | Ajusta el grupo en *Ajustes > Usuarios* |
| No deja editar ni borrar una línea | Tiene tarifa congelada o está pagada | *Cambiar a borrador* la hoja; si está pagada, cancela antes la nómina |
| No deja cambiar a borrador la hoja | Alguna línea ya está pagada | Cancela la nómina que la pagó |
| Error al confirmar: «ya están liquidadas en otra nómina» o «ya no están pendientes» | Otra nómina pagó esas líneas o se reabrió su hoja | Quita esas líneas y vuelve a calcular |
| Error al confirmar: «Las horas de partes a liquidar han cambiado desde el último cálculo» | Está activo *Confirmar nóminas sin volver a calcular* y cambiaste las horas tras calcular | Pulsa *Calcular hoja* y confirma |
| Tras instalar, las horas antiguas salen bloqueadas | Las hojas aprobadas antes de instalar no tienen tarifa | Selecciónalas en *Horas bloqueadas* y **Recalcular tarifa** |

Una *Factura rectificativa* no libera las horas: para volver a pagarlas, cancela
la nómina original.
