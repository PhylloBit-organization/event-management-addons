{
    "name": "Sale Brochure",
    "version": "18.0.1.1.0",
    "category": "Sales",
    "summary": "Sales presentation in PDF built from the quoted products",
    "author": "andressmmc",
    "license": "LGPL-3",
    "depends": ["sale", "mail"],
    "data": [
        "security/ir.model.access.csv",
        "security/sale_brochure_security.xml",
        "report/brochure_report.xml",
        "views/brochure_template_views.xml",
        "views/product_views.xml",
        "views/sale_order_views.xml",
    ],
    "installable": True,
    "application": False,
}
