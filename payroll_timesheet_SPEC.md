# Especificación técnica: `aza_payroll_timesheet`

> Documento de encargo para Claude Code. Desarrollar un módulo Odoo 18 Community que liquide las horas de los partes de horas en las nóminas del módulo OCA `payroll`, con tarifa por proyecto/rol o por contrato y control de horas pendientes.

---

## 1. Contexto

- **Cliente:** grupo AZA, multi-compañía: AZA Animaciones, Aguaflash y TRASTEROS URBANOS C.B.
- **Plataforma:** Odoo 18 Community en Docker (Ubuntu 24.04 LTS), PostgreSQL 16, Python 3.10+.
- **Problema:** los trabajadores eventuales (monitores, montadores, coordinadores…) imputan horas en tareas de proyecto (`hr_timesheet`). Hay que liquidar esas horas en nóminas periódicas (`payroll` de OCA). Las horas que no se liquiden en un periodo deben quedar **pendientes** y entrar en una nómina posterior.
- **Alcance legal:** el módulo OCA `payroll` no calcula IRPF, Seguridad Social ni comunicaciones a Sistema RED/SILTRA. Este módulo produce una **pre-nómina / liquidación interna** (horas y bruto por trabajador). La gestoría emite la nómina oficial.

## 2. Decisiones funcionales ya tomadas

1. **Origen de la tarifa bruta por hora:**
   - Empleados con tarifa de **contrato** → tarifa del contrato.
   - Eventuales de **proyecto/evento** → tarifa del proyecto, que **varía según el rol** (puesto) dentro del evento.
2. La tarifa se **congela en cada línea de parte** cuando se aprueba. Los cambios posteriores de tarifa no afectan a horas ya aprobadas, estén pendientes o pagadas.
3. Solo se liquidan horas de **hojas de horas aprobadas** (`hr_timesheet_sheet`, estado `done`).
4. Una línea se paga **una sola vez**. Al confirmar la nómina queda vinculada a ella. Si la nómina se cancela, la línea vuelve a estar pendiente.
5. Se puede hacer **liquidación parcial**: antes de confirmar la nómina, el usuario puede quitar líneas, y esas líneas siguen pendientes.
6. **Multi-compañía estricta:** una nómina solo recoge líneas de su misma compañía.

## 3. Dependencias

| Módulo | Origen | Repositorio / rama |
|---|---|---|
| `payroll` | OCA | `OCA/payroll` rama `18.0` |
| `hr_timesheet_sheet` | OCA | `OCA/timesheet` rama `18.0` |
| `hr_timesheet` | Nativo | — |
| `project` | Nativo | — |
| `hr_contract` | Nativo | — |

```python
# __manifest__.py (orientativo)
{
    "name": "AZA - Liquidación de partes de horas en nómina",
    "version": "18.0.1.0.0",
    "category": "Payroll",
    "license": "LGPL-3",
    "author": "AZA",
    "depends": ["payroll", "hr_timesheet", "hr_timesheet_sheet", "project", "hr_contract"],
    "data": [
        "security/ir.model.access.csv",
        "security/security.xml",
        "data/payroll_data.xml",
        "views/hr_contract_views.xml",
        "views/project_views.xml",
        "views/account_analytic_line_views.xml",
        "views/hr_payslip_views.xml",
        "views/menus.xml",
    ],
    "installable": True,
}
```

> ⚠️ **Antes de programar**, revisar el código fuente instalado de `payroll` 18.0. Hay que confirmar los nombres reales de los métodos y campos de `hr.payslip`: `compute_sheet`, `action_payslip_done`, `action_payslip_cancel`, `get_inputs`, `get_worked_day_lines`, `input_line_ids`, `worked_days_line_ids`, `struct_id`, `contract_id`. Si son distintos, adaptar sin cambiar el comportamiento descrito.

## 4. Modelo de datos

### 4.1 `hr.contract` (herencia)

| Campo | Tipo | Notas |
|---|---|---|
| `aza_rate_source` | Selection `[('contract','Contrato'),('project','Proyecto/Evento')]` | Obligatorio, por defecto `contract` |
| `aza_hourly_wage` | Monetary | Tarifa bruta por hora. Visible y obligatorio solo si `aza_rate_source == 'contract'` |

Vista: nueva sección "Liquidación por horas (AZA)" en el formulario del contrato.

### 4.2 `project.project` (herencia)

| Campo | Tipo | Notas |
|---|---|---|
| `aza_default_hourly_rate` | Monetary | Tarifa general del evento (respaldo si no hay tarifa para el rol) |
| `aza_rate_ids` | One2many → `aza.project.rate` | Tarifas por rol |

Vista: pestaña "Tarifas de personal" en el formulario del proyecto, con una lista editable.

