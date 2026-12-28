"""The sentences the user sees: the checks of a reading and the errors.

The reading stores keys and values (``lib.checks``); they are turned into
translated sentences only when shown, so a reading stays readable in any
language.
"""

from markupsafe import Markup, escape

from odoo.tools import format_amount

LEVEL_ICONS = {
    "error": ("fa-times-circle", "text-danger"),
    "warning": ("fa-exclamation-triangle", "text-warning"),
    "info": ("fa-info-circle", "text-info"),
}
AMOUNT_ARGS = {
    "lines_total",
    "untaxed",
    "base",
    "amount",
    "expected",
    "total",
    "bases",
    "odoo",
    "pdf",
}


def check_templates(env):
    _ = env._
    return {
        "document_type": _(
            "This document is not an invoice (%(type)s): nothing was filled."
        ),
        "own_invoice": _(
            "This invoice was issued by your company: nothing was filled."
        ),
        "several_invoices": _(
            "The PDF holds %(count)s invoices: only the first one was read."
        ),
        "supplier": _("The supplier could not be read."),
        "customer_other": _(
            "The invoice is addressed to another company (tax id %(vat)s)."
        ),
        "number": _("The invoice number could not be read."),
        "date": _("The invoice date could not be read."),
        "date_future": _("The invoice date %(date)s is in the future."),
        "due_date": _("The due date %(due_date)s is before the invoice date."),
        "lines": _("No lines could be read."),
        "lines_sum": _(
            "The lines add up to %(lines_total)s, but the untaxed amount is "
            "%(untaxed)s."
        ),
        "line_math": _(
            "Quantity × price does not give the amount on line(s) %(lines)s: "
            "those lines keep the amount of the invoice."
        ),
        "tax_math": _(
            "Tax %(rate)s %%: %(base)s × %(rate)s %% is %(expected)s, not %(amount)s."
        ),
        "tax_base": _(
            "The tax bases add up to %(bases)s, but the untaxed amount is %(untaxed)s."
        ),
        "total": _(
            "Untaxed amount plus taxes is %(expected)s, but the total of the "
            "invoice is %(total)s."
        ),
        "supplier_iban_invalid": _("The IBAN printed on the invoice is not valid."),
        "invoice_date_invalid": _("The invoice date could not be understood."),
        "due_date_invalid": _("The due date could not be understood."),
        "notes": _("The AI noted: %(notes)s"),
        # Checks made when the reading is written on the bill.
        "tax_missing": _(
            "There is no purchase tax at %(rate)s %%: set the tax of the lines."
        ),
        "odoo_total": _(
            "The total in Odoo is %(odoo)s and the total of the invoice is %(pdf)s."
        ),
        "partner_created": _("New supplier created from the invoice: %(name)s."),
        "partner_missing": _(
            "The supplier %(name)s is not in your contacts: choose it (new suppliers "
            "are not created, see Settings)."
        ),
        "vat_rejected": _(
            "Odoo did not accept the tax id %(vat)s: the supplier was created "
            "without it."
        ),
        "bank_new": _(
            "Bank account %(iban)s added to the supplier: check it before paying."
        ),
        "bank_other": _(
            "The IBAN of the invoice (%(iban)s) is not one of the supplier's bank "
            "accounts: check it before paying."
        ),
        "currency_inactive": _(
            "The invoice is in %(currency)s, a currency that is not active: activate "
            "it and read the bill again."
        ),
        "currency_unknown": _("The currency %(currency)s is unknown."),
        "duplicate": _("There is already a bill of this supplier with this number."),
        "refund_of": _("Credit note of %(name)s."),
        "vat_adjusted": _(
            "Tax adjusted by %(amount)s to the invoice's (rounding difference)."
        ),
        "summary": _("One line per tax rate: the detail of the lines did not add up."),
        "second_pass": _("Read twice: the first reading did not add up."),
        "lines_kept": _(
            "The bill already had lines: they were kept and nothing was filled."
        ),
    }


