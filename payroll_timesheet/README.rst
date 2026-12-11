=============================
Payroll Timesheet Settlement
=============================

Liquida en las nóminas del módulo OCA ``payroll`` las horas imputadas en partes
de horas (``hr_timesheet``). Cada compañía decide si solo se liquidan las horas
de hojas aprobadas (``hr_timesheet_sheet``) o todas las horas registradas con
proyecto.

* La tarifa bruta por hora sale del **contrato** o del **proyecto según el rol**
  con el que trabajó el empleado.
* La tarifa se **congela** al aprobar la hoja de horas o, si la compañía no
  exige aprobación, al registrar la hora.
* Las horas no liquidadas quedan **pendientes** y entran en una nómina posterior.

.. contents::
   :local:

Alcance y limitaciones legales
==============================

El módulo OCA ``payroll`` no calcula retenciones fiscales, cotizaciones sociales
ni comunicaciones oficiales. Este módulo produce una **pre-nómina / liquidación
interna**: horas y bruto por trabajador. La nómina oficial se emite fuera de
Odoo, por ejemplo en una gestoría.

Dependencias
============

* ``payroll`` (`OCA/payroll <https://github.com/OCA/payroll>`_, rama ``18.0``)
* ``hr_timesheet_sheet`` (`OCA/timesheet <https://github.com/OCA/timesheet>`_,
  rama ``18.0``), que a su vez requiere ``web_widget_x2many_2d_matrix``
  (`OCA/web <https://github.com/OCA/web>`_, rama ``18.0``) y ``sale_timesheet``
* ``hr_contract``, ``hr_timesheet`` y ``project`` (estándar)

La carpeta ``oca/`` está en ``.gitignore``. Para obtener los repositorios OCA,
ejecuta desde la raíz del repositorio::

    git clone --branch 18.0 --depth 1 https://github.com/OCA/payroll.git oca/payroll
    git clone --branch 18.0 --depth 1 https://github.com/OCA/timesheet.git oca/timesheet
    git clone --branch 18.0 --depth 1 https://github.com/OCA/web.git oca/web

Añade ``oca/payroll``, ``oca/timesheet`` y ``oca/web`` al ``addons_path`` de
Odoo.

Configuración
=============

1. **Contratos** (*Empleados > Empleados > Contratos*), sección *Liquidación por horas*:

   * *Origen de la tarifa por hora* = **Contrato**: indica la *Tarifa bruta por hora*.
   * *Origen de la tarifa por hora* = **Proyecto / Evento**: la tarifa se toma del
     proyecto en el que se imputan las horas.

2. **Proyectos**, pestaña *Tarifas de personal* (solo visible para usuarios de
   nómina):

   * *Tarifa horaria general del personal*: se usa como respaldo cuando no hay
     tarifa para el rol.
   * Tarifas por rol (puesto de trabajo: monitor, coordinador, montador…).

3. **Rol del empleado**: por defecto es el *Puesto de trabajo* del empleado. Se
   puede cambiar en cada línea de parte (campo *Rol*) mientras la hoja no esté
   aprobada.

4. **Estructura salarial**: el módulo crea la regla salarial ``PTS_PAY``
   (*Horas de partes*, en inglés *Timesheet hours*, categoría ``PTS``) con su entrada ``PTS_PAY``, pero **no
   la asigna a ninguna estructura**. Añádela en *Nómina > Configuración >
   Estructuras salariales* a las estructuras de los eventuales y de los
   contratos por horas. La regla usa ``inputs.PTS_PAY.amount``. Puedes cambiar
   su categoría (por ejemplo a ``BASIC``) para que sume en el bruto de tus
   estructuras.

5. **Permisos**: los usuarios de nómina (``payroll.group_payroll_user``) pasan a
   tener también el permiso de ver todos los partes de horas, para poder liquidar los
   partes de cualquier empleado. Las tarifas e importes solo son visibles para
   los grupos de nómina. Las tarifas de proyecto las crea y edita solo el
   responsable de nómina.

6. **Modo de liquidación** (*Nómina > Configuración > Configuración*, bloque
   *Horas de partes*, por compañía): *Liquidar solo partes aprobados*.

   * **Activado** (por defecto): solo se liquidan las horas de hojas de
     servicios aprobadas; la tarifa se congela al aprobar. Cada trabajador
     necesita usuario de Odoo para tener hoja.
   * **Desactivado**: toda línea con proyecto queda *Pendiente* (o *Bloqueada*)
     al registrarse, sin hoja ni usuario. Su tarifa se recalcula si cambian
     fecha, horas, empleado, proyecto, tarea o rol, y la línea solo se bloquea
     al pagarse. Las horas registradas antes de desactivarlo quedan
     *Bloqueadas* hasta que se usa **Recalcular tarifa** sobre ellas, para no
     pagar por error horas antiguas nunca aprobadas.

Uso
===

El manual de usuario en Word, con capturas, está en el repositorio:
``docs/manuales/Manual_Liquidacion_de_horas_en_nomina.docx``. Aquí solo se
resume el funcionamiento.