### 4.3 `aza.project.rate` (nuevo)

| Campo | Tipo | Notas |
|---|---|---|
| `project_id` | Many2one `project.project` | Obligatorio, `ondelete='cascade'` |
| `job_id` | Many2one `hr.job` | Obligatorio (rol: Monitor, Coordinador, Montador…) |
| `hourly_rate` | Monetary | Obligatorio, > 0 |
| `company_id` | related `project_id.company_id`, store | |
| `currency_id` | related `company_id.currency_id` | |

Restricción SQL: `unique(project_id, job_id)`.

### 4.4 `account.analytic.line` (herencia; solo líneas de parte con `project_id` y `employee_id`)

| Campo | Tipo | Notas |
|---|---|---|
| `aza_job_id` | Many2one `hr.job` | Rol con el que trabajó. Por defecto `employee_id.job_id`; editable mientras la línea no esté congelada |
| `aza_pay_rate` | Monetary, readonly | Tarifa congelada |
| `aza_pay_amount` | Monetary, readonly | `unit_amount × aza_pay_rate`, congelado |
| `aza_rate_origin` | Selection `[('contract','Contrato'),('project_job','Proyecto + rol'),('project_default','Proyecto (general)')]`, readonly | Trazabilidad del origen de la tarifa |
| `aza_payslip_id` | Many2one `hr.payslip`, readonly, index | Nómina confirmada que pagó la línea |
| `aza_payroll_state` | Selection computada y almacenada | Ver 4.5 |
| `aza_block_reason` | Char, readonly | Motivo del bloqueo (texto para el usuario) |

### 4.5 Estados de liquidación (`aza_payroll_state`)

| Estado | Condición |
|---|---|
| `not_approved` | Hoja de horas no aprobada |
| `blocked` | Hoja aprobada, pero no se pudo resolver la tarifa (ver 5.1) |
| `pending` | Hoja aprobada, tarifa congelada y `aza_payslip_id` vacío |
| `paid` | `aza_payslip_id` asignado |

### 4.6 `hr.payslip` (herencia)

| Campo | Tipo | Notas |
|---|---|---|
| `aza_timesheet_line_ids` | Many2many `account.analytic.line` (tabla propia) | Líneas seleccionadas para esta nómina mientras está en borrador |
| `aza_timesheet_hours` | Float, computado | Suma de `unit_amount` de las líneas seleccionadas |
| `aza_timesheet_amount` | Monetary, computado | Suma de `aza_pay_amount` |

## 5. Lógica de negocio

### 5.1 Resolución de la tarifa (por línea)

Contrato vigente = `employee_id._get_contracts(line.date, line.date)` filtrado por la compañía de la línea, el primero.

```
si no hay contrato vigente               → blocked: "Sin contrato vigente en la fecha"
si contrato.aza_rate_source == 'contract':
    si aza_hourly_wage <= 0              → blocked: "El contrato no tiene tarifa por hora"
    tarifa = aza_hourly_wage, origen = 'contract'
si contrato.aza_rate_source == 'project':
    rol = line.aza_job_id or employee.job_id
    buscar aza.project.rate(project_id = line.project_id, job_id = rol)
    si existe                            → tarifa = hourly_rate, origen = 'project_job'
    si no, y project.aza_default_hourly_rate > 0
                                         → tarifa = default, origen = 'project_default'
    si no                                → blocked: "El proyecto X no tiene tarifa para el rol Y"
```

Implementar como método `_aza_resolve_pay_rate()` que devuelva `(rate, origin, block_reason)`, **sin lanzar excepciones**. Así un error en una línea no bloquea la aprobación de toda la hoja.

### 5.2 Congelación de la tarifa

- **Cuándo:** al aprobar la hoja de horas. Heredar el método de aprobación de `hr_timesheet_sheet` (verificar el nombre en 18.0; probablemente `action_timesheet_done`) y, después de `super()`, llamar `line_ids._aza_freeze_pay_rate()`.
- `_aza_freeze_pay_rate()`: por cada línea sin `aza_payslip_id`, resuelve la tarifa y escribe `aza_pay_rate`, `aza_pay_amount`, `aza_rate_origin` y `aza_block_reason`.
- **Reabrir la hoja** (vuelta a borrador o `action_timesheet_draft`): limpiar los campos congelados de las líneas **no pagadas**. Si alguna línea de la hoja ya está pagada, **impedir** la reapertura con un `UserError`.
- **Acción manual** "Recalcular tarifa" (botón en lista y formulario de líneas, solo para el grupo responsable de nómina): vuelve a congelar líneas `blocked` o `pending`. Sirve para corregir las bloqueadas después de añadir la tarifa que faltaba.