def error_templates(env):
    _ = env._
    retry = _("It will be read again in a few minutes.")
    return {
        "no_key": _("There is no Anthropic API key in the Settings of Invoicing."),
        "sdk_missing": _(
            "The Python library «anthropic» is not installed on the server."
        ),
        "auth": _("The Anthropic API key is not valid: check it in Settings."),
        "credit": _(
            "The Anthropic account has no credit left: add credit at "
            "platform.claude.com."
        ),
        "permission": _("The API key is not allowed to use this model."),
        "model": _("The model is not available for this API key."),
        "too_large": _("The PDF is too large to be read."),
        "rate_limit": _("Too many readings at once.") + " " + retry,
        "server": _("The AI service is busy.") + " " + retry,
        "timeout": _("The AI service did not answer in time.") + " " + retry,
        "connection": _("No connection with the AI service.") + " " + retry,
        "refusal": _("The AI declined to read this document."),
        "max_tokens": _("The invoice is too long to be read in one go."),
        "schema": _("The AI could not give the data in the expected form.")
        + " "
        + retry,
        "invalid_json": _("The answer of the AI could not be understood."),
        "bad_request": _(
            "The PDF could not be read (damaged or protected with a password?)."
        ),
        "quota": _(
            "The monthly limit of %(limit)s documents read with AI is reached "
            "(Settings)."
        ),
        "pages": _(
            "The PDF has %(pages)s pages and the limit is %(limit)s (Settings)."
        ),
        "not_pdf": _("The file is not a PDF."),
        "unexpected": _("Unexpected error: %(detail)s"),
    }


def document_types(env):
    _ = env._
    return {
        "proforma_or_quote": _("quote or pro-forma"),
        "receipt": _("receipt"),
        "delivery_note": _("delivery note"),
        "statement": _("statement"),
        "other": _("other document"),
    }


def _format_args(env, args, currency):
    values = {}
    for key, value in (args or {}).items():
        if key in AMOUNT_ARGS and isinstance(value, int | float):
            values[key] = format_amount(env, value, currency)
        elif key == "type":
            values[key] = document_types(env).get(value, value)
        elif key == "rate" and isinstance(value, int | float):
            values[key] = f"{value:g}"
        elif key == "lines" and isinstance(value, list):
            shown = ", ".join(str(number) for number in value[:10])
            values[key] = shown + (" …" if len(value) > 10 else "")
        else:
            values[key] = value
    return values


def check_sentence(env, item, currency, templates=None):
    templates = templates or check_templates(env)
    template = templates.get(item.get("key"))
    if not template:
        return item.get("key") or ""
    try:
        return template % _format_args(env, item.get("args"), currency)
    except (KeyError, TypeError, ValueError):
        return template


def error_sentence(env, code, args=None):
    template = error_templates(env).get(code) or error_templates(env)["unexpected"]
    values = {"detail": code, **(args or {})}
    try:
        return template % values
    except (KeyError, TypeError, ValueError):
        return template


def check_rows(env, items, currency):
    """``[{"level", "text"}]`` of the checks, errors first."""
    templates = check_templates(env)
    order = {"error": 0, "warning": 1, "info": 2}
    rows = [
        {
            "level": item["level"] if item.get("level") in order else "info",
            "text": check_sentence(env, item, currency, templates),
        }
        for item in items
    ]
    return sorted(rows, key=lambda row: order[row["level"]])


def checks_html(env, items, currency):
    """The checks as a list with an icon per level, errors first."""
    if not items:
        return Markup("")
    rows = []
    for row in check_rows(env, items, currency):
        icon, color = LEVEL_ICONS[row["level"]]
        rows.append(
            Markup('<li><i class="fa %s %s me-1" role="img"/>%s</li>')
            % (icon, color, escape(row["text"]))
        )
    return Markup('<ul class="list-unstyled mb-0">%s</ul>') % Markup("").join(rows)
