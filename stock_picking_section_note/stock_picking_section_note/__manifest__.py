# Copyright 2026 Guiovany Abril
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "Secciones y notas en albaranes",
    "summary": "Secciones y notas entre los productos de entregas, recepciones y "
    "transferencias internas, en pantalla y en el albarán PDF, sin tocar el stock",
    "version": "18.0.1.0.3",
    "category": "Inventory/Inventory",
    "license": "LGPL-3",
    "author": "Guiovany Abril",
    "depends": ["stock"],
    "data": [
        "views/stock_picking_views.xml",
        "report/report_deliveryslip.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "stock_picking_section_note/static/src/**/*",
        ],
    },
    "uninstall_hook": "uninstall_hook",
    "installable": True,
    "application": False,
}
