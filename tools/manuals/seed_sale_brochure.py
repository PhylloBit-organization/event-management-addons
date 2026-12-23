# Demo data for the quick guide of sale_brochure: a template, two products with
# drawn pictures and a quotation. Generic names only. Run with odoo shell on a
# new database (see README.md in this folder).
import base64
import io

from PIL import Image, ImageDraw, ImageFont

env = env(  # noqa: F821 (provided by odoo shell)
    context=dict(env.context, tracking_disable=True, lang="es_ES")
)
NAVY, TEAL, SAND, WHITE = "#133453", "#1b8a94", "#eef4f5", "#ffffff"
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def canvas(size, color):
    image = Image.new("RGB", size, color)
    return image, ImageDraw.Draw(image)


def encode(image):
    stream = io.BytesIO()
    image.save(stream, "PNG")
    return base64.b64encode(stream.getvalue())


def label(draw, position, text, size, color):
    try:
        font = ImageFont.truetype(FONT, size)
    except OSError:
        font = ImageFont.load_default()
    draw.text(position, text, font=font, fill=color)


def page(title, color=WHITE):
    image, draw = canvas((1754, 1240), color)
    draw.rectangle((0, 0, 1754, 40), fill=NAVY)
    draw.rectangle((0, 1200, 1754, 1240), fill=TEAL)
    if title:
        label(draw, (120, 140), title, 70, NAVY)
    return image, draw


def cover():
    image, draw = page("")
    draw.polygon([(1000, 0), (1754, 0), (1754, 1240), (700, 1240)], fill=TEAL)
    draw.polygon([(1250, 0), (1754, 0), (1754, 1240), (950, 1240)], fill=NAVY)
    label(draw, (120, 200), "Empresa Demo", 80, NAVY)
    label(draw, (120, 320), "Eventos y animación", 40, TEAL)
    return encode(image)


def castle(sky):
    image, draw = canvas((1200, 800), sky)
    draw.rectangle((0, 620, 1200, 800), fill="#7cb66b")
    for x, color in ((250, "#e4572e"), (750, "#e4572e")):
        draw.rectangle((x, 260, x + 200, 660), fill=color)
        draw.polygon([(x, 260), (x + 200, 260), (x + 100, 110)], fill="#f3a712")
    draw.rectangle((450, 400, 750, 660), fill="#f7d154")
    draw.pieslice((520, 460, 680, 860), 180, 360, fill=NAVY)
    return encode(image)


def speaker(wall):
    image, draw = canvas((1200, 800), wall)
    for x in (220, 700):
        draw.rounded_rectangle((x, 90, x + 280, 720), 24, fill="#26323d")
        draw.ellipse((x + 85, 140, x + 195, 250), fill="#8fa3b0")
        draw.ellipse((x + 40, 330, x + 240, 530), fill="#8fa3b0")
        draw.ellipse((x + 100, 390, x + 180, 470), fill="#26323d")
    return encode(image)


company = env.ref("base.main_company")
eur = env.ref("base.EUR")
eur.active = True
env["product.pricelist"].search([]).write({"currency_id": eur.id})
company.write(
    {"name": "Empresa Demo", "currency_id": eur.id, "country_id": env.ref("base.es").id}
)
env.ref("base.user_admin").write(
    {
        "name": "Responsable de ventas",
        "lang": "es_ES",
        "tz": "Europe/Madrid",
        "email": "ventas@example.com",
        "groups_id": [(4, env.ref("sales_team.group_sale_manager").id)],
    }
)
for use in ("sale", "purchase"):
    taxes = env["account.tax"].search([("type_tax_use", "=", use)], limit=1)
    taxes.write({"name": "21%", "amount": 21.0, "invoice_label": "IVA 21%"})
    taxes.tax_group_id.name = "IVA 21%"
template = env["sale.brochure.template"].create(
    {
        "name": "Presentación corporativa",
        "primary_color": NAVY,
        "accent_color": TEAL,
        "cover_image": cover(),
        "about_image": encode(page("Nuestra empresa")[0]),
        "products_image": encode(page("", SAND)[0]),
        "warranty_image": encode(page("Garantía")[0]),
        "map_image": encode(page("Dónde trabajamos")[0]),
    }
)
products = env["product.product"].create(
    [
        {
            "name": "Castillo hinchable",
            "type": "service",
            "list_price": 180.0,
            "image_1920": castle("#bfe3f2"),
            "brochure_description": "<p>Diversión segura para fiestas infantiles, "
            "con montaje y monitor incluidos.</p>",
            "brochure_benefits": "<ul><li>Montaje y recogida incluidos</li>"
            "<li>Hasta 10 niños a la vez</li><li>Revisado antes de cada "
            "evento</li></ul>",
        },
        {
            "name": "Equipo de sonido",
            "type": "service",
            "list_price": 120.0,
            "image_1920": speaker("#dfe7ea"),
            "brochure_description": "<p>Sonido para eventos de hasta 200 "
            "personas.</p>",
            "brochure_benefits": "<ul><li>Dos altavoces y mesa de mezclas</li>"
            "<li>Micrófono inalámbrico</li></ul>",
        },
    ]
)
products[0].product_tmpl_id.product_template_image_ids = [
    (0, 0, {"name": "Tarde", "image_1920": castle("#f6cf9b")}),
    (0, 0, {"name": "Noche", "image_1920": castle("#33476b")}),
]
partner = env["res.partner"].create(
    {"name": "Cliente Demo", "email": "cliente@example.com", "lang": "es_ES"}
)
order = env["sale.order"].create(
    {
        "partner_id": partner.id,
        "brochure_template_id": template.id,
        "attach_brochure_to_mail": True,
        "order_line": [(0, 0, {"product_id": p.id}) for p in products],
    }
)
# No outgoing mail from the demo.
env["ir.mail_server"].search([]).active = False
env.cr.commit()
print("SEEDED", template.id, products.product_tmpl_id.ids, order.id, order.name)
