# Demo data for the user manuals of payroll_timesheet and
# sale_project_single_project. Generic names only. Leaves every flow in the state
# the screenshots need. Run on a new database (see README.md in this folder).
from datetime import date

env = env(  # noqa: F821 (provided by odoo shell)
    context=dict(env.context, tracking_disable=True, lang="es_ES")
)
company = env.ref("base.main_company")
eur = env.ref("base.EUR")
eur.active = True
# The default pricelist keeps the currency of the company at install time.
env["product.pricelist"].search([]).write({"currency_id": eur.id})
company.write(
    {
        "name": "Empresa Demo",
        "currency_id": eur.id,
        "country_id": env.ref("base.es").id,
        "pts_require_sheet_approval": True,
    }
)
admin = env.ref("base.user_admin")
admin.write(
    {
        "name": "Responsable de nómina",
        "lang": "es_ES",
        "tz": "Europe/Madrid",
        "groups_id": [
            (4, env.ref("payroll.group_payroll_manager").id),
            (4, env.ref("hr.group_hr_manager").id),
            (4, env.ref("hr_contract.group_hr_contract_manager").id),
            (4, env.ref("hr_timesheet.group_timesheet_manager").id),
            (4, env.ref("project.group_project_manager").id),
            (4, env.ref("sales_team.group_sale_manager").id),
        ],
    }
)
if not admin.employee_ids:
    env["hr.employee"].create({"name": "Responsable de nómina", "user_id": admin.id})
# Sample timesheet lines that some installs create for the administrator.
env["account.analytic.line"].search(
    [("employee_id", "in", admin.employee_ids.ids)]
).unlink()

# ---------------------------------------------------------------- payroll
rule = env.ref("payroll_timesheet.salary_rule_timesheet_pay")
structure = env["hr.payroll.structure"].create(
    {
        "name": "Eventuales por horas",
        "code": "EVENT",
        "company_id": company.id,
        "rule_ids": [(6, 0, rule.ids)],
    }
)
Job = env["hr.job"]
monitor = Job.create({"name": "Monitor"})
coordinador = Job.create({"name": "Coordinador"})
montador = Job.create({"name": "Montador"})

worker_groups = [
    env.ref("base.group_user").id,
    env.ref("hr_timesheet.group_hr_timesheet_user").id,
]


def worker(name, login, job):
    user = env["res.users"].create(
        {
            "name": name,
            "login": login,
            "lang": "es_ES",
            "tz": "Europe/Madrid",
            "groups_id": [(6, 0, worker_groups)],
        }
    )
    return env["hr.employee"].create(
        {"name": name, "job_id": job.id, "user_id": user.id}
    )


ana = worker("Ana Eventual", "ana", monitor)
luis = worker("Luis Monitor", "luis", monitor)
marta = worker("Marta Coordinadora", "marta", coordinador)

contracts = {}
for emp, source, wage in [
    (ana, "contract", 10.0),
    (luis, "project", 0.0),
    (marta, "project", 0.0),
]:
    contracts[emp] = env["hr.contract"].create(
        {
            "name": f"Contrato {emp.name}",
            "employee_id": emp.id,
            "date_start": date(2026, 1, 1),
            "wage": 0.0,
            "state": "open",
            "struct_id": structure.id,
            "pts_rate_source": source,
            "pts_hourly_wage": wage,
        }
    )

Project = env["project.project"]
fiesta = Project.create(
    {
        "name": "Evento Fiesta Fin de Año",
        "allow_timesheets": True,
        "pts_default_hourly_rate": 9.0,
        "pts_rate_ids": [
            (0, 0, {"job_id": monitor.id, "hourly_rate": 12.0}),
            (0, 0, {"job_id": coordinador.id, "hourly_rate": 15.0}),
        ],
    }
)
feria = Project.create({"name": "Montaje Feria Demo", "allow_timesheets": True})
task_fiesta = env["project.task"].create(
    {"name": "Montaje y animación", "project_id": fiesta.id}
)
task_feria = env["project.task"].create(
    {"name": "Montaje del stand", "project_id": feria.id}
)

Sheet = env["hr_timesheet.sheet"].with_user(admin)
Line = env["account.analytic.line"]


def sheet_with_lines(emp, start, end, lines, submit=True, approve=True):
    sheet = Sheet.create({"employee_id": emp.id, "date_start": start, "date_end": end})
    for project, task, day, hours, desc, job in lines:
        vals = {
            "name": desc,
            "project_id": project.id,
            "task_id": task.id,
            "employee_id": emp.id,
            "date": day,
            "unit_amount": hours,
        }
        if job:
            vals["pts_job_id"] = job.id
        Line.create(vals)
    if submit:
        sheet.action_timesheet_confirm()
    if approve:
        sheet.action_timesheet_done()
    return sheet


