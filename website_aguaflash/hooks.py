"""First setup: mark the Agua Flash website and fill the web data of its plans and packs.

Only products whose «Sección en la web Agua Flash» is still empty are touched, so the
hook can run again without overwriting what the client has edited.
"""

import re

from odoo.tools import html2plaintext

PLAN_TAGLINES = {
    2: "Familias y oficinas pequeñas",
    3: "Familias y oficinas pequeñas",
    4: "Medianas empresas",
    5: "Alta rotación o grandes plantillas",
}


def _clean_title(name, kind):
    title = (name or "").strip()
    title = re.sub(r"\s*-\s*Pack\s*\d+\s*$", "", title, flags=re.IGNORECASE)
    title = re.sub(
        r"(\d+(?:[.,]\d+)?)\s*(l|ml)\b",
        lambda m: m.group(1).replace(".", ",") + " " + m.group(2).replace("l", "L"),
        title,
        flags=re.IGNORECASE,
    )
    title = title.replace(" mL", " ml")
    if kind == "plan":
        title = re.sub(r"^Plan\s+", "", title, flags=re.IGNORECASE)
        title = re.sub(r"\s*\d+\s*botell\w*\s*$", "", title, flags=re.IGNORECASE)
    return title.strip()


def _plan_tagline(text, jugs):
    match = re.search(r"Ideal para\s+(.+?)(?:\s+Incluye|\s*$)", text, flags=re.IGNORECASE)
    if match:
        tagline = match.group(1).strip(" .")
        return tagline[:1].upper() + tagline[1:]
    return PLAN_TAGLINES.get(jugs, "")


def _pack_tagline(text):
    match = re.search(
        r"(\d+\s+botell\w+\s+de\s+[\d.,]+\s*litros?)", text, flags=re.IGNORECASE
    )
    if not match:
        return ""
    tagline = re.sub(r"\s+", " ", match.group(1))
    return tagline[:1].lower() + tagline[1:].replace("Litros", "litros").replace(
        "Litro", "litro"
    )


PHONE_RE = re.compile(r"(?<![\d+])(?:\+?34[\s.-]?)?([6-9](?:[\s.-]?\d){8})(?!\d)")


def website_phone(env, website):
    """The phone the website already shows: its contact page or its header.

    Only Spanish numbers are taken, so the «+1 555...» sample of the Odoo header
    template is never used. Returns '' when none is found.
    """
    views = env["ir.ui.view"].search(
        [
            ("website_id", "=", website.id),
            ("key", "in", ["website.contactus", "website.header_text_element"]),
        ]
    )
    for key in ("website.contactus", "website.header_text_element"):
        for view in views.filtered(lambda v, k=key: v.key == k):
            match = PHONE_RE.search(view.arch_db or "")
            if match:
                digits = re.sub(r"\D", "", match.group(1))
                return f"{digits[:3]} {digits[3:5]} {digits[5:7]} {digits[7:]}"
    return ""


def post_init_hook(env):
    websites = env["website"].search([("name", "ilike", "agua flash")])
    websites.write({"aguaflash_design": True})
    for website in websites:
        if not website.aguaflash_phone:
            website.aguaflash_phone = website_phone(env, website) or False
        templates = (
            env["product.template"]
            .with_context(active_test=False)
            .search(
                [
                    ("aguaflash_kind", "=", False),
                    ("sale_ok", "=", True),
                    "|",
                    ("website_id", "=", website.id),
                    ("company_id", "=", website.company_id.id),
                ],
                order="id",
            )
        )
        pack_position = 0
        for template in templates:
            name = (template.name or "").strip()
            lower = name.lower()
            text = html2plaintext(template.description_ecommerce or "")
            text = re.sub(r"\s+", " ", text)
            if lower.startswith("plan "):
                jugs = re.search(r"(\d+)\s*botell", lower)
                jugs = int(jugs.group(1)) if jugs else 0
                template.write(
                    {
                        "aguaflash_kind": "plan",
                        "aguaflash_title": _clean_title(name, "plan"),
                        "aguaflash_tagline": _plan_tagline(text, jugs),
                        "aguaflash_jugs": jugs,
                        "aguaflash_featured": jugs == 3,
                        "aguaflash_sequence": jugs * 10,
                    }
                )
            elif lower.startswith("pack "):
                welcome = "bienvenida" in lower
                brand = (
                    "bezoya"
                    if "bezoya" in lower
                    else "aquadeus"
                    if "aquadeus" in lower
                    else "other"
                )
                tagline = _pack_tagline(text)
                if welcome and "por persona" in text.lower():
                    tagline = (tagline + " · 1 por persona y dirección").strip(" ·")
                pack_position += 1
                template.write(
                    {
                        "aguaflash_kind": "pack",
                        "aguaflash_title": _clean_title(name, "pack"),
                        "aguaflash_tagline": tagline,
                        "aguaflash_brand": brand,
                        "aguaflash_badge": "Bienvenida" if welcome else False,
                        "aguaflash_featured": welcome,
                        "aguaflash_max_qty": 1 if welcome else 0,
                        "aguaflash_sequence": 1
                        if welcome
                        else (10 if brand == "aquadeus" else 50) + pack_position,
                    }
                )
