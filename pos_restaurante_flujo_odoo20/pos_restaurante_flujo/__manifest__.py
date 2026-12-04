{
    'name': 'Flujo Restaurante para POS',
    'version': '20.0.1.0.0',
    'category': 'Sales/Point of Sale',
    'summary': 'Entrega, pre-cuenta, propinas y trazabilidad para restaurantes',
    'description': """
Flujo Restaurante para POS
==========================
Complemento para Odoo 20 Community. Organiza el ciclo de atención:
pedido, cocina, listo, entrega, pre-cuenta y cobro.
No reemplaza el POS estándar ni la pantalla KDS: los complementa.
""",
    'depends': [
        'point_of_sale',
        'pos_restaurant',
        'pos_cocina_comunidad',
        'mrp',
        'account',
    ],
    'data': [
        'views/pos_restaurant_workflow_views.xml',
        'report/restaurant_prebill.xml',
    ],
    'application': True,
    'license': 'LGPL-3',
}
