from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged, new_test_user
from odoo.addons.point_of_sale.tests.common import TestPoSCommon


@tagged('post_install', '-at_install')
class TestKds(TestPoSCommon):

    def setUp(self):
        super().setUp()
        self.config = self.basic_config
        self.food = self.env['pos.category'].create({'name': 'Comida KDS'})
        self.sub = self.env['pos.category'].create({'name': 'Hamburguesas KDS', 'parent_id': self.food.id})
        self.drink = self.env['pos.category'].create({'name': 'Bebidas KDS'})
        self.burger = self.create_product('Hamburguesa', self.categ_basic, 10)
        self.soda = self.create_product('Gaseosa', self.categ_basic, 3)
        self.burger.pos_categ_ids = [Command.set(self.sub.ids)]
        self.soda.pos_categ_ids = [Command.set(self.drink.ids)]
        Station = self.env['pos.kds.station']
        Station.search([]).active = False
        self.kitchen = Station.create({'name': 'Cocina', 'pos_category_ids': [Command.set(self.food.ids)]})
        self.bar = Station.create({'name': 'Barra', 'pos_category_ids': [Command.set(self.drink.ids)]})
        self.cook = new_test_user(self.env, 'cocinero_kds', groups='pos_cocina_comunidad.group_kds_user')
        self.open_new_session()

    def _order(self):
        order = self.env['pos.order'].create({
            'session_id': self.pos_session.id, 'amount_tax': 0, 'amount_total': 23,
            'amount_paid': 0, 'amount_return': 0,
            'lines': [Command.create({
                'product_id': p.id, 'qty': q, 'price_unit': p.lst_price,
                'price_subtotal': q * p.lst_price, 'price_subtotal_incl': q * p.lst_price,
                'note': '[{"text": "Sin cebolla", "colorIndex": 0}]' if p == self.burger else '',
            }) for p, q in ((self.burger, 2), (self.soda, 1))],
        })
        self.env['pos.prep.order'].update_last_order_change(order)
        return order

    def _board(self, station):
        return station.with_user(self.cook).get_board()

    def test_routing_and_flow(self):
        self._order()
        board = self._board(self.kitchen)
        self.assertEqual(len(board['tickets']), 1)
        ticket = board['tickets'][0]
        self.assertEqual([(l['name'], l['qty'], l['note']) for l in ticket['lines']], [('Hamburguesa', 2, 'Sin cebolla')])
        self.assertEqual(board['totals'][0]['qty'], 2)
        self.assertEqual(self._board(self.bar)['tickets'][0]['lines'][0]['name'], 'Gaseosa')

        kitchen = self.kitchen.with_user(self.cook)
        for target in ('preparing', 'ready'):
            kitchen.advance_ticket(ticket['id'], target)
            self.assertEqual(self._board(self.kitchen)['tickets'][0]['state'], target)
        # La barra avanza por separado
        self.assertEqual(self._board(self.bar)['tickets'][0]['state'], 'new')
        kitchen.advance_ticket(ticket['id'], 'done')
        self.assertFalse(self._board(self.kitchen)['tickets'])
        self.assertTrue(kitchen.recall_last())
        self.assertEqual(self._board(self.kitchen)['tickets'][0]['state'], 'ready')

    def test_line_toggle_and_cancel(self):
        order = self._order()
        line = self._board(self.kitchen)['tickets'][0]['lines'][0]
        self.kitchen.with_user(self.cook).set_line_state(line['id'], 'preparing')
        self.assertEqual(self._board(self.kitchen)['tickets'][0]['state'], 'preparing')
        order.lines.filtered(lambda l: l.product_id == self.burger).qty = 1
        self.env['pos.prep.order'].update_last_order_change(order)
        line = self._board(self.kitchen)['tickets'][0]['lines'][0]
        self.assertEqual((line['qty'], line['cancelled']), (1, 1))
        order.state = 'cancel'
        line = self._board(self.kitchen)['tickets'][0]['lines'][0]
        self.assertEqual((line['qty'], line['cancelled']), (0, 2))

    def test_security(self):
        self._order()
        ticket = self._board(self.kitchen)['tickets'][0]
        outsider = new_test_user(self.env, 'externo_kds', groups='base.group_user')
        with self.assertRaises(AccessError):
            self.kitchen.with_user(outsider).get_board()
        with self.assertRaises(AccessError):
            self.env['pos.kds.status'].with_user(self.cook).transfer_from_pos([])
        with self.assertRaises(AccessError):
            self.kitchen.with_user(self.cook).write({'name': 'x'})
        with self.assertRaises(UserError):
            self.kitchen.with_user(self.cook).set_line_state(self._board(self.bar)['tickets'][0]['lines'][0]['id'], 'ready')
        with self.assertRaises(UserError):
            self.kitchen.with_user(self.cook).advance_ticket(ticket['id'], 'otro')

    def test_courses_and_transfer(self):
        order = self._order()
        burger_line = order.lines.filtered(lambda l: l.product_id == self.burger)
        course = self.env['restaurant.order.course'].create({'order_id': order.id, 'index': 2, 'name': 'Fuerte'})
        burger_line.course_id = course
        ticket = self._board(self.kitchen)['tickets'][0]
        self.assertTrue(ticket['held'])
        with self.assertRaises(UserError):
            self.kitchen.with_user(self.cook).set_line_state(ticket['lines'][0]['id'], 'ready')
        course.fired = True
        self.assertFalse(self._board(self.kitchen)['tickets'][0]['held'])
        self.kitchen.with_user(self.cook).advance_ticket(ticket['id'], 'ready')
        old = burger_line.prep_line_ids
        new = self.env['pos.prep.line'].create({
            'prep_order_id': old.prep_order_id.id, 'pos_order_line_id': burger_line.id,
            'product_id': self.burger.id, 'quantity': 1})
        self.env['pos.kds.status'].transfer_from_pos([[old.uuid, new.uuid]])
        self.assertEqual({l['state'] for l in self._board(self.kitchen)['tickets'][0]['lines']}, {'ready'})

    def test_paid_without_send(self):
        data = self.create_ui_order_data([(self.burger, 1), (self.soda, 1)])
        self.env['pos.order'].sync_from_ui([data])
        self.assertEqual(self._board(self.kitchen)['tickets'][0]['lines'][0]['qty'], 1)
        # Reenviar el mismo pedido no duplica la comanda
        self.env['pos.order'].sync_from_ui([data])
        self.assertEqual(len(self._board(self.kitchen)['tickets']), 1)

    def test_pos_data_categories(self):
        self.config.invalidate_recordset()
        self.assertIn(self.sub.id, self.config.kds_category_ids_json)
        data = self.env['pos.config']._load_pos_data_read(self.config, self.config)[0]
        self.assertIn(self.drink.id, data['kds_category_ids_json'])
