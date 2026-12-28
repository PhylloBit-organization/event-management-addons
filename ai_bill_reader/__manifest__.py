{
    "name": "AI Vendor Bill Reader (Claude)",
    "summary": "Reads vendor bills and credit notes in PDF with Claude AI, using "
    "your own Anthropic key, and fills supplier, number, dates, lines and "
    "taxes, checked by their arithmetic",
    "version": "18.0.1.1.0",
    "category": "Accounting/Accounting",
    "author": "Phyllobit",
    "license": "OPL-1",
    "price": 149.0,
    "currency": "EUR",
    "depends": ["account"],
    "external_dependencies": {"python": ["anthropic"]},
    "data": [
        "security/ir.model.access.csv",
        "security/security.xml",
        "data/ir_config_parameter.xml",
        "data/ir_cron.xml",
        "views/ai_reader_desk_views.xml",
        "views/account_move_views.xml",
        "views/ai_bill_reader_usage_views.xml",
        "views/res_config_settings_views.xml",
        "views/res_partner_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "ai_bill_reader/static/src/**/*",
        ],
    },
    "installable": True,
}
