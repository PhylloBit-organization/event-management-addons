"""Take the screenshots of the user manuals with headless Chromium.

Usage (see README.md in this folder):

    python3 shoot.py --url http://localhost:8069 --db pts_manual --out /repo

Screenshots are written to ``<out>/docs/manuales/capturas/<module>/``.
The database must have been created with ``seed_manual.py``. The script
clicks through some flows (load hours, compute the payslip, confirm the sale
order), so run it once on a fresh database.
"""

import argparse
import json
import os

from playwright.sync_api import sync_playwright

PT = "payroll_timesheet"
SPS = "sale_project_single_project"


class Shooter:
    def __init__(self, page, url, db, out):
        self.page = page
        self.url = url.rstrip("/")
        self.db = db
        self.out = out

    # -------------------------------------------------------------- helpers
    def login(self, login, password):
        self.page.goto(f"{self.url}/web/login?db={self.db}")
        self.page.fill("input[name=login]", login)
        self.page.fill("input[name=password]", password)
        self.page.click("button[type=submit]")
        self.page.wait_for_selector(".o_main_navbar")

    def rpc(self, model, method, args, kwargs=None):
        res = self.page.request.post(
            f"{self.url}/web/dataset/call_kw",
            data=json.dumps(
                {
                    "jsonrpc": "2.0",
                    "params": {
                        "model": model,
                        "method": method,
                        "args": args,
                        "kwargs": kwargs or {},
                    },
                }
            ),
            headers={"Content-Type": "application/json"},
        ).json()
        if "error" in res:
            raise RuntimeError(res["error"]["data"]["message"])
        return res["result"]

    def first_id(self, model, domain):
        return self.rpc(model, "search", [domain], {"limit": 1})[0]

    def open(self, action, res_id=None):
        path = f"/odoo/action-{action}" + (f"/{res_id}" if res_id else "")
        self.page.goto(self.url + path)
        self.idle()

    def idle(self):
        self.page.wait_for_load_state("networkidle")
        self.page.wait_for_timeout(600)

    def tab(self, name):
        self.page.locator(".o_notebook .nav-link", has_text=name).first.click()
        self.idle()

    def button(self, name):
        # Buttons with an icon have it in their accessible name: no exact match.
        self.page.get_by_role("button", name=name).first.click()
        self.idle()
        # Move away so the tooltip of the button does not hide the page.
        self.page.mouse.move(1430, 890)
        self.page.wait_for_timeout(400)

    def search(self, text):
        box = self.page.locator(".o_searchview_input").first
        box.fill(text)
        box.press("Enter")
        self.idle()

    def expand_groups(self):
        headers = self.page.locator(".o_group_header:not(.o_group_open)")
        while headers.count():
            headers.first.click()
            self.idle()

    def show(self, selector):
        self.page.locator(selector).first.scroll_into_view_if_needed()
        self.page.wait_for_timeout(300)

    def shot(self, module, name, selector=None):
        folder = os.path.join(self.out, "docs", "manuales", "capturas", module)
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, f"{name}.png")
        if selector:
            self.page.locator(selector).first.screenshot(path=path)
        else:
            self.page.screenshot(path=path)
        print("saved", path)

    # ---------------------------------------------------- payroll_timesheet
    def payroll_timesheet(self):
        self.open("payroll.payroll_configuration_action")
        self.search("Liquidar")
        self.shot(PT, "01-ajuste-liquidar-solo-aprobados")

        self.open("payroll.action_salary_rule_form")
        self.search("PTS_PAY")
        self.shot(PT, "02-regla-pts-pay")

        structure = self.first_id("hr.payroll.structure", [("code", "=", "EVENT")])
        self.open("payroll.hr_payroll_structure_action", structure)
        self.shot(PT, "03-estructura-con-pts-pay")

        contract = self.first_id("hr.contract", [("pts_rate_source", "=", "contract")])
        self.open("hr_contract.action_hr_contract", contract)
        self.show("[name=pts_rate_source]")
        self.shot(PT, "04-contrato-liquidacion-por-horas")

        project = self.first_id(
            "project.project", [("name", "=", "Evento Fiesta Fin de Año")]
        )
        self.open("project.open_view_project_all_config", project)
        self.tab("Tarifas de personal")
        self.shot(PT, "05-proyecto-tarifas-de-personal")

        sheet = self.first_id("hr_timesheet.sheet", [("state", "=", "confirm")])
        self.open("hr_timesheet_sheet.act_hr_timesheet_sheet_all_timesheets", sheet)
        self.tab("Detalles")
        self.shot(PT, "06-hoja-detalles-con-rol")

        self.open("hr_timesheet_sheet.act_hr_timesheet_sheet_to_review")
        self.shot(PT, "07-hojas-para-revisar")

        self.open("payroll_timesheet.action_pts_timesheet_pending")
        self.expand_groups()
        self.shot(PT, "08-pendientes-de-liquidar")

        self.open("payroll_timesheet.action_pts_timesheet_blocked")
        self.expand_groups()
        self.page.locator(".o_data_row .o_list_record_selector input").first.check()
        self.idle()
        self.shot(PT, "09-horas-bloqueadas-recalcular")

        slip = self.first_id("hr.payslip", [("state", "=", "draft")])
        self.open("payroll.hr_payslip_action", slip)
        self.tab("Horas de partes")
        self.shot(PT, "10-nomina-pestana-horas")
        self.button("Cargar horas pendientes")
        self.shot(PT, "11-nomina-horas-cargadas")
        self.button("Calcular hoja")
        self.tab("Días trabajados y entradas")
        self.shot(PT, "12-nomina-dias-y-entradas")
        self.tab("Cálculo de la nómina")
        self.shot(PT, "13-nomina-calculo")

        self.open("payroll_timesheet.action_pts_timesheet_paid")
        self.expand_groups()
        self.shot(PT, "14-horas-liquidadas")

        self.open("payroll_timesheet.action_pts_timesheet_analysis")
        self.shot(PT, "15-analisis")

        run = self.first_id("hr.payslip.run", [])
        self.open("payroll.hr_payslip_run_action", run)
        self.button("Generar nóminas")
        self.shot(PT, "16-lote-generar-nominas")
        self.page.keyboard.press("Escape")

    # ------------------------------------------- sale_project_single_project
    def sale_project_single_project(self):
        product = self.rpc(
            "product.product",
            "search_read",
            [[("name", "=", "Alquiler castillo hinchable")]],
            {"fields": ["product_tmpl_id"], "limit": 1},
        )[0]["product_tmpl_id"][0]
        self.open("sale.product_template_action", product)
        self.show("[name=service_tracking]")
        self.shot(SPS, "01-producto-crear-en-pedido")

        order = self.first_id("sale.order", [("state", "=", "draft")])
        self.open("sale.action_quotations_with_onboarding", order)
        self.shot(SPS, "02-presupuesto-varios-servicios")
        self.button("Confirmar")
        self.shot(SPS, "03-pedido-confirmado")

        self.page.locator(".oe_stat_button", has_text="Proyecto").first.click()
        self.idle()
        self.shot(SPS, "04-proyecto-unico")
        self.page.locator(".oe_stat_button", has_text="Tareas").first.click()
        self.idle()
        self.shot(SPS, "05-tareas-del-proyecto")

        self.open("project.open_view_project_all")
        self.shot(SPS, "06-lista-de-proyectos")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://localhost:8069")
    parser.add_argument("--db", default="pts_manual")
    parser.add_argument("--login", default="admin")
    parser.add_argument("--password", default="admin")
    parser.add_argument("--out", default="/repo")
    parser.add_argument("--only", choices=[PT, SPS])
    args = parser.parse_args()
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900}, locale="es-ES")
        shooter = Shooter(page, args.url, args.db, args.out)
        shooter.login(args.login, args.password)
        if args.only in (None, PT):
            shooter.payroll_timesheet()
        if args.only in (None, SPS):
            shooter.sale_project_single_project()
        browser.close()


if __name__ == "__main__":
    main()
