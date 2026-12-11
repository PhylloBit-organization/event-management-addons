# Content of the Word user manual of payroll_timesheet (see build_docx.py).
# **text** is a UI label (bold). Labels are the Spanish ones of Odoo 18 with
# the OCA and module translations, checked against the screenshots.

MANUAL = {
    "filename": "Manual_Liquidacion_de_horas_en_nomina.docx",
    "title": "Liquidación de horas en nómina",
    "subtitle": "Horas de los partes de horas pagadas en la nómina, con tarifa "
    "por contrato o por proyecto y rol, y control de lo pendiente",
    "header": "Liquidación de horas en nómina",
    "blocks": [
        # ------------------------------------------------------------ 1
        ("h1", "Para qué sirve y quién hace qué"),
        (
            "p",
            "Con este apartado de **Nómina** se pagan en la nómina las horas que "
            "los trabajadores registran en los **Partes de horas** de los proyectos. "
            "Cada hora se paga a la tarifa de su contrato, o a la del proyecto según "
            "el rol (puesto) con el que se trabajó. Las horas que no se pagan en una "
            "nómina quedan pendientes y entran en cualquier nómina posterior, sin "
            "pagarse dos veces.",
        ),
        (
            "p",
            "Es una pre-nómina interna: calcula horas e importe bruto. No calcula "
            "IRPF ni Seguridad Social.",
        ),
        (
            "table",
            ["Quién", "Qué hace"],
            [
                [
                    "Trabajador",
                    "Registra sus horas en los proyectos y, si la compañía exige "
                    "aprobación, envía su hoja de servicios.",
                ],
                ["Revisor de hojas", "Aprueba o rechaza las hojas de servicios."],
                [
                    "Responsable de nómina",
                    "Prepara contratos, tarifas y estructura; corrige las horas "
                    "bloqueadas; liquida las horas en las nóminas.",
                ],
                [
                    "Administrador",
                    "Elige una vez por compañía si solo se pagan horas aprobadas.",
                ],
            ],
            [2600, 6760],
        ),
        # ------------------------------------------------------------ 2
        ("h1", "El circuito"),
        (
            "steps",
            [
                "El trabajador registra sus horas con **proyecto**.",
                "Si la compañía exige aprobación, envía la hoja y el revisor la "
                "aprueba. Al aprobarla, cada hora recibe su tarifa, que ya no "
                "cambia.",
                "Las horas con tarifa quedan **Pendiente**; las que no tienen "
                "tarifa, **Bloqueada**, con el motivo.",
                "En la nómina del trabajador, **Cargar horas pendientes**, "
                "**Calcular hoja** y **Confirmar**. Las horas pasan a **Pagada**.",
            ],
        ),
        (
            "p",
            "Cada compañía elige el modo en el ajuste **Liquidar solo partes "
            "aprobados** (apartado 4):",
        ),
        (
            "table",
            ["", "Con aprobación (activado)", "Sin aprobación (desactivado)"],
            [
                [
                    "Qué horas se pagan",
                    "Las de hojas de servicios aprobadas",
                    "Todas las horas con proyecto, desde que se registran",
                ],
                [
                    "Cuándo se fija la tarifa",
                    "Al aprobar la hoja",
                    "Al registrar la hora; se actualiza si cambian fecha, horas, "
                    "empleado, proyecto, tarea o rol",
                ],
                ["Hojas de servicios", "Obligatorias", "No hacen falta"],
                [
                    "Usuario de Odoo del trabajador",
                    "Necesario (para tener hoja)",
                    "No necesario",
                ],
                [
                    "Cuándo deja de poder editarse",
                    "Al aprobar la hoja",
                    "Al pagarse",
                ],
            ],
            [2560, 3400, 3400],
        ),
        # ------------------------------------------------------------ 3
        ("h1", "Dónde está"),
        ("ruta", ["Nómina", "Horas de partes"]),
        ("p", "En **Nómina › Horas de partes**:"),
        (
            "bullets",
            [
                "**Pendientes de liquidar**: horas con tarifa, aún sin pagar.",
                "**Horas bloqueadas**: horas sin tarifa, con el motivo; desde aquí "
                "se recalcula la tarifa.",
                "**Horas liquidadas**: horas pagadas, con su nómina.",
                "**Análisis**: horas e importe por empleado y proyecto.",
            ],
        ),
        (
            "img",
            "08-pendientes-de-liquidar.png",
            "Horas pendientes de liquidar, agrupadas por empleado.",
        ),
        (
            "p",
            "Las columnas de tarifa, importe y estado solo las ven los usuarios de "
            "nómina; el trabajador que registra horas no las ve.",
        ),
        # ------------------------------------------------------------ 4
        ("h1", "Preparar la compañía (una vez)"),
        ("h2", "Modo de liquidación"),
        ("ruta", ["Nómina", "Configuración", "Configuración"]),
        (
            "p",
            "En el bloque **Horas de partes**, marque o desmarque **Liquidar solo "
            "partes aprobados** y pulse **Guardar**. El ajuste es de la compañía "
            "activa: si trabaja con varias, cambie de compañía y repítalo. Lo cambia "
            "un usuario con acceso a **Ajustes**.",
        ),
        (
            "img",
            "01-ajuste-liquidar-solo-aprobados.png",
            "Ajuste Liquidar solo partes aprobados.",
        ),
        (
            "bullets",
            [
                "Al **desactivarlo**, las horas registradas antes que nunca se "
                "aprobaron pasan a **Bloqueada** y no se pagan solas: seleccione en "
                "**Horas bloqueadas** las que quiera pagar y pulse **Recalcular "
                "tarifa** (apartado 9).",
                "Al **activarlo**, las horas aún no pagadas vuelven a necesitar una "
                "hoja aprobada.",
            ],
        ),
        ("h2", "La regla de nómina en la estructura salarial"),
        ("ruta", ["Nómina", "Configuración", "Reglas salariales"]),
        (
            "p",
            "El módulo instala la regla **Horas de partes**, código **PTS_PAY**, "
            "pero no la pone en ninguna estructura. Sin ella, la nómina carga las "
            "horas pero no suma el importe.",
        ),
        (
            "img",
            "02-regla-pts-pay.png",
            "La regla PTS_PAY en la lista de reglas salariales.",
        ),
        (
            "steps",
            [
                "**Nómina › Configuración › Estructuras salariales**, abra la "
                "estructura de los trabajadores por horas.",
                "Pestaña **Reglas salariales**, **Añadir una línea**, busque "
                "**PTS_PAY**, selecciónela y guarde.",
                "Repítalo en cada estructura, y en cada compañía, que deba pagar "
                "horas.",
            ],
        ),
        (
            "img",
            "03-estructura-con-pts-pay.png",
            "Estructura salarial con la regla Horas de partes.",
        ),
        # ------------------------------------------------------------ 5
        ("h1", "El contrato de cada trabajador"),
        ("ruta", ["Empleados", "Empleados", "Contratos"]),
        (
            "p",
            "En el contrato, pestaña **Información del salario**, sección "
            "**Liquidación por horas**, elija el **Origen de la tarifa por hora**:",
        ),
        (
            "bullets",
            [
                "**Contrato**: rellene **Tarifa bruta por hora**. Todas sus horas "
                "se pagan a esa tarifa.",
                "**Proyecto / Evento**: la tarifa sale del proyecto donde se "
                "registra cada hora (apartado 6).",
            ],
        ),
        (
            "p",
            "Compruebe también que la **Estructura salarial** es la del apartado 4 "
            "y que el contrato está **En curso**.",
        ),
        (
            "img",
            "04-contrato-liquidacion-por-horas.png",
            "Contrato con tarifa por hora propia.",
        ),
        (
            "table",
            ["Origen de la tarifa", "Tarifa que se aplica, por orden"],
            [
                ["Contrato", "**Tarifa bruta por hora** del contrato"],
                [
                    "Proyecto / Evento",
                    "Tarifa del proyecto para el rol de la hora; si no hay, "
                    "**Tarifa horaria general del personal** del proyecto",
                ],
            ],
            [2800, 6560],
        ),
        (
            "p",
            "El contrato se busca en la fecha de cada hora, entre los contratos "
            "**En curso** o **Vencido** de la misma compañía. Un contrato en "
            "**Nuevo** no cuenta. Si no hay contrato o falta la tarifa, la hora "
            "queda **Bloqueada**.",
        ),
        # ------------------------------------------------------------ 6
        ("h1", "Las tarifas del proyecto"),
        ("ruta", ["Proyecto", "Configuración", "Proyectos"]),
        ("p", "En el proyecto, pestaña **Tarifas de personal**:"),
        (
            "bullets",
            [
                "**Tarifa horaria general del personal**: la que se usa cuando no "
                "hay tarifa para el rol.",
                "Una línea por **Rol** (puesto de trabajo) con su tarifa, mayor que "
                "cero y sin repetir rol.",
            ],
        ),
        (
            "img",
            "05-proyecto-tarifas-de-personal.png",
            "Tarifas de personal de un proyecto.",
        ),
        (
            "p",
            "La pestaña solo la ven los usuarios de nómina y solo el "
            "**Responsable** de nómina la cambia. Al duplicar un proyecto se copian "
            "sus tarifas.",
        ),
        # ------------------------------------------------------------ 7
        ("h1", "Roles, usuarios y permisos"),
        (
            "bullets",
            [
                "**Rol**: rellene el **Puesto de trabajo** de cada empleado. Es el "
                "rol que reciben por defecto sus horas.",
                "**Usuario** (solo con aprobación): cada trabajador que registra "
                "horas necesita un usuario vinculado a su empleado para tener hoja "
                "de servicios.",
                "**Revisor** (solo con aprobación): quién aprueba lo decide la "
                "**Política de revisión** de los ajustes de **Partes de horas** "
                "(por defecto, los oficiales de RR. HH.). El revisor debe tener un "
                "empleado vinculado.",
                "**Permisos de nómina** (**Ajustes › Usuarios y compañías › "
                "Usuarios**, sección **Nómina**): **Oficial** liquida horas y ve "
                "todos los partes; **Responsable**, además, cambia tarifas de "
                "proyecto y recalcula tarifas.",
            ],
        ),
        # ------------------------------------------------------------ 8
        ("h1", "Registrar y aprobar las horas"),
        ("h2", "Con aprobación"),
        ("ruta", ["Partes de horas", "Mis partes de horas", "Mis Hojas de Servicios"]),
        (
            "steps",
            [
                "El trabajador abre (o crea) la hoja de la semana y registra sus "
                "horas en la pestaña **Resumen** o **Detalles**, siempre con "
                "**proyecto**. Las horas sin proyecto no se pagan nunca.",
                "En **Detalles** está la columna **Rol**, con su puesto. Si ese día "
                "trabajó en otro puesto, lo cambia ahí.",
                "Pulsa **Enviar a Revisor**. La hoja pasa a **Esperando revisión**.",
            ],
        ),
        (
            "img",
            "06-hoja-detalles-con-rol.png",
            "Hoja de servicios esperando revisión, con el rol de cada hora.",
        ),
        (
            "ruta",
            ["Partes de horas", "Para Revisar", "Hojas de Servicios para Revisar"],
        ),
        (
            "steps",
            [
                "El revisor abre la hoja y pulsa **Aprobar**. Cada hora recibe su "
                "tarifa y pasa a **Pendiente**, o a **Bloqueada** si falta tarifa. "
                "Una hora bloqueada no impide aprobar la hoja.",
                "**Rechazar** devuelve la hoja al trabajador (estado **Abierto**) "
                "sin fijar tarifas.",
            ],
        ),
        ("img", "07-hojas-para-revisar.png", "Hojas de servicios para revisar."),
        (
            "p",
            "Una hora con tarifa fijada no se puede cambiar ni borrar. Para "
            "corregirla, abra la hoja aprobada y pulse **Cambiar a borrador**: se "
            "quitan las tarifas y se vuelven a calcular al aprobar. No se puede si "
            "alguna hora de la hoja ya está pagada.",
        ),
        ("h2", "Sin aprobación"),
        (
            "p",
            "El trabajador registra la hora en la tarea (pestaña **Partes de "
            "horas**) o en **Partes de horas**, con proyecto y, si hace falta, el "
            "**Rol**. No necesita hoja ni usuario. La hora queda al momento "
            "**Pendiente** con su tarifa, o **Bloqueada** si falta. Hasta que se "
            "paga, se puede corregir y la tarifa se recalcula sola.",
        ),
        # ------------------------------------------------------------ 9
        ("h1", "Horas bloqueadas"),
        ("ruta", ["Nómina", "Horas de partes", "Horas bloqueadas"]),
        ("p", "La columna **Motivo del bloqueo** dice qué falta:"),
        (
            "table",
            ["Motivo del bloqueo", "Qué hacer"],
            [
                [
                    "El contrato X sigue en estado Nuevo: pásalo a En curso",
                    "Abra el contrato y páselo a **En curso**.",
                ],
                [
                    "Sin contrato vigente en la fecha de la línea",
                    "Cree o corrija el contrato (fechas, estado, compañía).",
                ],
                [
                    "El contrato no tiene tarifa por hora",
                    "Rellene la **Tarifa bruta por hora** del contrato.",
                ],
                [
                    "El proyecto X no tiene tarifa para el rol Y",
                    "Añada la tarifa de ese rol o la tarifa general en el proyecto.",
                ],
            ],
            [4200, 5160],
        ),
        (
            "steps",
            [
                "Corrija el contrato o el proyecto.",
                "Si va a liquidarlas ya, no hace falta nada más: **Cargar horas "
                "pendientes** en la nómina (apartado 10) recalcula antes las horas "
                "bloqueadas del empleado.",
                "Para recalcular sin nómina, vuelva a **Horas bloqueadas**, marque "
                "las horas corregidas y pulse **Recalcular tarifa** (o **Acciones › "
                "Recalcular tarifa**). Solo lo puede hacer el **Responsable** de "
                "nómina.",
                "Las horas pasan a **Pendiente**.",
            ],
        ),
        (
            "img",
            "09-horas-bloqueadas-recalcular.png",
            "Hora bloqueada seleccionada, con el botón Recalcular tarifa.",
        ),
        # ------------------------------------------------------------ 10
        ("h1", "Liquidar las horas en una nómina"),
        ("ruta", ["Nómina", "Nóminas del empleado"]),
        (
            "p",
            "Una nómina paga las horas pendientes del empleado y de su compañía con "
            "fecha hasta el final del periodo, incluidas las de meses anteriores.",
        ),
        (
            "steps",
            [
                "**Nuevo**: elija el empleado y el periodo. El contrato y la "
                "estructura se rellenan solos.",
                "Pestaña **Horas de partes**: pulse **Cargar horas pendientes**. "
                "Antes de cargarlas, recalcula las horas bloqueadas del empleado: "
                "las que ya tienen contrato y tarifa se cargan también. Si quedan "
                "horas bloqueadas, sale un aviso arriba y su lista al final de la "
                "pestaña: no se pagan hasta corregirlas.",
            ],
        ),
        (
            "img",
            "10-nomina-pestana-horas.png",
            "Nómina en borrador, con el aviso de horas bloqueadas.",
        ),
        (
            "steps",
            [
                "¿Pago parcial? Quite de la lista las horas que no quiera pagar "
                "ahora: siguen pendientes para otra nómina. Debajo ve el total de "
                "horas e importe.",
            ],
            {"continue": True},
        ),
        (
            "img",
            "11-nomina-horas-cargadas.png",
            "Horas pendientes cargadas en la nómina.",
        ),
        (
            "steps",
            [
                "Pulse **Calcular hoja**. La nómina pasa a **En espera**. En "
                "**Días trabajados y entradas** aparecen la línea **PTS_HOURS** "
                "(horas y días) y la entrada **PTS_PAY** (importe).",
            ],
            {"continue": True},
        ),
        (
            "img",
            "12-nomina-dias-y-entradas.png",
            "Horas y su importe en Días trabajados y entradas.",
        ),
        (
            "steps",
            [
                "En **Cálculo de la nómina** sale la línea **Horas de partes** con "
                "el importe.",
                "Pulse **Confirmar**. La nómina pasa a **Hecho** y sus horas a "
                "**Pagada**.",
            ],
            {"continue": True},
        ),
        (
            "img",
            "13-nomina-calculo.png",
            "Línea Horas de partes en el cálculo de la nómina.",
        ),
        (
            "p",
            "Si pulsa **Refrescar datos externos**, vuelva a pulsar **Calcular "
            "hoja** antes de confirmar.",
        ),
        # ------------------------------------------------------------ 11
        ("h1", "Nóminas por lote"),
        ("ruta", ["Nómina", "Procesamientos de nóminas"]),
        (
            "steps",
            [
                "**Nuevo**: nombre y periodo.",
                "Pulse **Generar nóminas**, añada los empleados y pulse **Generar**.",
                "Cada nómina se crea calculada y con sus horas pendientes ya "
                "cargadas. Abra las que quiera ajustar (apartado 10) y confírmelas.",
            ],
        ),
        (
            "img",
            "16-lote-generar-nominas.png",
            "Generar las nóminas de un lote.",
        ),
        # ------------------------------------------------------------ 12
        ("h1", "Horas pagadas y análisis"),
        ("ruta", ["Nómina", "Horas de partes", "Horas liquidadas"]),
        ("p", "Cada hora pagada lleva la nómina que la pagó."),
        ("img", "14-horas-liquidadas.png", "Horas liquidadas con su nómina."),
        ("ruta", ["Nómina", "Horas de partes", "Análisis"]),
        ("p", "Tabla dinámica de horas e importe por empleado y proyecto."),
        ("img", "15-analisis.png", "Análisis de horas e importes."),
        # ------------------------------------------------------------ 13
        ("h1", "Deshacer una liquidación"),
        (
            "bullets",
            [
                "**Cancelar nómina** (estado **Rechazada**) o **Cambiar a "
                "borrador** sueltan sus horas, que vuelven a **Pendiente** con la "
                "misma tarifa.",
                "Una nómina **Hecho** solo se puede cancelar si está activo "
                "**Permitir la anulación de nóminas confirmadas** en **Nómina › "
                "Configuración › Configuración**.",
                "La **Factura rectificativa** no suelta las horas: para volver a "
                "pagarlas, cancele la nómina original.",
            ],
        ),
        # ------------------------------------------------------------ 14
        ("h1", "Estados de una hora"),
        (
            "table",
            ["Estado", "Llega desde", "Sale hacia"],
            [
                [
                    "No aprobada (solo con aprobación)",
                    "Hoja sin aprobar, o devuelta a borrador",
                    "Pendiente o Bloqueada, al aprobar la hoja",
                ],
                [
                    "Bloqueada",
                    "Aprobar o registrar sin tarifa; horas antiguas al desactivar "
                    "la aprobación",
                    "Pendiente, con Recalcular tarifa o al Cargar horas pendientes",
                ],
                [
                    "Pendiente",
                    "Aprobar o registrar con tarifa, recalcular o cancelar la nómina",
                    "Pagada, al confirmar la nómina",
                ],
                ["Pagada", "Confirmar la nómina", "Pendiente, al cancelar la nómina"],
            ],
            [2700, 3530, 3130],
        ),
        # ------------------------------------------------------------ 15
        ("h1", "Mensajes"),
        (
            "table",
            ["Mensaje", "Qué quiere decir", "Qué hacer"],
            [
                [
                    "La línea de parte de … tiene la tarifa congelada. Reabre su "
                    "hoja de horas antes de modificarla o borrarla.",
                    "La hoja de esa hora está aprobada.",
                    "**Cambiar a borrador** la hoja, corregir y aprobar de nuevo.",
                ],
                [
                    "La línea de parte de … está liquidada en la nómina … y no se "
                    "puede modificar / borrar.",
                    "La hora ya está pagada.",
                    "Cancele antes esa nómina.",
                ],
                [
                    "Esta hoja de horas no se puede reabrir porque algunas de sus "
                    "líneas ya están liquidadas en nóminas: …",
                    "Alguna hora de la hoja está pagada.",
                    "Cancele la nómina que la pagó.",
                ],
                [
                    "La nómina … no se puede confirmar: estas líneas de partes ya "
                    "están liquidadas en otra nómina / ya no están pendientes",
                    "Otra nómina pagó esas horas, o se reabrió su hoja.",
                    "Quite esas horas y vuelva a calcular.",
                ],
                [
                    "Las horas de partes a liquidar han cambiado desde el último "
                    "cálculo. Vuelve a calcular la nómina antes de confirmarla.",
                    "Cambió las horas después de calcular, con **Confirmar nóminas "
                    "sin volver a calcular** activo.",
                    "Pulse **Calcular hoja** y confirme.",
                ],
                [
                    "La nómina … tiene horas de partes por liquidar pero no tiene "
                    "contrato.",
                    "Falta el contrato en la nómina.",
                    "Elija el contrato y vuelva a calcular.",
                ],
                [
                    "Las horas de partes solo se pueden cargar en nóminas en "
                    "borrador o en espera.",
                    "La nómina ya está hecha o rechazada.",
                    "Use otra nómina o pásela a borrador.",
                ],
                [
                    "Solo los responsables de nómina pueden recalcular tarifas.",
                    "Falta el permiso **Responsable** de nómina.",
                    "Pídaselo a quien gestiona los usuarios.",
                ],
                [
                    "El rol … pertenece a la compañía …, pero el proyecto … "
                    "pertenece a …",
                    "El rol de la tarifa es de otra compañía.",
                    "Use un rol de la compañía del proyecto o sin compañía.",
                ],
            ],
            [3700, 2830, 2830],
        ),
        # ------------------------------------------------------------ 16
        ("h1", "Preguntas frecuentes"),
        (
            "faq",
            "¿Por qué la nómina carga horas pero el total no sube?",
            "La regla PTS_PAY no está en la estructura salarial del contrato "
            "(apartado 4). Añádala y pulse Calcular hoja.",
        ),
        (
            "faq",
            "¿Por qué «Cargar horas pendientes» no trae nada?",
            "La hoja no está aprobada, las horas no tienen proyecto, son de otra "
            "compañía, posteriores al periodo o ya están en otra nómina abierta del "
            "mismo empleado.",
        ),
        (
            "faq",
            "He corregido el contrato y la hora sigue bloqueada.",
            "El bloqueo se fija al aprobar (o registrar) la hora. Pulse Cargar "
            "horas pendientes en la nómina, o Recalcular tarifa en Horas "
            "bloqueadas. Las horas que nunca tuvieron tarifa (al instalar o al "
            "quitar la aprobación) solo se desbloquean con Recalcular tarifa.",
        ),
        (
            "faq",
            "La nómina no tiene contrato ni estructura.",
            "Se creó cuando el contrato aún estaba en Nuevo. Pase el contrato a "
            "En curso y cree la nómina de nuevo.",
        ),
        (
            "faq",
            "¿Por qué siguen «No aprobada» si no queremos aprobar hojas?",
            "La compañía de la hora tiene activado Liquidar solo partes aprobados. "
            "Desactívelo y recalcule las horas antiguas que quiera pagar.",
        ),
        (
            "faq",
            "¿Por qué al instalar o al quitar la aprobación salen horas bloqueadas?",
            "Nunca se les fijó tarifa y no se pagan solas a propósito. Selecciónelas "
            "en Horas bloqueadas y pulse Recalcular tarifa.",
        ),
        (
            "faq",
            "No veo la columna Rol.",
            "Es opcional: actívela en el selector de columnas de la lista.",
        ),
        (
            "faq",
            "No veo la pestaña Tarifas de personal o no puedo cambiarla.",
            "Verla requiere un permiso de nómina; cambiarla, Responsable.",
        ),
        (
            "faq",
            "¿Si cambio la tarifa del proyecto, cambian las horas ya aprobadas?",
            "No. La tarifa queda fijada al aprobar (o al registrar, sin "
            "aprobación). Para aplicar la nueva a horas aún no pagadas, use "
            "Recalcular tarifa.",
        ),
        (
            "faq",
            "¿Calcula IRPF o Seguridad Social?",
            "No. Calcula horas e importe bruto; las retenciones se hacen en el "
            "programa de nóminas oficial.",
        ),
    ],
}
