from odoo.tests.common import TransactionCase


class TestRestaurantWorkflow(TransactionCase):
    def test_tip_suggestions_must_be_valid(self):
        config = self.env['pos.config'].create({
            'name': 'POS Restaurante prueba',
            'restaurant_tip_suggestions': '10,12,15',
        })
        self.assertEqual(config.restaurant_tip_suggestions, '10,12,15')
