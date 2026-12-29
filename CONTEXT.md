# Contexto de trabajo — event-management-addons

> **Documento vivo.** Toda sesión nueva lo lee antes de empezar, y lo actualiza al
> terminar cada tarea, en el mismo commit que el código. Actualizar = cambiar
> «Última actualización», el estado del módulo tocado, las decisiones nuevas y
> los próximos pasos. Lo que ya está en el código, el git log o los README no se
> copia aquí: solo el estado, las decisiones y lo pendiente.

Última actualización: 2026-12-23 · Repo: `D:\GitHub\event-management-addons` ·
Odoo 18.0 Community · Rama `main`, sin remoto configurado.

## 1. Reglas de trabajo (acordadas con el usuario)

- **Módulos genéricos.** Ningún nombre ni referencia al cliente (el grupo de
  empresas de `CLAUDE.md`) en nombres de módulo, campos, códigos, textos,
  README ni commits, aunque `CLAUDE.md` y los `*_SPEC.md` usen el prefijo
  `aza_`. Antes de cerrar un módulo, comprobar con `grep -ri aza <modulo>`.
  - Sin prefijo de cliente en el nombre del módulo. Prefijo neutro y corto para
    campos y métodos, elegido con el usuario.
  - Manifiesto con `author: "andressmmc"` y licencia LGPL-3.
- **Commit al terminar cada tarea**, sin esperar a que lo pida:
  - Solo los ficheros de esa tarea; nunca `oca/` ni `database/`.
  - Mensaje estilo OCA (`[ADD]/[IMP]/[FIX] modulo: ...`) más la línea
    `Co-Authored-By`.
  - Sin push.
- Responder en español. Textos del código en inglés, con traducción en
  `i18n/es.po`.
- Estilo OCA y API de Odoo 18 (`<list>`, `invisible=`), multicompañía, `sudo()`
  solo si está justificado en un comentario, y tests. Detalle en `CLAUDE.md`.
- Las dependencias OCA (rama 18.0) se clonan en `oca/`, que está en
  `.gitignore`. Los comandos están en `payroll_timesheet/README.rst`.
- Las especificaciones de partida son los `*_SPEC.md` de la raíz. Son un punto
  de partida: si el código real de Odoo u OCA las contradice, se adapta el
  diseño y se documenta la diferencia.

## 2. Entorno local (Docker en WSL)

- **Docker solo existe dentro de WSL** (Ubuntu 24.04, Docker Engine, sin sudo).
  En Windows no hay `docker`.
- `docker-compose.yml` y `odoo.conf` están en la raíz:
  - Contenedores `odoo:18.0` y `postgres:16`.
  - El repo se monta en `/mnt/extra-addons`, más `oca/payroll`,
    `oca/timesheet` y `oca/web` en el `addons_path`.
- Lanzar comandos desde la herramienta Bash de Claude:
  ```bash
  wsl.exe -e bash -lc 'mkdir -p ~/odoo-logs && cd /mnt/d/GitHub/event-management-addons && docker compose run --rm -T odoo odoo -d <db_test> -i <modulo> --test-enable --test-tags /<modulo> --stop-after-init --without-demo=all --load-language=es_ES > ~/odoo-logs/<modulo>.log 2>&1'
  ```
  - Pasar la salida por `tr -d '\0'`.
  - Los logs van a `~/odoo-logs/`, no a `/tmp`, porque WSL se reinicia entre
    llamadas.
  - Las bases de test se crean y se borran (`dropdb -U odoo --force <db>` en el
    servicio `db`).
  - Los tests `HttpCase` que llaman a rutas públicas dan **404** si varias
    bases cumplen `dbfilter = ^pts_`: añadir `--db-filter="^<db>$"` al
    comando de test (y usar una base `pts_…`).
- **WSL se apaga cuando no queda ningún proceso abierto, y Odoo se para con él.**
  - Para dejar Odoo visible, mantener un proceso vivo en segundo plano:
    `wsl.exe -e bash -lc 'exec sleep infinity'`.
  - Otra opción es que el usuario tenga Ubuntu abierto.
  - Para volver a levantarlo: `docker compose up -d`.
- **Base de demostración `pts_es`** (español), en http://localhost:8069.
  - Usuarios en la cabecera de `docker-compose.yml`.
  - Datos de ejemplo de `payroll_timesheet`: compañía «Empresa Demo» en modo
    sin aprobación; estructura «Eventuales por horas»; Ana, Luis y Marta; el
    proyecto «Evento Fiesta Fin de Año».
- **Para comprobar etiquetas sin navegador:** `odoo shell` y
  `env[model].get_views(...)` con `lang=es_ES`. Así se verificó la guía.
- **Chrome (extensión de Claude):** se congeló al cargar Odoo y no se pudo
  recorrer la interfaz.