### 5.3 Protección de líneas

Sobrescribir `write` y `unlink` en `account.analytic.line`:
- Si la línea tiene `aza_payslip_id` → prohibido modificar `unit_amount`, `date`, `employee_id`, `project_id`, `task_id`, `aza_job_id` y prohibido borrar.
- Si la línea tiene tarifa congelada y no está pagada → mismas restricciones salvo que el contexto traiga `aza_allow_refreeze=True` (uso interno de 5.2).

### 5.4 Carga de horas en la nómina

Botón **"Cargar horas pendientes"** en el payslip (solo en estado borrador):

```
dominio:
  employee_id      = payslip.employee_id
  company_id       = payslip.company_id
  project_id       != False
  aza_payroll_state = 'pending'
  date             <= payslip.date_to        # SIN límite inferior → arrastra pendientes antiguos
  id not in líneas ya seleccionadas en OTRA nómina en borrador del mismo empleado
```

- Escribe el resultado en `aza_timesheet_line_ids` (reemplaza la selección).
- El usuario puede quitar líneas desde la pestaña "Horas de partes" para liquidar solo una parte.
- Las líneas `blocked` del empleado con fecha ≤ `date_to` se muestran **como aviso** (banner o lista de solo lectura) para que el usuario sepa que hay horas sin poder liquidar.

### 5.5 Integración con el cálculo de la nómina

Al ejecutar `compute_sheet` (o el hook equivalente de OCA 18.0):

1. Generar o actualizar una línea de **días trabajados**:
   - `code = 'AZA_TS'`, `name = 'Horas de partes liquidadas'`
   - `number_of_hours = aza_timesheet_hours`
   - `number_of_days = número de fechas distintas en las líneas`
2. Generar o actualizar una **entrada** (`hr.payslip.input`):
   - `code = 'AZA_TS_PAY'`, `name = 'Importe horas de partes'`
   - `amount = aza_timesheet_amount`
3. No duplicar líneas si se recalcula varias veces.

### 5.6 Regla salarial (datos XML, `noupdate="1"`)

- Categoría: usar la categoría `BASIC` existente si `payroll` la trae; si no, crear `AZA_TS`.
- Regla `AZA_TS_PAY`:
  - `condition_select = 'python'`, `condition_python = "result = bool(inputs.AZA_TS_PAY and inputs.AZA_TS_PAY.amount)"`
  - `amount_select = 'code'`, `amount_python_compute = "result = inputs.AZA_TS_PAY.amount"`
- **No** asignarla automáticamente a ninguna estructura. Documentar en el README que hay que añadirla a la estructura salarial de los eventuales y de los contratos por horas.

> Verificar en el código de `payroll` 18.0 cómo se accede a `inputs` y `worked_days` desde las reglas (objeto con atributos por código). Ajustar la sintaxis si cambia.

### 5.7 Confirmación y cancelación

- **`action_payslip_done`** (heredar, antes de `super()`):
  - Comprobar que ninguna línea de `aza_timesheet_line_ids` tiene ya `aza_payslip_id` (protección contra dos nóminas en borrador con la misma línea). Si alguna lo tiene → `UserError` con la lista.
  - Comprobar que todas siguen en estado `pending`.
  - Después de `super()`: `aza_timesheet_line_ids.write({'aza_payslip_id': payslip.id})` con el contexto de 5.3.
- **`action_payslip_cancel`** (y volver a borrador, si existe): liberar `aza_payslip_id = False` en las líneas pagadas por esa nómina. Conservan su tarifa congelada y vuelven a `pending`.
- **Lotes** (`hr.payslip.run`): la generación por lote debe ejecutar automáticamente la carga de horas pendientes (5.4) en cada nómina creada.

## 6. Vistas y menús

| Elemento | Detalle |
|---|---|
| Contrato | Sección "Liquidación por horas (AZA)" con `aza_rate_source` y `aza_hourly_wage` (este último con `invisible` según la selección) |
| Proyecto | Pestaña "Tarifas de personal": `aza_default_hourly_rate` + lista editable de `aza_rate_ids` |
| Línea de parte (lista) | Columnas opcionales: `aza_job_id`, `aza_pay_rate`, `aza_pay_amount`, `aza_payroll_state` (badge con colores), `aza_payslip_id` |
| Payslip | Pestaña "Horas de partes": botón "Cargar horas pendientes", lista de `aza_timesheet_line_ids` (fecha, proyecto, tarea, rol, horas, tarifa, importe), totales y aviso de bloqueadas |
| Menú | Nómina > Horas de partes > **Pendientes de liquidar** (filtro por defecto `pending`, agrupado por empleado), **Bloqueadas** y **Liquidadas** |
| Filtros de búsqueda | Por estado de liquidación, empleado, proyecto, rol, compañía, nómina |
| Informe | Vista pivot: empleado × proyecto con horas e importe, filtrable por estado |