sheet_with_lines(
    ana,
    date(2026, 11, 2),
    date(2026, 11, 8),
    [
        (fiesta, task_fiesta, date(2026, 11, 6), 5.0, "Ensayo de animación", None),
        (fiesta, task_fiesta, date(2026, 11, 7), 4.0, "Animación infantil", None),
    ],
)
sheet_with_lines(
    luis,
    date(2026, 11, 9),
    date(2026, 11, 15),
    [
        (feria, task_feria, date(2026, 11, 10), 4.0, "Montaje del stand", None),
        (fiesta, task_fiesta, date(2026, 11, 13), 5.0, "Montaje de decorado", None),
        (fiesta, task_fiesta, date(2026, 11, 14), 6.0, "Animación de la fiesta", None),
    ],
)
sheet_with_lines(
    marta,
    date(2026, 11, 16),
    date(2026, 11, 22),
    [
        (fiesta, task_fiesta, date(2026, 11, 20), 6.0, "Coordinación del evento", None),
        (fiesta, task_fiesta, date(2026, 11, 21), 2.0, "Desmontaje", montador),
    ],
    approve=False,
)

Payslip = env["hr.payslip"].with_user(admin)


def payslip(emp, name):
    contract = contracts[emp]
    return Payslip.create(
        {
            "name": name,
            "employee_id": emp.id,
            "contract_id": contract.id,
            "struct_id": contract.struct_id.id,
            "company_id": company.id,
            "date_from": date(2026, 11, 1),
            "date_to": date(2026, 11, 30),
        }
    )


slip_ana = payslip(ana, "Nómina de Ana Eventual - noviembre 2026")
slip_ana.action_pts_load_pending_hours()
slip_ana.compute_sheet()
slip_ana.action_payslip_done()

slip_luis = payslip(luis, "Nómina de Luis Monitor - noviembre 2026")

env["hr.payslip.run"].with_user(admin).create(
    {
        "name": "Nóminas de noviembre 2026",
        "date_start": date(2026, 11, 1),
        "date_end": date(2026, 11, 30),
    }
)

# ------------------------------------------------------------------- sales
stages_by_name = {}


def stage(name):
    # Stages are shared between projects, as usual in Odoo.
    if name not in stages_by_name:
        stages_by_name[name] = env["project.task.type"].create(
            {"name": name, "sequence": len(stages_by_name)}
        )
    return stages_by_name[name]


def template(name, stages, tasks):
    project = Project.create(
        {"name": name, "type_ids": [(6, 0, [stage(s).id for s in stages])]}
    )
    for task_name, subtasks in tasks:
        env["project.task"].create(
            {
                "name": task_name,
                "project_id": project.id,
                "child_ids": [
                    (0, 0, {"name": sub, "project_id": project.id}) for sub in subtasks
                ],
            }
        )
    return project


tpl_castle = template(
    "Plantilla: Castillo hinchable",
    ["Por preparar", "En curso", "Terminado"],
    [("Transporte y montaje", ["Revisión de seguridad"]), ("Desmontaje", [])],
)
tpl_kids = template(
    "Plantilla: Animación infantil",
    ["Por preparar", "En curso", "Terminado"],
    [("Asignar monitores", []), ("Preparar material", ["Comprar globos"])],
)
tpl_sound = template(
    "Plantilla: Equipo de sonido",
    ["Por preparar", "Terminado"],
    [("Prueba de sonido", [])],
)
uom_unit = env.ref("uom.product_uom_unit")


def service(name, price, tpl):
    return env["product.product"].create(
        {
            "name": name,
            "type": "service",
            "list_price": price,
            "uom_id": uom_unit.id,
            "uom_po_id": uom_unit.id,
            "invoice_policy": "order",
            "service_tracking": "task_in_project",
            "project_template_id": tpl.id,
            "taxes_id": False,
        }
    )


castle = service("Alquiler castillo hinchable", 250.0, tpl_castle)
kids = service("Animación infantil (2 h)", 180.0, tpl_kids)
sound = service("Alquiler equipo de sonido", 120.0, tpl_sound)
customer = env["res.partner"].create(
    {
        "name": "Cliente Demo S.L.",
        "is_company": True,
        "country_id": env.ref("base.es").id,
    }
)
env["sale.order"].with_user(admin).create(
    {
        "partner_id": customer.id,
        "client_order_ref": "Fiesta de empresa",
        "order_line": [
            (0, 0, {"product_id": p.id, "product_uom_qty": 1})
            for p in (castle, kids, sound)
        ],
    }
)

env.cr.commit()
print(
    "IDS",
    {
        "slip_ana": slip_ana.id,
        "slip_luis": slip_luis.id,
        "structure": structure.id,
        "contract_luis": contracts[luis].id,
        "contract_ana": contracts[ana].id,
        "fiesta": fiesta.id,
        "castle": castle.id,
    },
)
print(
    "STATES",
    {
        s: Line.search_count([("pts_payroll_state", "=", s)])
        for s in ("not_approved", "pending", "blocked", "paid")
    },
)
print("SEED OK")
