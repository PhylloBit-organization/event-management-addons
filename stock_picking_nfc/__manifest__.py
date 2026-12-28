# Copyright 2026 Guiovany Abril
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "NFC tags in transfers",
    "summary": "Scan the NFC tags of your equipment with an Android phone to fill "
    "transfers, and write the tags from the product form",
    "version": "18.0.1.2.0",
    "category": "Inventory/Inventory",
    "license": "LGPL-3",
    "author": "Guiovany Abril",
    "depends": ["stock"],
    "data": [
        "security/ir.model.access.csv",
        "security/stock_picking_nfc_security.xml",
        "views/stock_picking_nfc_scan_views.xml",
        "views/stock_picking_views.xml",
        "views/product_views.xml",
        "views/product_nfc_tag_views.xml",
        "views/product_nfc_board_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "stock_picking_nfc/static/src/**/*",
        ],
    },
}
