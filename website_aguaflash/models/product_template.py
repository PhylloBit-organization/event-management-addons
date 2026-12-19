from odoo import fields, models


class ProductTemplate(models.Model):
    _inherit = "product.template"

    aguaflash_kind = fields.Selection(
        [("plan", "Plan mensual"), ("pack", "Pack de botellas")],
        string="Sección en la web Agua Flash",
        help="Dónde sale el producto en la portada de Agua Flash y en /contratar. "
        "Vacío: no sale.",
    )
    aguaflash_title = fields.Char(
        string="Título en la web",
        help="Nombre corto. Vacío: se usa el nombre del producto.",
    )
    aguaflash_tagline = fields.Char(
        string="Texto corto",
        help="Planes: para quién es (por ejemplo «Familias y oficinas pequeñas»). "
        "Packs: qué trae (por ejemplo «60 botellas de 1,5 litros»).",
    )
    aguaflash_jugs = fields.Integer(string="Botellones al mes")
    aguaflash_brand = fields.Selection(
        [("aquadeus", "Aquadeus"), ("bezoya", "Bezoya"), ("other", "Otra")],
        string="Marca",
    )
    aguaflash_badge = fields.Char(
        string="Etiqueta", help="Texto destacado sobre la foto, por ejemplo «Bienvenida»."
    )
    aguaflash_featured = fields.Boolean(string="Destacado")
    aguaflash_max_qty = fields.Integer(
        string="Máximo por pedido", help="0: sin límite (hasta 20 en la web)."
    )
    aguaflash_sequence = fields.Integer(string="Orden en la web", default=10)
