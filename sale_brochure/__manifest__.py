{
    'name': 'Catálogo y Presentación Comercial desde Presupuestos',
    'version': '18.0.1.0.0',
    'category': 'Sales',
    'summary': 'Genera presentaciones y catálogos personalizados basados en los productos cotizados',
    'author': 'andressmmc',
    'depends': ['sale', 'mail'],
    'data': [
        'security/ir.model.access.csv',
        'report/brochure_report.xml',
        'views/brochure_template_views.xml',
        'views/product_views.xml',
        'views/sale_order_views.xml',
    ],
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}