## 7. Seguridad

- Reutilizar los grupos de `payroll` (`payroll.group_payroll_user` / `payroll.group_payroll_manager`; verificar los XML IDs).
- `aza.project.rate`: lectura para usuarios de proyecto; escritura solo para el responsable de nómina.
- Campos `aza_pay_*`, `aza_payslip_id` y `aza_payroll_state`: solo visibles para grupos de nómina (`groups=` en vistas).
- Un empleado que imputa horas **no debe ver** tarifas ni importes.
- Reglas de registro multi-compañía en `aza.project.rate` (`company_id in company_ids`).

## 8. Tests (obligatorios, `tests/`)

Usar `TransactionCase` y crear dos compañías, empleados, contratos, proyectos, roles y hojas de horas.

1. Contrato con tarifa de contrato → la línea se congela con la tarifa del contrato.
2. Contrato con tarifa de proyecto + rol con tarifa → origen `project_job`.
3. Contrato con tarifa de proyecto, rol sin tarifa, proyecto con tarifa general → origen `project_default`.
4. Sin tarifa resoluble → `blocked` con motivo, y la aprobación de la hoja no falla.
5. Cambiar la tarifa del proyecto después de aprobar → la línea conserva la tarifa antigua.
6. Cargar pendientes incluye líneas de periodos anteriores no pagadas.
7. Liquidación parcial: quitar una línea → tras confirmar, esa línea sigue `pending`.
8. Confirmar la nómina → líneas `paid` y no editables ni borrables.
9. Cancelar la nómina → líneas vuelven a `pending` con la misma tarifa.
10. Dos nóminas en borrador con la misma línea → la segunda confirmación falla.
11. Multi-compañía: una línea de la compañía B no entra en la nómina de la compañía A.
12. Reabrir una hoja con líneas pagadas → `UserError`.
13. El importe de la regla `AZA_TS_PAY` en la nómina = suma de `aza_pay_amount`.

## 9. Estructura de archivos esperada

```
aza_payroll_timesheet/
├── __init__.py
├── __manifest__.py
├── README.md                      # configuración, uso, limitaciones legales
├── data/
│   └── payroll_data.xml           # categoría + regla AZA_TS_PAY
├── models/
│   ├── __init__.py
│   ├── hr_contract.py
│   ├── project_project.py
│   ├── aza_project_rate.py
│   ├── account_analytic_line.py
│   ├── hr_timesheet_sheet.py
│   ├── hr_payslip.py
│   └── hr_payslip_run.py
├── security/
│   ├── ir.model.access.csv
│   └── security.xml
├── views/
│   ├── hr_contract_views.xml
│   ├── project_views.xml
│   ├── account_analytic_line_views.xml
│   ├── hr_payslip_views.xml
│   └── menus.xml
├── i18n/
│   └── es.po
└── tests/
    ├── __init__.py
    └── test_payroll_timesheet.py
```

## 10. Criterios de calidad

- Solo herencia (`_inherit`, XPath). No modificar módulos de terceros.
- Código con `pre-commit` de OCA (ruff/pylint-odoo) sin errores.
- Textos de usuario en español y traducibles (`_()` / `env._()` en 18.0), con `es.po` generado.
- Nada de SQL directo salvo índices. Usar ORM y operaciones por lotes (`write` sobre recordsets, no en bucles con una llamada por registro).
- Instalable en una base limpia y en la base de AZA sin romper datos existentes. Los campos nuevos de líneas antiguas quedan en `not_approved` / `pending` según su hoja: incluir un `post_init_hook` que congele la tarifa de las líneas de hojas ya aprobadas, **solo si el usuario lo activa** (dejarlo documentado; no ejecutarlo por defecto).

## 11. Fuera de alcance (fase 2)

- Exportación mensual CSV/Excel para la gestoría (empleado, DNI, horas, bruto por proyecto).
- Tarifas con vigencia por fechas (por ahora la tarifa congelada en la aprobación cubre los cambios).
- Pluses (nocturnidad, festivos, kilometraje): se tratarán como entradas o reglas adicionales.

## 12. Entregables

1. Módulo completo según la sección 9.
2. Tests en verde: `odoo -d test_db -i aza_payroll_timesheet --test-enable --stop-after-init`.
3. `README.md` con: configuración de contratos, tarifas de proyecto y rol, añadir la regla a la estructura salarial, flujo de uso y limitaciones legales.
4. Resumen de las adaptaciones hechas tras revisar el código real de `payroll` 18.0 y `hr_timesheet_sheet` 18.0 (sección 3).
