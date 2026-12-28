"""From what the model returned to a clean reading.

Pure Python (no Odoo): tested in ``tests_local``. Missing values become
``None``; every change that is not a plain clean-up is listed in ``fixes``.
"""

import re
from datetime import date

from .schema import DOCUMENT_TYPES, TAX_KINDS

_SPACES = re.compile(r"\s+")
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_IBAN_SHAPE = re.compile(r"^[A-Z]{2}[0-9]{2}[A-Z0-9]{8,30}$")


def text(value):
    """One line of text, or ``None``."""
    if not isinstance(value, str):
        return None
    value = _SPACES.sub(" ", value).strip()
    return value or None


def number(value):
    if isinstance(value, bool) or not isinstance(value, int | float):
        return 0.0
    if value != value or value in (float("inf"), float("-inf")):  # NaN, inf
        return 0.0
    return round(float(value), 6)


def compact_vat(value):
    """Tax id without spaces, dots nor dashes, upper case."""
    value = text(value)
    if not value:
        return None
    return re.sub(r"[^A-Za-z0-9]", "", value).upper() or None


def iban_is_valid(iban):
    if not iban or not _IBAN_SHAPE.match(iban):
        return False
    moved = iban[4:] + iban[:4]
    digits = "".join(str(int(char, 36)) for char in moved)
    return int(digits) % 97 == 1


def parse_date(value):
    value = text(value)
    if not value:
        return None
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        return None


SUPPLIER_KEYS = ("name", "street", "zip", "city", "state", "phone", "website")


def _supplier(raw, fixes):
    raw = raw if isinstance(raw, dict) else {}
    party = {key: text(raw.get(key)) for key in SUPPLIER_KEYS}
    party["vat"] = compact_vat(raw.get("vat"))
    country = (text(raw.get("country_code")) or "").upper()
    party["country_code"] = country if re.fullmatch(r"[A-Z]{2}", country) else None
    email = text(raw.get("email"))
    if email and not _EMAIL.match(email):
        fixes.append("supplier_email_invalid")
        email = None
    party["email"] = email
    iban = re.sub(r"[^A-Za-z0-9]", "", raw.get("iban") or "").upper() or None
    if iban and not iban_is_valid(iban):
        fixes.append("supplier_iban_invalid")
        iban = None
    party["iban"] = iban
    return party


def _customer(raw):
    raw = raw if isinstance(raw, dict) else {}
    return {"name": text(raw.get("name")), "vat": compact_vat(raw.get("vat"))}


def _line(raw, fixes):
    raw = raw if isinstance(raw, dict) else {}
    line = {
        "description": text(raw.get("description")),
        "code": text(raw.get("product_code")),
        "quantity": number(raw.get("quantity")),
        "unit": text(raw.get("unit")),
        "price": number(raw.get("unit_price")),
        "discount": min(max(number(raw.get("discount_percent")), 0.0), 100.0),
        "amount": number(raw.get("amount")),
        "tax_rates": [],
        "withholding": bool(raw.get("withholding")),
        "delivery_note": text(raw.get("delivery_note")),
    }
    for printed in raw.get("tax_rates") or []:
        rate = abs(number(printed))
        if rate not in line["tax_rates"]:
            line["tax_rates"].append(rate)
    if not line["description"] and not line["amount"] and not line["price"]:
        return None
    if line["amount"] and not line["quantity"]:
        line["quantity"] = 1.0
        line["price"] = line["amount"]
        fixes.append("line_without_quantity")
    elif line["amount"] and not line["price"]:
        factor = line["quantity"] * (1 - line["discount"] / 100)
        if factor:
            line["price"] = round(line["amount"] / factor, 6)
            fixes.append("price_from_amount")
    return line


def _tax(raw):
    raw = raw if isinstance(raw, dict) else {}
    kind = raw.get("kind") if raw.get("kind") in TAX_KINDS else "other"
    tax = {
        "kind": kind,
        "rate": abs(number(raw.get("rate"))),
        "base": number(raw.get("base")),
        "amount": number(raw.get("amount")),
    }
    if not tax["rate"] and not tax["base"] and not tax["amount"]:
        return None
    if kind == "withholding":
        tax["base"] = abs(tax["base"])
        tax["amount"] = abs(tax["amount"])
    return tax


def _delivery_notes(raw):
    notes = []
    for row in raw if isinstance(raw, list) else []:
        item = row if isinstance(row, dict) else {}
        note = {
            "number": text(item.get("number")),
            "date": parse_date(item.get("date")),
            "site": text(item.get("site")),
            "amount": number(item.get("amount")),
        }
        if note["number"] or note["site"]:
            notes.append(note)
    return notes


def _flip_signs(reading):
    """A credit note printed with negative amounts, as an invoice."""
    reading["untaxed"] = -reading["untaxed"]
    reading["total"] = -reading["total"]
    for tax in reading["taxes"]:
        if tax["kind"] != "withholding":
            tax["base"] = -tax["base"]
            tax["amount"] = -tax["amount"]
    for note in reading["delivery_notes"]:
        note["amount"] = -note["amount"]
    for line in reading["lines"]:
        line["amount"] = -line["amount"]
        if line["quantity"] < 0:
            line["quantity"] = -line["quantity"]
        else:
            line["price"] = -line["price"]


def normalize(raw):
    """The reading of one invoice, clean, from the model's JSON (a dict)."""
    raw = raw if isinstance(raw, dict) else {}
    fixes = []
    document_type = raw.get("document_type")
    if document_type not in DOCUMENT_TYPES:
        document_type = "other"
    count = raw.get("invoice_count")
    reading = {
        "document_type": document_type,
        "invoice_count": count if isinstance(count, int) and count > 0 else 1,
        "supplier": _supplier(raw.get("supplier"), fixes),
        "customer": _customer(raw.get("customer")),
        "number": text(raw.get("invoice_number")),
        "date": parse_date(raw.get("invoice_date")),
        "due_date": parse_date(raw.get("due_date")),
        "currency": (text(raw.get("currency")) or "").upper() or None,
        "payment_reference": text(raw.get("payment_reference")),
        "order_reference": text(raw.get("order_reference")),
        "refunded_number": text(raw.get("refunded_invoice_number")),
        "prices_include_tax": bool(raw.get("prices_include_tax")),
        "reverse_charge": bool(raw.get("reverse_charge")),
        "lines": [],
        "taxes": [],
        "untaxed": number(raw.get("untaxed_amount")),
        "total": number(raw.get("total_amount")),
        "notes": text(raw.get("notes")),
        "delivery_notes": _delivery_notes(raw.get("delivery_notes")),
        "fixes": fixes,
    }
    for key in ("invoice_date", "due_date"):
        if text(raw.get(key)) and not reading["date" if key == "invoice_date" else key]:
            fixes.append(f"{key}_invalid")
    for raw_line in raw.get("lines") or []:
        line = _line(raw_line, fixes)
        if line:
            reading["lines"].append(line)
    for raw_tax in raw.get("taxes") or []:
        tax = _tax(raw_tax)
        if tax and tax not in reading["taxes"]:
            reading["taxes"].append(tax)
    if reading["total"] < 0 or (not reading["total"] and reading["untaxed"] < 0):
        _flip_signs(reading)
        fixes.append("negative_total")
        if document_type == "invoice":
            reading["document_type"] = "credit_note"
    reading["fixes"] = list(dict.fromkeys(fixes))
    return reading
