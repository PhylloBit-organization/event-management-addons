"""Deterministic checks of a reading: the model reads, the arithmetic decides.

Each check is a dict ``{"key", "level", "args"}``; ``level`` is "error"
(the reading cannot be trusted as it is), "warning" (it can, but someone
should look) or "info". Odoo turns the keys into translated sentences.
"""

from datetime import date, timedelta

INVOICE_TYPES = ("invoice", "credit_note")
# The problems a second, more careful reading can fix.
SECOND_PASS_KEYS = ("lines_sum", "tax_math", "total", "lines", "number", "date")
PROBLEMS = {
    "lines_sum": "The line amounts add up to {lines_total} but untaxed_amount "
    "is {untaxed}.",
    "tax_math": "The tax row at {rate} % has base {base} and amount {amount}, "
    "but {base} x {rate} % = {expected}.",
    "total": "untaxed_amount + taxes - withholding = {expected}, but "
    "total_amount is {total}.",
    "lines": "No lines were read.",
    "number": "No invoice number was read.",
    "date": "No invoice date was read.",
}


def same_vat(first, second):
    """Both tax ids are the same, with or without the country prefix."""
    if not first or not second:
        return False
    if first == second:
        return True
    for longer, shorter in ((first, second), (second, first)):
        if longer[:2].isalpha() and longer[2:] == shorter:
            return True
    return False


def money(value):
    return round(value + 0.0, 2)


def _check(key, level, **args):
    return {"key": key, "level": level, "args": args}


def tolerance(lines):
    """Rounding the supplier may do line by line (half a cent per line)."""
    return round(0.011 + 0.005 * max(lines, 1), 3)


def line_matches(line):
    expected = line["quantity"] * line["price"] * (1 - line["discount"] / 100)
    # The unit price is often printed with fewer decimals than it has.
    margin = 0.011 + abs(line["quantity"]) * 0.00005
    return abs(expected - line["amount"]) <= margin


def check(reading, company_vats=(), today=None):
    """All the checks of a reading (see ``normalize``)."""
    today = today or date.today()
    checks = []
    if reading["document_type"] not in INVOICE_TYPES:
        checks.append(_check("document_type", "error", type=reading["document_type"]))
        return checks
    supplier = reading["supplier"]
    if any(same_vat(supplier.get("vat"), vat) for vat in company_vats):
        checks.append(_check("own_invoice", "error"))
        return checks
    if reading["invoice_count"] > 1:
        checks.append(
            _check("several_invoices", "warning", count=reading["invoice_count"])
        )
    if not supplier.get("name") and not supplier.get("vat"):
        checks.append(_check("supplier", "error"))
    customer_vat = reading["customer"].get("vat")
    if (
        customer_vat
        and company_vats
        and not any(same_vat(customer_vat, vat) for vat in company_vats)
    ):
        checks.append(_check("customer_other", "warning", vat=customer_vat))
    if not reading["number"]:
        checks.append(_check("number", "error"))
    if not reading["date"]:
        checks.append(_check("date", "error"))
    else:
        invoice_date = date.fromisoformat(reading["date"])
        if invoice_date > today + timedelta(days=3):
            checks.append(_check("date_future", "warning", date=reading["date"]))
        if reading["due_date"] and reading["due_date"] < reading["date"]:
            checks.append(_check("due_date", "warning", due_date=reading["due_date"]))
    checks += _amount_checks(reading)
    for fix in reading["fixes"]:
        if fix in ("supplier_iban_invalid", "invoice_date_invalid", "due_date_invalid"):
            checks.append(_check(fix, "warning"))
    if reading["notes"]:
        checks.append(_check("notes", "warning", notes=reading["notes"]))
    return checks


def _amount_checks(reading):
    checks = []
    lines = reading["lines"]
    tol = tolerance(len(lines))
    untaxed, total = reading["untaxed"], reading["total"]
    if not lines:
        if total:
            checks.append(_check("lines", "error"))
    else:
        lines_total = money(sum(line["amount"] for line in lines))
        target = total if reading["prices_include_tax"] else untaxed
        if abs(lines_total - target) > tol:
            checks.append(
                _check(
                    "lines_sum",
                    "error",
                    lines_total=lines_total,
                    untaxed=money(target),
                )
            )
        wrong = [
            index + 1 for index, line in enumerate(lines) if not line_matches(line)
        ]
        if wrong:
            checks.append(_check("line_math", "warning", lines=wrong))
    taxes = reading["taxes"]
    for tax in taxes:
        expected = money(tax["base"] * tax["rate"] / 100)
        if tax["rate"] and abs(expected - tax["amount"]) > tol:
            checks.append(
                _check(
                    "tax_math",
                    "error",
                    rate=tax["rate"],
                    base=tax["base"],
                    amount=tax["amount"],
                    expected=expected,
                )
            )
    vat_bases = [tax["base"] for tax in taxes if tax["kind"] == "vat"]
    if vat_bases and not reading["prices_include_tax"]:
        bases = money(sum(vat_bases))
        if abs(bases - untaxed) > tol:
            checks.append(_check("tax_base", "warning", bases=bases, untaxed=untaxed))
    if not reading["prices_include_tax"]:
        added = sum(tax["amount"] for tax in taxes if tax["kind"] != "withholding")
        withheld = sum(tax["amount"] for tax in taxes if tax["kind"] == "withholding")
        expected = money(untaxed + added - withheld)
        if not total or abs(expected - total) > tol:
            checks.append(
                _check("total", "error", expected=expected, total=money(total))
            )
    return checks


def state(reading, checks):
    """verified, review, failed, not_invoice or own_invoice."""
    keys = {item["key"] for item in checks}
    if "document_type" in keys:
        return "not_invoice"
    if "own_invoice" in keys:
        return "own_invoice"
    if not reading["lines"] and not reading["total"]:
        return "failed"
    if any(item["level"] in ("error", "warning") for item in checks):
        return "review"
    return "verified"


def needs_second_pass(checks):
    return any(
        item["key"] in SECOND_PASS_KEYS and item["level"] == "error" for item in checks
    )


def problems(checks):
    """Why the reading is wrong, in English, for the second reading."""
    sentences = []
    for item in checks:
        template = PROBLEMS.get(item["key"])
        if template and item["level"] == "error":
            sentences.append(template.format(**item["args"]))
    return sentences


def score(checks):
    """Lower is better: to keep the best of two readings."""
    weights = {"error": 10, "warning": 1, "info": 0}
    return sum(weights[item["level"]] for item in checks)
