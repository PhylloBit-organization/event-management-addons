# Copyright 2026 Phyllobit Technologies
# License OPL-1 (see the LICENSE file for full copyright and licensing details).

from odoo.tests import tagged

from .common import GuideCase

# The guides that begin in their own menu, or in the bar that is in every screen.
FROM_THE_START = (
    "account_vendor_bill",
    "account_customer_invoice",
    "account_register_payment",
    "account_credit_note",
    "account_find_entry",
    "account_general_ledger",
    "dashboard_read",
    "calendar_meeting",
    "contact_create",
    "crm_create_opportunity",
    "crm_move_stage",
    "crm_new_quotation",
    "discuss_message",
    "fleet_vehicle_find",
    "fleet_service",
    "employee_find",
    "employee_create",
    "attendance_check_in",
    "leave_request",
    "leave_approve",
    "timesheet_log",
    "maintenance_request",
    "todo_create",
    "project_task_create",
    "purchase_create_order",
    "purchase_request_create",
    "sale_create_quotation",
    "sale_invoice_order",
    "product_create",
    "user_create",
    "stock_on_hand",
    "stock_receive",
    "stock_count",
    "welcome",
    "my_preferences",
    "my_activities",
    "switch_company",
    "assistant_overview",
)
# The ones that explain the screen that is open.
ON_A_LIST = ("search_list", "save_favorite", "export_list", "import_list")
ON_A_RECORD = (
    "schedule_activity",
    "chatter_note",
    "attach_file",
    "follow_record",
    "print_record",
    "manage_record",
)
CONTACTS = "/odoo/action-base.action_partner_form"


@tagged("post_install", "-at_install", "phyllobit_guides")
class TestAssistantBrowser(GuideCase):
    """One test for each guide: the one that fails has a button that is not there."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env["res.partner"].create(
            {"name": "A Customer", "email": "customer@example.com"}
        )


def _test_of(code):
    def test(self):
        url = "/odoo"
        if code in ON_A_LIST:
            url = CONTACTS
        elif code in ON_A_RECORD:
            url = f"{CONTACTS}/{self.partner.id}"
        self._play(code, url=url)

    test.__name__ = f"test_guide_{code}"
    test.__doc__ = f"The guide «{code}» reaches its end, or the button of the user."
    return test


for _code in (*FROM_THE_START, *ON_A_LIST, *ON_A_RECORD):
    setattr(TestAssistantBrowser, f"test_guide_{_code}", _test_of(_code))
