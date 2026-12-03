{
    'name': 'Pantalla de Cocina (KDS) para Community',
    'version': '20.0.1.0.0',
    'category': 'Sales/Point of Sale',
    'summary': 'Pantalla de cocina y barra en tiempo real para el Punto de Venta de Odoo Community',
    'description': """
Pantalla de cocina para Odoo 20 Community
=========================================
* Varias estaciones (cocina, barra, postres) filtradas por categoría y caja.
* Estados: Nuevo, En preparación, Listo, Entregado.
* Cronómetro con alertas, sonido, anulaciones, notas, mesas y tiempos (cursos).
* Aviso en el Punto de Venta cuando un pedido está listo.
* Reporte de tiempos de preparación.
""",
    'depends': ['pos_restaurant', 'bus'],
    'data': [
        'security/pos_cocina_groups.xml',
        'security/ir.access.csv',
        'views/pos_kds_views.xml',
        'data/pos_kds_data.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'pos_cocina_comunidad/static/src/backend/**/*',
        ],
        'point_of_sale._assets_pos': [
            'pos_cocina_comunidad/static/src/pos/**/*',
        ],
    },
    'application': True,
    'author': 'Desarrollo a medida',
    'license': 'LGPL-3',
}
