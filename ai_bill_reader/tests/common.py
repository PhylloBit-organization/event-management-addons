"""The reader in Odoo, with a fake engine: no request leaves the server."""

import base64
import copy
from unittest.mock import patch

from odoo.addons.account.tests.common import AccountTestInvoicingCommon

from .. import lib as reader

BLANK_PDF = base64.b64decode(
    "JVBERi0xLjMKJeLjz9MKMSAwIG9iago8PAovUHJvZHVjZXIgKHB5cGRmKQo+PgplbmRvYmoKMiAw"
    "IG9iago8PAovVHlwZSAvUGFnZXMKL0NvdW50IDEKL0tpZHMgWyA0IDAgUiBdCj4+CmVuZG9iagoz"
    "IDAgb2JqCjw8Ci9UeXBlIC9DYXRhbG9nCi9QYWdlcyAyIDAgUgo+PgplbmRvYmoKNCAwIG9iago8"
    "PAovVHlwZSAvUGFnZQovUmVzb3VyY2VzIDw8Cj4+Ci9NZWRpYUJveCBbIDAuMCAwLjAgNTk1IDg0"
    "MiBdCi9QYXJlbnQgMiAwIFIKPj4KZW5kb2JqCnhyZWYKMCA1CjAwMDAwMDAwMDAgNjU1MzUgZiAK"
    "MDAwMDAwMDAxNSAwMDAwMCBuIAowMDAwMDAwMDU0IDAwMDAwIG4gCjAwMDAwMDAxMTMgMDAwMDAg"
    "biAKMDAwMDAwMDE2MiAwMDAwMCBuIAp0cmFpbGVyCjw8Ci9TaXplIDUKL1Jvb3QgMyAwIFIKL0lu"
    "Zm8gMSAwIFIKPj4Kc3RhcnR4cmVmCjI1NgolJUVPRgo="
)
IBAN = "ES9121000418450200051332"
INVOICE = {
    "document_type": "invoice",
    "invoice_count": 1,
    "supplier": {
        "name": "Hardware Example Ltd",
        "vat": "ESA12345674",
        "street": "Main Street 1",
        "zip": "06001",
        "city": "Badajoz",
        "state": "",
        "country_code": "ES",
        "email": "bills@hardware.example.com",
        "phone": "",
        "website": "",
        "iban": IBAN,
    },
    "customer": {"name": "", "vat": ""},
    "invoice_number": "FV-0042",
    "invoice_date": "2026-07-31",
    "due_date": "2026-08-30",
    "currency": "",
    "payment_reference": "",
    "order_reference": "",
    "refunded_invoice_number": "",
    "prices_include_tax": False,
    "reverse_charge": False,
    "lines": [
        {
            "description": "Screw 4x40",
            "product_code": "T440",
            "quantity": 100,
            "unit": "u",
            "unit_price": 0.12,
            "discount_percent": 0,
            "amount": 12.0,
            "tax_rates": [21],
            "withholding": False,
        },
        {
            "description": "Cement 25 kg",
            "product_code": "",
            "quantity": 10,
            "unit": "bag",
            "unit_price": 5.5,
            "discount_percent": 10,
            "amount": 49.5,
            "tax_rates": [21],
            "withholding": False,
        },
    ],
    "taxes": [{"kind": "vat", "rate": 21, "base": 61.5, "amount": 12.92}],
    "untaxed_amount": 61.5,
    "total_amount": 74.42,
    "notes": "",
}


class FakeEngine(reader.Engine):
    model = "claude-haiku-5-5"

    def __init__(self, *answers):
        self.answers = list(answers)
        self.requests = []

    def read(self, pdf, company, hints=None, previous=None, problems=None):
        self.requests.append({"company": company, "hints": hints, "previous": previous})
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return copy.deepcopy(answer), reader.Call(
            model=self.model, input_tokens=6000, output_tokens=900, seconds=3.2
        )


class AiBillReaderCase(AccountTestInvoicingCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["ir.config_parameter"].sudo().set_param(
            "ai_bill_reader.api_key", "sk-ant-test"
        )
        cls.company = cls.company_data["company"]
        cls.company.write(
            {
                "ai_reader_auto": True,
                "ai_reader_line_mode": "detail",
                "ai_reader_create_partner": True,
                "ai_reader_monthly_limit": 0,
                "vat": "ESB12345674",
            }
        )
        cls.journal = cls.company_data["default_journal_purchase"]
        Tax = cls.env["account.tax"]
        common = {"type_tax_use": "purchase", "amount_type": "percent"}
        cls.tax_21 = Tax.create({**common, "name": "VAT 21 % (AI test)", "amount": 21})
        cls.tax_10 = Tax.create({**common, "name": "VAT 10 % (AI test)", "amount": 10})
        cls.withholding_15 = Tax.create(
            {**common, "name": "Withholding 15 % (AI test)", "amount": -15}
        )
        cls.company.account_purchase_tax_id = cls.tax_21

    # helpers ---------------------------------------------------------------

    def invoice(self, **changes):
        data = copy.deepcopy(INVOICE)
        data.update(changes)
        return data

    def engines(self, *answers, second=None):
        first = FakeEngine(*answers)
        return first, patch.object(
            type(self.env["account.move"]),
            "_ai_reader_engines",
            lambda _self: (first, second),
        )

    def attachment(self, name="bill.pdf"):
        return self.env["ir.attachment"].create(
            {"name": name, "raw": BLANK_PDF, "mimetype": "application/pdf"}
        )

    def upload(self, *answers, second=None, files=1):
        attachments = self.env["ir.attachment"]
        for number in range(files):
            attachments |= self.attachment(f"bill{number}.pdf")
        engine, patcher = self.engines(*answers, second=second)
        with patcher:
            moves = self.journal.with_context(
                default_move_type="in_invoice"
            )._create_document_from_attachment(attachments.ids)
        return moves, engine

    def keys(self, move):
        return [item["key"] for item in move.ai_reader_data["checks"]]
