{
    'name': 'Directorio de Calles para Contactos (Street Directory)',
    'version': '18.0.3.1.0',
    'summary': 'Transforma la dirección en un flujo jerárquico con ciudades propias.',
    'category': 'Contacts',
    'author': 'andressmmc',
    'license': 'LGPL-3',
    'depends': ['base', 'contacts', 'website_sale'],
    'data': [
        'security/ir.model.access.csv',
        'data/af_city_data.xml',
        'data/website_form_data.xml',
        'views/street_directory_views.xml',
        'views/res_company_views.xml',
        'views/res_partner_views.xml',
        'views/website_sale_templates.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'street_directory/static/src/js/checkout_street_directory.js',
        ],
    },
    'installable': True,
    'application': False,
}