- **Base `aza-animaciones-pruebas`** (copia de la base de pruebas del cliente,
  revisada el 2026-12-02). Solo lectura por ahora; no citar su nombre en
  módulos.
  - **Segura:** ya viene neutralizada (`database.is_neutralized`). El único
    servidor de correo es el ficticio (`invalid`), no lee correo entrante y la
    única tarea activa es el autovacuum. Tiene 122 correos antiguos en estado
    `exception`.
  - **Datos:** Odoo 18.0, 5 compañías, 13 usuarios internos, solo `es_ES`.
    8 empleados y 1 contrato (en curso), 0 nóminas, 151 partes con proyecto
    (agosto a noviembre de 2026), 67 proyectos y 218 pedidos. `payroll`
    instalado (18.0.1.4.1, la misma versión que `oca/payroll`).
    `hr_timesheet_sheet` no está instalado.
  - **Ya es usable (2026-12-02)** con el servicio `odoo-client`
    (http://localhost:8070, perfil `client` de `docker-compose.yml`):
    - Código: `database/extra-addons`, copia de la carpeta de addons del
      servidor del cliente. Cubre los 237 módulos instalados y no faltan
      modelos. Su `addons_path` y `dbfilter` están en
      `database/odoo-client.conf` (ignorado en git). La carpeta raíz va
      primero: `payment_redsys` está también en `l10n-spain`, pero la base
      usa la versión suelta (18.0.1.0.1). La subcarpeta
      `event-management-addons` (copia antigua de este repo) no se monta.
    - Librerías Python añadidas en `docker/client/Dockerfile`: schwifty,
      pycountry, openupgradelib, xmlsig, PyNaCl, pycryptodome.
    - Comparte el volumen `odoo-data` con `odoo`, así que tiene el filestore
      (290 MB).
    - Arranque: `docker compose --profile client up -d --build odoo-client`.
  - **Versiones distintas del código:** los 4 `stock_picking_section_note*`
    están en 18.0.1.0.2 en la carpeta y en 18.0.1.0.1 en la base (en el
    servidor hay un cambio sin aplicar con `-u`). No hacer `-u` de esos sin
    hablarlo.
  - **Instalación de `payroll_timesheet` a medias en el servidor del cliente:**
    `payroll_timesheet`, `hr_timesheet_sheet` y `web_widget_x2many_2d_matrix`
    estaban en `to install` en la base original (2026-12-02 15:11, usuario
    administrador). En la carpeta del servidor falta
    `web_widget_x2many_2d_matrix` (OCA/web, dependencia de
    `hr_timesheet_sheet`), y su `payroll_timesheet` es una versión antigua
    (commit 5ab6c49, sin el ajuste de aprobación). Para desplegar hay que
    llevar al servidor ese módulo de OCA/web y la versión actual del nuestro.
  - **`payroll_timesheet` instalado en la copia (2026-12-02, con permiso del
    usuario):**
    - Copia de seguridad previa en WSL:
      `~/odoo-backups/client-copy-before-pts.dump` (`pg_restore` para volver).
    - `odoo-client` monta `payroll_timesheet` (de este repo) y
      `web_widget_x2many_2d_matrix` (de `oca/web`) en `/mnt/dev-addons`, al
      final del `addons_path`. `hr_timesheet_sheet` es el del cliente (misma
      versión 18.0.1.3.2 que `oca/timesheet`).
    - Se instaló sin errores: 240 módulos. Interfaz, assets, menús y vistas de
      nómina, hojas, partes, contratos y proyectos cargan sin errores.
    - `database/odoo-client.conf` necesita `data_dir = /var/lib/odoo`; sin él
      Odoo buscaba el filestore en otra carpeta.
    - **Estado de los datos:** los 151 partes están en «No aprobada» (128 de
      la compañía principal y 23 de la de logística): todas las compañías
      tienen la aprobación activada por defecto y no hay hojas. No hay
      estructuras salariales y solo hay 1 contrato (sin estructura). 2 de los
      7 empleados con partes no tienen usuario. Para probar hace falta
      configurar (estructura, contratos o tarifas por proyecto y, según se
      decida, quitar la aprobación).
  - **Usuario local:** `admin.local`, administrador con acceso a todas las
    compañías, creado solo en esta copia con permiso del usuario. La
    contraseña está en `database/.local/cred.txt` (ignorado en git); no
    copiarla en el repo.
- **`database/`** contiene una copia de la base del cliente. Está en
  `.gitignore`: no subirla ni citar su nombre en módulos ni commits.

## 3. Módulos del repositorio

| Módulo | Origen | Estado |
| --- | --- | --- |
| `payroll_timesheet` | Desarrollado en estas sesiones | Funcional, 25/25 tests en verde. Hay decisiones abiertas (§4.7) |
| `sale_project_single_project` | Desarrollado en otra sesión | 13/13 tests en verde (§5) |
| `street_directory` | Ya existía en el repo | Corregido en 18.0.3.1.0 (§8): 6/6 tests en verde |
| `sale_brochure` | Ya existía en el repo | Corregido en 18.0.1.1.1 (§9): 15/15 tests en verde |
| `forcemail_sender`, `stock_return_origin_location` | Ya existían en el repo | No revisados en estas sesiones |
| `cr_stripe_payment_recurring` | Añadido por el usuario (2026-12-02), igual que la copia de producción (instalado allí, 18.0.1.0.1). Licencia OPL-1, repo privado | 23/26 tests en verde (§8) |
| `website_aguaflash` | Añadido por el usuario (b38149a) | 18.0.1.0.4 (2026-12-22): logo de 132 px arriba que baja a 92 px al hacer scroll. 18.0.1.0.3 (2026-12-21): botón «Iniciar sesión» (o «Mi cuenta» si ya ha entrado) con efecto de agua, «Tienda» en lugar de «Packs» en el menú, logo más grande que ya no encoge al bajar y efecto de llenado en «sin cargar». Solo QWeb y CSS: basta con actualizar el módulo |
| `stock_picking_nfc` | Desarrollado por el usuario (repo propio, traído aquí el 2026-12-22) | 18.0.1.2.0 (2026-12-28): contar **a granel** (una tarjeta por montón, pregunta «¿Cuántas?», se elige en el producto) y **Tablero NFC** (Inventario › Productos). Hace falta `-u` (campos, vistas y menú nuevos). Tests nuevos `test_nfc_bulk.py`, sin ejecutar aquí; la cuenta se comprobó con un simulador y las ventanas en pruebas con datos inventados. 18.0.1.1.0 (2026-12-22): menú Inventario › Productos › Tarjetas NFC (producto, texto, chip, fecha, autor), botón en la ficha del producto, dar de baja/recuperar tarjetas (una dada de baja no cuenta al escanear) y el chip grabado en la ventana de grabar. Instalado en pruebas en 18.0.1.0.1: hace falta `-u` (modelo y vistas nuevos). Tests Odoo sin ejecutar aquí (no hay Docker); probado a mano en pruebas |
| `ai_bill_reader` | Desarrollado por el usuario (repo propio `ai_bill_reader`, OPL-1, traído aquí el 2026-12-28) | 18.0.1.1.0: lee con Claude el PDF de las facturas de **proveedor**, comprueba bases, IVA, retención y total, y nunca confirma. Pantalla «Lector de facturas» (Facturación › Proveedores). Necesita `anthropic>=2` en la imagen de Odoo y la clave en Ajustes › Facturación. `lib/` probado sin Odoo (35 tests en su repo); los tests de Odoo, sin ejecutar. Los cambios se hacen en su repo y se copian aquí. |
| `phyllobit_ai_assistant` | Producto de Phyllobit (OPL-1), traído aquí el 2026-12-28 desde su repo (`project_construction`, rama `abril`, aa54db3a) | 18.0.1.2.1: asistente dentro de Odoo (guías, cifras, preguntas y preparar documentos). Solo depende de `base_setup` y `web`. Sin IA hasta que un administrador la active y ponga la clave en Ajustes; con ella necesita `anthropic>=2` en la imagen. No se modifica aquí: se copia de su repo. |
| `phyllobit_ai_assistant_events` | Nuevo (2026-12-28), OPL-1 | 18.0.1.0.0: guías, datos y artículos de NFC, lector de facturas y horas en nómina. Entra solo (`auto_install`) con el asistente, que además puede usar la clave del lector. Lo de un módulo sin instalar se carga, pero no se muestra. |

## 4. `payroll_timesheet`: liquidar horas de partes en nómina

**Requerimiento del cliente.** Para los trabajadores eventuales, registrar en
las tareas el proyecto y las horas de cada empleado, y luego sacar con el
`payroll` de OCA una nómina por periodo y liquidarla. Lo que no se liquide
queda pendiente. La especificación está en `payroll_timesheet_SPEC.md`, con
prefijo `pts_`.

### 4.1 Estado

- Versión `18.0.1.2.0`. Instala y actualiza (`-i`/`-u`) sin avisos y con
  `es_ES` cargado.
- 25 tests, todos en verde.
- Cambios del 2026-12-11 (el usuario no lograba liquidar en pruebas: los
  contratos de Kevin Arteaga y Bruno Hita estaban en *Nuevo*, las líneas se
  bloquearon al aprobar las hojas con «Sin contrato vigente» y no se
  recalculaban solas):
  - Si hay un contrato en *Nuevo* en la fecha, el motivo lo dice («El contrato
    X sigue en estado Nuevo: pásalo a En curso»).
  - *Cargar horas pendientes* recalcula antes las líneas bloqueadas **con
    motivo** del empleado (`_pts_retry_blocked_lines`). Las nunca congeladas
    (sin motivo, p. ej. anteriores a desactivar la aprobación) siguen
    esperando *Recalcular tarifa* manual (test 19 y 24).
  - Una nómina creada con el contrato en *Nuevo* queda sin contrato ni
    estructura: hay que crearla de nuevo tras activar el contrato.
  - Manual en Word actualizado (apartados 5, 9, 10, 14 y preguntas); solo
    cambió el texto, las capturas son las mismas.
- Cambios del 2026-12-02 (al hacer los manuales):
  - Las tarifas (`pts_pay_rate`, `pts_hourly_wage`, `pts_default_hourly_rate`,
    `hourly_rate`) llevan `aggregator=None`: las listas agrupadas sumaban
    tarifas.
  - El aviso de horas bloqueadas de la nómina salía en inglés y sin espacio
    («1approved…»): Odoo extrae el término con la etiqueta `<span>` incluida.
    Ahora el texto va en `<p class="d-inline ms-1">` y ya no dice «aprobadas».
  - `i18n/es.po` se genera con la exportación de Odoo
    (`--i18n-export --language=es_ES --modules=payroll_timesheet`) y se
    completan los vacíos. El antiguo `gen_po.py` de la sesión quitaba las
    etiquetas de los términos de vista: no volver a usarlo.
  - OCA `payroll` evalúa las reglas con `api.call_kw`, que pierde el idioma
    del contexto: la línea de nómina salía como «Timesheet hours».
    `get_lines_dict` corrige el nombre, solo para la regla `PTS_PAY`. El fallo
    afecta a todas las reglas de OCA: candidato a informar en OCA/payroll.
- Lint con ruff limpio, salvo avisos de estilo que no son del módulo (I001,
  RUF012).
- Documentación:
  - `README.rst`, la referencia técnica.
  - `readme/USAGE.md`, la guía de uso, con etiquetas verificadas contra las
    vistas traducidas.
  - Guía rápida publicada como documento de Claude:
    https://claude.ai/artifact/EBXBadx71Qfbqb7kNDrNGt. Hay que mantenerla
    sincronizada con `USAGE.md`.
  - **Manual de usuario en Word** (§6):
    `docs/manuales/Manual_Liquidacion_de_horas_en_nomina.docx`.
- Último commit del módulo: `55f5ac1`.

### 4.2 Dependencias

- `payroll` (OCA/payroll) y `hr_timesheet_sheet` (OCA/timesheet), que a su vez
  arrastra `web_widget_x2many_2d_matrix` (OCA/web) y `sale_timesheet`.
- Además `hr_contract`, `hr_timesheet` y `project`.

### 4.3 Diseño

- **Contrato.** `pts_rate_source` (contrato o proyecto) y `pts_hourly_wage`.
- **Proyecto.** `pts_default_hourly_rate` y un One2many al modelo nuevo
  `project.payroll.rate` (proyecto, rol = `hr.job`, tarifa).
  - Este modelo tiene una ir.rule multicompañía.
  - No usa `check_company` en `job_id`: los proyectos sin compañía son
    compartidos. En su lugar, `_check_job_company` solo compara compañías si el
    proyecto tiene una.
- **Línea de parte** (`account.analytic.line`):
  - Campos `pts_job_id` (rol), `pts_pay_rate`, `pts_pay_amount`,
    `pts_rate_origin`, `pts_payslip_id`, `pts_block_reason` y
    `pts_payroll_state` (No aprobada / Bloqueada / Pendiente / Pagada,
    computado y almacenado).
  - Los campos de importe llevan `groups=payroll.group_payroll_user`.
- **Resolución de la tarifa** (`_pts_resolve_pay_rate`): contrato vigente
  (en curso o vencido) de la compañía de la línea → tarifa del contrato, o
  tarifa del proyecto por rol, o tarifa general del proyecto → si no hay,
  bloqueada con motivo (distingue contrato en *Nuevo* de sin contrato).
- **Ajuste por compañía** `pts_require_sheet_approval` (*Liquidar solo partes
  aprobados*, activado por defecto):
  - Activado: la tarifa se congela al aprobar la hoja de `hr_timesheet_sheet`
    (`action_timesheet_done`) y se borra al reabrirla.
  - Desactivado: se congela al registrar la línea y se recalcula al editar
    fecha, horas, empleado, proyecto, tarea o rol, hasta que se paga. No hacen
    falta hojas ni usuarios.
  - Las líneas antiguas nunca congeladas quedan Bloqueadas hasta que se
    recalculan.
- **Nómina** (`hr.payslip`):
  - M2M `pts_timesheet_line_ids` (tabla `hr_payslip_pts_timesheet_rel`) y el
    botón *Cargar horas pendientes* (borrador o en espera, todas las horas
    hasta `date_to`).
  - Upsert de días trabajados `PTS_HOURS` y de la entrada `PTS_PAY` en
    `compute_sheet`.
  - Al confirmar se vinculan las líneas; al cancelar o volver a borrador se
    liberan.
  - En lote se cargan automáticamente (asistente `hr.payslip.employees`,
    contexto `pts_autoload_hours`).
- **Regla salarial** `PTS_PAY`: categoría `PTS`, sin estructura asignada (la
  asigna el usuario).
- **Protección.** Las líneas pagadas no se pueden editar ni borrar. Las
  congeladas tampoco mientras su hoja aprobada lo esté, salvo con el contexto
  `pts_allow_refreeze`.
- **`post_init_hook`.** Congela las hojas ya aprobadas solo si existe la
  variable de entorno `PAYROLL_TIMESHEET_FREEZE_ON_INSTALL=1`.
- **Referencias de nómina en mensajes:** usar siempre `_pts_get_reference()`,
  porque `display_name` es False en nóminas creadas por código.

### 4.4 Diferencias con la SPEC (verificadas en el código OCA 18.0)

- La generación por lote está en el asistente `hr.payslip.employees`, no en
  `hr.payslip.run`.
- `BASIC` solo existe en los datos de demostración, por eso se creó la
  categoría `PTS`.
- `compute_sheet` deja la nómina en estado «En espera». Por eso la carga de
  horas se permite en borrador y en espera.
- Confirmar recalcula, salvo con *Confirmar nóminas sin volver a calcular*.
  Si las horas cambiaron, la confirmación se bloquea.
- `_get_contracts` no filtra por compañía, así que el módulo filtra por la
  compañía de la línea.

### 4.5 Etiquetas reales en español (verificadas)

- Menús:
  - *Nómina > Horas de partes > Pendientes de liquidar / Horas bloqueadas /
    Horas liquidadas / Análisis*.
  - *Nómina > Nóminas del empleado*.
  - *Nómina > Procesamientos de nóminas*.
  - *Nómina > Configuración > Estructuras salariales / Reglas salariales /
    Configuración*.
  - *Empleados > Empleados > Contratos*.
  - *Partes de horas > Mis partes de horas > Mis Hojas de Servicios*.
  - *Partes de horas > Para Revisar > Hojas de Servicios para Revisar*.
  - *Ajustes > Usuarios y compañías > Usuarios*.
- Botones de la nómina: *Calcular hoja*, *Confirmar*, *Cancelar nómina*,
  *Cambiar a borrador*, *Factura rectificativa*, *Refrescar datos externos*.
- Botones de la hoja: *Enviar a Revisor*, *Aprobar*, *Rechazar*, *Cambiar a
  borrador*.
- Grupos de nómina: *Oficial* / *Responsable*.
- Botón para añadir líneas en las listas: *Añadir una línea*.

### 4.6 Limitaciones conocidas

- Las nóminas rectificativas no liberan las horas pagadas.
- No hay tarifas con vigencia por fechas ni pluses (fase 2).
- La interfaz no se ha recorrido en el navegador: solo se verificaron las
  vistas por código.

### 4.7 Decisiones pendientes con el usuario

1. **Personal que no cobra por horas.** Hoy toda línea con proyecto entra en la
   liquidación. Los empleados con contrato «Contrato» y tarifa 0, o sin
   contrato, salen *Bloqueados* y llenan *Horas bloqueadas* y los avisos de la
   nómina. Se ve en `pts_es`: el administrador tiene dos partes de 0 h en
   «Interno».
   - Propuesta: un nuevo valor en el contrato, *Sin liquidación por horas*,
     que sea el valor por defecto, y que las líneas de esos contratos queden
     fuera (estado vacío).
   - **Esperando respuesta.**

## 5. `sale_project_single_project`: un proyecto por pedido de venta

Este apartado incorpora el antiguo `sale_project_single_project_CONTEXT.md`
(borrado el 2026-12-02 a petición del usuario; su última versión está en el
commit `899ee85`).

**Requerimiento del cliente.** «Cada vez que usamos varios servicios que
generan proyecto y tarea, se crean tantos proyectos como servicios de alquiler
se seleccionan. ¿Es posible programar que se engloben solo en el proyecto
asociado?» La especificación está en `sale_project_single_project_SPEC.md`
(RF-1 a RF-10, T1 a T12), con prefijo `sps_`.

### 5.1 Estado

| Elemento | Estado |
| --- | --- |
| Código | Hecho. Versión `18.0.1.0.0`, depende de `["sale_project"]`, sin vistas ni ACL (solo un campo técnico en `project.project`) |
| Lint y `grep -ri aza` | Pasan |
| Tests T1–T12 (+T6b) | **13/13 pasan** (2026-12-02), con solo `sale_project` y con `sale_timesheet` + `es_ES` (bases `sps_test` y `sps_test_ts`) |
| Instalación/actualización | `-i` y `-u` sin errores |
| Commits | `567f9b2` (módulo) y `899ee85` (contexto) |

### 5.2 Análisis del código nativo (`sale_project` 18.0)

- `_action_confirm` llama a `order_line._timesheet_service_generation()`.
  `sale.order.line.create()` también la llama para las líneas añadidas a
  pedidos ya confirmados.
- **Causa raíz.** `_timesheet_service_generation` reutiliza proyectos por
  `map_so_project[order]` (productos sin plantilla) y por
  `map_so_project_templates[(order, template)]`. Cada plantilla distinta crea
  su propio proyecto.
  - Tampoco reutiliza un `order.project_id` puesto a mano para las líneas
    `task_in_project`.
- Procesa primero `project_only`/`task_in_project` y después
  `task_global_project`, que son las que rellenan `order.project_id`.
- `_timesheet_create_project()` es el único punto donde se crea un proyecto o
  se copia una plantilla.
- `project.map_tasks()` no sirve para fusionar, porque hace `Command.set`. Se
  replica su patrón: `tasks.with_context(copy_project=True).copy(...)` y
  después mover las subtareas.

### 5.3 Diseño (`models/sale_order_line.py`)

- **Override de `_timesheet_create_project()`.** Si hay un proyecto único del
  pedido (`_sps_get_order_single_project()`), asigna ese proyecto a la línea y
  fusiona la plantilla. Si no, llama a `super()` y registra la plantilla en
  `sps_merged_template_ids`.
- **Override de `_timesheet_service_generation()`.** Llama a `super()` y
  después a `_sps_rename_grouped_projects()` (RF-6).
- **Búsqueda del proyecto único.** Primero una línea hermana con proyecto.
  Después `order.project_id`, si es reutilizable (RF-8: no puede ser el
  proyecto global de una línea `task_global_project`).
  - RF-9: si el proyecto es de otra compañía, deja un mensaje en el chatter y
    se aplica el comportamiento nativo.
- **Fusión de la plantilla** (RF-4, idempotente). Copia las etapas, las tareas
  raíz y sus subtareas. Las enlaza a la línea (`sale_line_id`, `partner_id`) y
  quita los hitos.
- **Renombrado.** Solo si el proyecto lo generó el pedido y agrupa 2 o más
  líneas. El nombre es `"<ref cliente> - <pedido>"`.
- **Decisión §4.4 de la SPEC:** un Many2many `sps_merged_template_ids` con
  `copy=False`.

### 5.4 Resultado de los tests (riesgos revisados)

- T3 y T10 fallaban por un error del propio test: `prod_a | prod_a` es una
  unión de recordsets y elimina el duplicado, así que el pedido tenía una sola
  línea. Ahora `_create_order` acepta una lista. El módulo no cambió.
- T7 (`_action_cancel` existe en 18.0), T2 (`parent_id` de las subtareas), T2/T3
  (sin sufijo «(copy)») y T12 (con `sale_timesheet`) pasan.

### 5.5 Limitaciones

- Las líneas `task_global_project` siguen con el comportamiento nativo.
- No se fusionan hitos.
- Puede quedar alguna cuenta analítica huérfana.
- No hay migración retroactiva.

**¿Cumple el requerimiento?** Sí, si la causa son servicios con plantillas
distintas. Hay que verificarlo en los productos reales: pestaña Ventas, campos
*Crear en pedido* y *Plantilla de proyecto*.

## 6. Manuales de usuario en Word

El usuario los pidió **solo en Word**, sobre la plantilla de manual de la
empresa **`docs/Plantilla.docx`** (antes `Manual_19_EPIs_y_ropa_de_trabajo.docx`,
renombrada el 2026-12-03). Es la plantilla para **todos los manuales
futuros**. Los manuales van **sin número** en la cabecera (decisión del
usuario, 2026-12-03).

- Resultado: `docs/manuales/Manual_Liquidacion_de_horas_en_nomina.docx`
  (18 páginas, 16 figuras) y
  `docs/manuales/Manual_Un_proyecto_por_pedido_de_venta.docx` (10 páginas,
  6 figuras). Los `README.rst` de los módulos apuntan a ellos. No hay manual
  en Markdown con capturas.
- Herramientas en `tools/manuals/` (ver su `README.md`):
  - Capturas: `rebuild.sh` crea la base `pts_manual` (sin datos de ejemplo,
    `es_ES`), carga `seed_manual.py` y ejecuta `shoot.py` (Playwright en
    Docker, `--network host`). Guarda en `docs/manuales/capturas/<módulo>/`.
  - Word: `build_docx.py <plantilla> <módulos>` toma el texto de
    `content/<módulo>.py` y reutiliza el XML de la plantilla (portada,
    cabecera con logo, pie, RUTA, tablas, pies de figura con `SEQ`).
    `word_export.ps1` (PowerShell, por la política de ejecución) abre Word,
    actualiza índice y figuras, guarda y exporta PDF para revisar.
  - Para ver el PDF como imágenes: imagen Docker `poppler` local (Ubuntu +
    poppler-utils, se crea con un Dockerfile de dos líneas).
- Observación de `sale_project_single_project`: si cada plantilla tiene
  etapas propias con el mismo nombre, el proyecto muestra columnas repetidas.
  El manual recomienda compartir etapas; una mejora sería fusionar etapas por
  nombre.

## 7. Próximos pasos

1. Manuales listos para enviar al cliente, sin número de manual (§6).
2. `sale_project_single_project`: prueba manual con un pedido de varios
   servicios con plantillas distintas (en la copia del cliente, §2, con sus
   productos reales).
3. `payroll_timesheet`: resolver la decisión §4.7. Ya está instalado en la
   copia del cliente (§2); falta configurarla con el usuario (estructura,
   contratos, tarifas, modo de aprobación) y liquidar sus partes reales.
4. Informar en OCA/payroll de que las líneas de nómina pierden el idioma
   (§4.1).
5. Revisar si los módulos que ya existían (§3) cumplen las reglas de §1. Ya
   tienen `author: andressmmc`, pero `grep -ril "aza|aguaflash|trasteros"`
   encuentra nombres del cliente en `forcemail_sender` (2 ficheros).
   `street_directory` (§8) y `sale_brochure` (§9) ya están limpios y
   `stock_return_origin_location` lo estaba. Pendiente de que el usuario
   decida si se limpia `forcemail_sender`.
6. Antes de desplegar en producción, resolver los duplicados de §8.

## 8. Producción: módulos duplicados y `street_directory`

`database/extra-addons` es la copia de los addons de producción. Hallazgos
(2026-12-02):

- `extra-addons/event-management-addons` es un **clon de este repo** (GitHub
  `phyllobit-tech/event-management-addons`), en el commit `5ab6c49`. Desplegar
  es `git push` aquí y `git pull` allí. En la copia local ese clon **no** está
  en el `addons_path` (se usa `/mnt/dev-addons`).
- Hay **cuatro módulos duplicados** en producción: sueltos en `extra-addons/`
  y dentro del clon: `forcemail_sender`, `sale_brochure`,
  `stock_return_origin_location` (iguales) y `street_directory` (distinto).
  Odoo carga el primero que encuentra en el `addons_path`, sin avisar. Falta
  ver el `addons_path` de producción y dejar una sola copia de cada uno.
- `payroll`, `hr_timesheet_sheet` tienen en producción la misma versión que
  en `oca/`. Falta `web_widget_x2many_2d_matrix` (OCA/web 18.0).
- `street_directory` (sin instalar en la copia del cliente):
  - La copia suelta tenía la ruta JSON `/shop/get_streets_by_city`, que usa el
    JS del checkout. La del clon y del repo la cambiaba por una herencia de
    `_checkout_form_save`, que **no existe en Odoo 18** (ahora
    `shop_address_submit`): el desplegable de calles fallaba y el checkout no
    se podía completar.
  - 18.0.3.1.0 (repo): recupera la ruta; permite `x_city_id`, `x_calle_id`,
    `x_street_number` en formularios web (`formbuilder_whitelist`, si no Odoo
    18 los descarta en `_parse_form_data`); valida en
    `_validate_address_values` que la ciudad y la calle existen y que la calle
    es de esa ciudad (el contacto se crea con `sudo`); quita los nombres de
    cliente de las etiquetas («Ciudad operativa», «Logística de entrega»);
    README, `i18n/es.po` y 6 tests (ruta + checkout con `MockRequest`).
  - No se renombran modelos ni campos técnicos (`af.city`, `x_*`): podría haber
    datos en otra base de producción.
  - Al desplegar, sustituir también la copia suelta por esta versión.

### 8.1 Repo como única fuente de addons propios (2026-12-02)

- El usuario mueve al repo los módulos que estaban sueltos en `extra-addons`
  y clonará el repo en el servidor (ya añadió su ruta al `odoo.conf` de
  producción). Al desplegar, **borrar las copias sueltas** de `extra-addons`
  que ya están en el repo (`cr_stripe_payment_recurring`, `forcemail_sender`,
  `sale_brochure`, `stock_return_origin_location`, `street_directory`) y el
  clon antiguo `extra-addons/event-management-addons`, para no tener
  duplicados.
- `stock_picking_section_note` **no** va en este repo (decisión del usuario):
  sigue en su propio repo.
- Por decisión del usuario, `cr_stripe_payment_recurring` conserva los
  nombres de cliente de su changelog y de un comentario.
- Tests de `cr_stripe_payment_recurring` en una base limpia (`generic_coa`,
  USD): 3 de 26 fallan, por el test o por el entorno de test, no por el
  comportamiento en producción:
  - `test_cron_sync`: el cron hace `cr.commit()` salvo si
    `registry.in_test_mode()`, que en `TransactionCase` es falso. La
    comprobación habitual es `getattr(threading.current_thread(), "testing",
    False)`.
  - `test_start_today_charges_total_with_taxes_n_times`: da por hecho que la
    moneda es EUR.
  - `test_branch_customer_is_paid_in_the_branch`: la sucursal creada en el
    test no puede crear la factura («Any journal item on a receivable account
    must have a due date…»). Falta ver si es la configuración del test o un
    fallo real.
- `tools/check_addons.py`: revisión de solo lectura de los addons dentro del
  contenedor (rutas, duplicados, manifests, Python y XML, dependencias de los
  módulos instalados, versiones código/base). En la copia del cliente
  encontró `payment_redsys` duplicado (suelto y dentro de `l10n-spain`).
- **Revisión del servidor de pruebas (2026-12-02, Odoo parado; no es producción):** stack de
  Portainer (`aza-odoo-web-1` con `odoo:18.0`, `aza-odoo-db-1` con
  `postgres:15`, red `aza-odoo_default`; sin compose en disco, se usa
  `docker run --volumes-from`, ver la cabecera de `tools/check_addons.py`).
  El repo está clonado en `/odoo/extra-addons/event-management-addons` y en
  el `addons_path`. Resultado: 218 módulos instalados, ninguno sin código ni
  en estado pendiente; en producción **no** están instalados `payroll`,
  `hr_timesheet_sheet` ni `payroll_timesheet` (la instalación a medias de la
  copia ya no existe allí), y su código tampoco está en el servidor. Único
  problema: `payment_redsys` duplicado (suelto 18.0.1.0.1, el instalado y el
  que se usa, y en `l10n-spain` 18.0.1.0.2): se deja para otro momento. Los 4
  `stock_picking_section_note*` siguen con `-u` pendiente (ya era así).
- **Servidor de pruebas** `https://pruebas.azaanimaciones.com` (2026-12-03):
  copia neutralizada de producción en **otro servidor** (es el VPS
  `debian13-odoo-aza` de la revisión anterior); la base también se llama
  `aza-animaciones`. Ahí prueba el usuario con los manuales. Estado:
  contenedor `aza-test-web-1`, addons en `/aza-test/extra-addons`. El
  2026-12-03 se copió `web_widget_x2many_2d_matrix` (OCA/web 18.0, 2.1.0) y
  se terminó la instalación: `payroll_timesheet` 18.0.1.1.1,
  `hr_timesheet_sheet`, el widget, `payroll` y `sale_project_single_project`
  instalados, sin operaciones pendientes; menús y regla en español. Para el
  manual de nómina falta configuración: 0 puestos (roles), 0 hojas de horas,
  151 líneas de parte, 6 de 8 empleados con usuario.
  El 2026-12-03 se creó (a petición del usuario) la estructura salarial
  vacía «Trabajadores por horas» (código HORAS, AZA ANIMACIONES SL., id 1);
  el usuario añade `PTS_PAY`, contratos y tarifas siguiendo el manual.
  2026-12-11: hay 2 nóminas en espera (SLIP/001 Bruno Hita, SLIP/002 Kevin
  Arteaga, 01–31/12) con líneas bloqueadas porque sus contratos están en
  *Nuevo*; SLIP/002 no tiene contrato ni estructura. El usuario subió
  `payroll_timesheet` 18.0.1.2.0 a pruebas y se probó (2026-12-11): motivo
  nuevo en español; contratos de Bruno (id 4) y Kevin (id 5) pasados a *En
  curso*; SLIP/001 y SLIP/002 canceladas; SLIP/003 (Bruno, 18 h, 252 €) y
  SLIP/004 (Kevin, 22 h, 242 €) creadas, con horas cargadas y calculadas,
  **en espera, sin confirmar** (las revisa el usuario).
  Etapas de las plantillas: 5 comparten «TAREAS/COMPLETADO» (ids 82/83);
  «MÁQUINAS DE PERIÓDICOS» usa «Tarea» (97), «PLANTILLA TORO MECÁNICO» usa
  «Tarea» (96) y «Photocal 360» usa «Tareas» (98).

### 8.2 Etapas de las plantillas de proyecto unificadas (2026-12-03)

Hecho **solo en el servidor de pruebas**, a petición del usuario, para que el
proyecto de un pedido con servicios de varias plantillas no muestre columnas
repetidas (ver la limitación de `sale_project_single_project`, §5 y §6).

- Antes: «ALQUILER HINCHABLES», «ALQUILER FOTOMATÓN DE PIE», «ALQUILER
  REALIDAD VIRTUAL», «ALQUILER JAIMAS 3X3» y «ALQUILER TALLERES» compartían
  las etapas «TAREAS» (id 82) y «COMPLETADO» (id 83); «PLANTILLA TORO
  MECÁNICO» (proyecto 44) tenía «Tarea» (96), «MÁQUINAS DE PERIÓDICOS» (45)
  «Tarea» (97) y «Photocal 360» (46) «Tareas» (98).
- Cambio en cada una de esas tres plantillas: se añadieron «TAREAS» y
  «COMPLETADO», todas sus tareas y subtareas (7, 10 y 6) pasaron a «TAREAS»
  y se quitó su etapa propia de la plantilla.
- Las etapas 96, 97 y 98 **no se borraron**: siguen en 1, 2 y 4 proyectos ya
  creados, que no cambian. Solo afecta a los proyectos nuevos.
- **Para repetirlo en producción** (los ids pueden ser otros): *Proyecto ›
  Configuración › Proyectos*, abrir la plantilla, en su tablero de tareas
  añadir las columnas «TAREAS» y «COMPLETADO» existentes, arrastrar las
  tareas a «TAREAS» y quitar (no borrar) la columna propia; o por RPC:
  `project.project.write({'type_ids': [(4, TAREAS), (4, COMPLETADO)]})`,
  `project.task.write({'stage_id': TAREAS})` sobre las tareas de la plantilla
  y `project.project.write({'type_ids': [(3, etapa_propia)]})`.
- Regla para plantillas nuevas: usar siempre «TAREAS» y «COMPLETADO».
- En pruebas, el administrador ya es Responsable de nómina (13 usuarios con
  ese permiso). No hay puestos de trabajo: el usuario debe crearlos para las
  tarifas por rol (apartado 7 del manual). Sin
  estructuras salariales y con 1 contrato en vigor para 8 empleados. Las
  plantillas de proyecto no comparten etapas («TAREAS/COMPLETADO», «Tarea»,
  «Tareas»): el proyecto de un pedido mixto tendrá columnas repetidas.

## 9. `sale_brochure`: presentación comercial (2026-12-23)

Versión 18.0.1.1.1. 15 tests en verde con y sin `website_sale`; `-u` desde
18.0.1.0.0 probado con datos. Uso en `sale_brochure/README.rst`.

- **Errores corregidos:** el envío de varios pedidos desde la lista fallaba
  («Expected singleton»); el PDF fallaba sin `website_sale`; al reenviar se
  sobrescribía el documento ya enviado; la presentación se perdía al cambiar
  la plantilla de correo (`generate_email` no existe en Odoo 18); no había
  aislamiento entre compañías.
- **Diseño:** `mail.template._generate_template_attachments` añade el PDF solo
  si el contexto lleva `sale_brochure_attach`, que pone
  `action_quotation_send`. Así los correos automáticos no lo incluyen. Si el
  PDF falla, `UserError`: el correo no sale sin que el usuario lo sepa.
- **Decisiones:** galería de `website_sale` opcional (sin dependencia);
  plantilla sin compañía = común a todas; los comerciales solo leen las
  plantillas, las gestionan los responsables de ventas.
- **Maquetación:** el PDF ocupaba el 80 % de la hoja (`disable_shrinking`;
  desde 18.0.1.1.1 también `header_spacing` a 0, sin configurarlo a mano) y
  al imprimir varios pedidos se superponían. Para probar el PDF hace falta un
  servidor Odoo activo (`report.url`); si no, wkhtmltopdf no carga el CSS.
- **Guía rápida** (2 páginas, plantilla de Phyllobit, sin portada ni índice):
  `docs/manuales/Guia_rapida_Presentacion_comercial.docx`. Se genera con
  `build_docx.py` y `"quick_guide": True` (ver `tools/manuals/README.md`).
- El 2026-12-23 el servidor de pruebas seguía con `sale_brochure` 18.0.1.0.0
  y sus vistas antiguas: falta desplegar y hacer `-u sale_brochure`.
- **Pendiente:** revisar en el servidor de pruebas las plantillas reales: los
  fondos ahora llegan al borde de la hoja y todo sale un 25 % más grande.
- En `oca/` del equipo local solo está `web`: faltan `payroll` y `timesheet`,
  necesarios para los tests de `payroll_timesheet`. Además, sin esas carpetas
  el Odoo del puerto 8069 da error 500 en `/web/static` (iconos y algunas
  pantallas): hay que clonarlas o quitarlas del `addons_path`.
