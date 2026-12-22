# Copyright 2026 Guiovany Abril
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "Web Agua Flash",
    "summary": "Portada nueva de Agua Flash y flujo de contratación de planes y "
    "compra de packs (código postal, ascensor y planta) que termina en el pago de "
    "la tienda",
    "version": "18.0.1.0.3",
    "category": "Website/Website",
    "license": "LGPL-3",
    "author": "Guiovany Abril",
    "depends": ["website_sale"],
    "data": [
        "views/website_views.xml",
        "views/product_template_views.xml",
        "views/sale_order_views.xml",
        "views/templates.xml",
    ],
    "post_init_hook": "post_init_hook",
    "installable": True,
    "application": False,
}