Resolución de la tarifa
-----------------------

Al **aprobar** una hoja de horas (o al **registrar** la línea, si la compañía no
exige aprobación) se resuelve y congela la tarifa de cada línea con proyecto:

#. Se busca el contrato del empleado vigente en la fecha de la línea (en
   estado *En curso* o *Vencido*) y de la misma compañía que la línea. Si no
   hay ninguno, la línea queda **bloqueada**. Si el contrato existe pero sigue
   en *Nuevo*, el motivo del bloqueo lo dice.
#. Si el contrato es *por contrato*, se usa su tarifa por hora. Si es 0, la
   línea queda bloqueada.
#. Si el contrato es *por proyecto*, se usa la tarifa del proyecto para el rol
   de la línea. Si no existe, se usa la tarifa general del proyecto. Si
   tampoco hay, la línea queda bloqueada.

Un error en una línea no impide aprobar la hoja. Las líneas bloqueadas se
corrigen añadiendo lo que falta y usando **Recalcular tarifa** (botón de la lista o menú *Acciones*,
solo para el responsable de nómina), o directamente con **Cargar horas
pendientes** en la nómina, que antes vuelve a calcular las líneas bloqueadas
con motivo del empleado.

Estados de liquidación
----------------------

========================= ===================================================
Estado                    Significado
========================= ===================================================
No aprobada               La hoja de horas no está aprobada (solo con aprobación)
Bloqueada                 Hoja aprobada, pero no se pudo resolver la tarifa
Pendiente                 Tarifa congelada y todavía no pagada
Pagada                    Vinculada a una nómina confirmada
========================= ===================================================

Las líneas con tarifa congelada o pagadas no se pueden modificar ni borrar.
Para reabrir una hoja aprobada, ninguna de sus líneas puede estar pagada. Al
reabrirla se borra la tarifa congelada de las líneas no pagadas.

Liquidación en la nómina
------------------------

#. En la nómina (borrador o en espera), pestaña *Horas de partes*, pulsa
   **Cargar horas pendientes**. Primero se recalculan las líneas bloqueadas
   (con motivo) del empleado. Luego se seleccionan todas las líneas pendientes del
   empleado y de la compañía de la nómina con fecha hasta el final del
   periodo, **incluidas las de periodos anteriores**. Se excluyen las líneas
   ya seleccionadas en otra nómina abierta.
#. Quita las líneas que no quieras pagar ahora (liquidación parcial). Seguirán
   pendientes.
#. **Calcular hoja** crea o actualiza, sin duplicar, la línea de días
   trabajados ``PTS_HOURS`` (horas y días distintos) y la entrada ``PTS_PAY``
   (importe).
#. Al **confirmar**, las líneas quedan *Pagadas* y vinculadas a la nómina.
   Si una línea ya se ha pagado en otra nómina, la confirmación falla.
#. Al **cancelar** la nómina (o devolverla a borrador), las líneas vuelven a
   *Pendiente* con la misma tarifa.

Las nóminas generadas desde un **lote** cargan automáticamente las horas
pendientes antes de calcularse.

Si una nómina tiene líneas bloqueadas del empleado, se muestra un aviso con la
lista.

Menús
-----

*Nómina > Horas de partes*: **Pendientes de liquidar**, **Horas bloqueadas**,
**Horas liquidadas** y **Análisis** (pivot empleado × proyecto con horas e
importe).

Instalación sobre una base con datos
====================================

Al instalar el módulo, las líneas de hojas ya aprobadas **no se congelan**: quedan
*Bloqueadas* hasta que se recalcula su tarifa. Hay dos opciones:

* Seleccionar las líneas en *Nómina > Horas de partes > Horas bloqueadas* y
  usar **Recalcular tarifa**.
* Instalar con la variable de entorno ``PAYROLL_TIMESHEET_FREEZE_ON_INSTALL=1``
  (por ejemplo en ``docker-compose.yml``). Así el ``post_init_hook`` congela la
  tarifa de todas las líneas de hojas aprobadas durante la instalación.

Limitaciones conocidas
======================

* Las **nóminas rectificativas** (*Factura rectificativa*) no liberan las líneas pagadas por
  la nómina original. Para volver a liquidarlas, cancela la nómina original
  (requiere *Permitir la anulación de nóminas confirmadas* en los ajustes de nómina).
* Si está activo *Confirmar nóminas sin volver a calcular* y las horas seleccionadas
  cambian después del último cálculo, la confirmación se bloquea hasta que se
  vuelva a calcular la nómina.
* Fase 2 (fuera de alcance): exportación para la gestoría, tarifas con vigencia
  por fechas y pluses (nocturnidad, festivos, kilometraje).

Tests
=====

::

    odoo -d test_db -i payroll_timesheet --test-enable \
         --test-tags /payroll_timesheet --stop-after-init

Créditos
========

Autor: andressmmc. Licencia: LGPL-3.
