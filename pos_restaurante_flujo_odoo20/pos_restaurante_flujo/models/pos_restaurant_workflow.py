from odoo import _, api, fields, models
from odoo.exceptions import UserError


class PosConfig(models.Model):
    _inherit = 'pos.config'

    restaurant_workflow_enabled = fields.Boolean(
        string='Activar flujo restaurante', default=True,
        help='Muestra el control de entrega y habilita la pre-cuenta.')
    restaurant_tip_product_id = fields.Many2one(
        'product.product', string='Producto de propina',
        domain="[('available_in_pos', '=', True), ('type', '=', 'service')]",
        help='Servicio usado para registrar la propina. Configure en este producto una cuenta de ingresos exclusiva para propinas.')
    restaurant_tip_suggestions = fields.Char(
        string='Porcentajes sugeridos', default='10,12,15',
        help='Separados por coma. Ejemplo: 10,12,15.')
    restaurant_consumption_mode = fields.Selection([
        ('manual', 'Manual (recomendado para iniciar)'),
        ('mrp_on_delivery', 'Crear fabricación al entregar'),
    ], string='Consumo de ingredientes', default='manual', required=True,
       help='La fabricación se crea al entregar, nunca al enviar la comanda. Pruebe primero en una copia de la base.')

    @api.constrains('restaurant_tip_suggestions')
    def _check_tip_suggestions(self):
        for config in self:
            try:
                values = [float(value.strip()) for value in (config.restaurant_tip_suggestions or '').split(',') if value.strip()]
            except ValueError as error:
                raise UserError(_('Los porcentajes de propina deben ser números separados por coma.')) from error
            if any(value < 0 or value > 100 for value in values):
                raise UserError(_('Cada porcentaje de propina debe estar entre 0 y 100.'))


class PosOrder(models.Model):
    _inherit = 'pos.order'

    restaurant_service_status = fields.Selection([
        ('draft', 'Pedido en curso'),
        ('sent', 'Enviado a cocina'),
        ('ready', 'Listo para entregar'),
        ('delivered', 'Entregado a mesa'),
        ('paid', 'Pagado'),
    ], string='Estado de servicio', default='draft', index=True, copy=False)
    kitchen_sent_at = fields.Datetime(string='Enviado a cocina', copy=False)
    kitchen_ready_at = fields.Datetime(string='Listo en cocina', copy=False)
    delivered_at = fields.Datetime(string='Entregado a mesa', copy=False)
    restaurant_mrp_production_ids = fields.One2many('mrp.production', 'pos_restaurant_order_id', string='Fabricaciones')
    restaurant_mrp_count = fields.Integer(compute='_compute_restaurant_mrp_count')

    def _compute_restaurant_mrp_count(self):
        for order in self:
            order.restaurant_mrp_count = len(order.restaurant_mrp_production_ids)

    def write(self, vals):
        result = super().write(vals)
        if vals.get('state') == 'paid':
            self.filtered(lambda order: order.restaurant_service_status != 'delivered').write({
                'restaurant_service_status': 'paid',
            })
        return result

    def action_mark_restaurant_sent(self):
        now = fields.Datetime.now()
        self.filtered(lambda order: order.restaurant_service_status == 'draft').write({
            'restaurant_service_status': 'sent', 'kitchen_sent_at': now,
        })
        return True

    def action_mark_restaurant_ready(self):
        now = fields.Datetime.now()
        self.filtered(lambda order: order.restaurant_service_status in ('draft', 'sent')).write({
            'restaurant_service_status': 'ready', 'kitchen_ready_at': now,
        })
        return True

    def action_mark_restaurant_delivered(self):
        for order in self:
            if order.restaurant_service_status not in ('ready', 'sent'):
                raise UserError(_('Solo se puede entregar un pedido enviado o listo.'))
            order.write({
                'restaurant_service_status': 'delivered',
                'delivered_at': fields.Datetime.now(),
            })
            order._create_restaurant_manufacturing_orders()
        return True

    def _create_restaurant_manufacturing_orders(self):
        """Create draft MOs only once. The kitchen remains the source of truth;
        stock is not consumed until a manager confirms the manufacturing order."""
        Production = self.env['mrp.production']
        Bom = self.env['mrp.bom']
        for order in self.filtered(lambda item: item.config_id.restaurant_consumption_mode == 'mrp_on_delivery'):
            for line in order.lines.filtered(lambda item: item.qty > 0 and not item.refunded_orderline_id):
                bom = Bom._bom_find(line.product_id, company_id=order.company_id.id)
                if not bom:
                    continue
                already_created = order.restaurant_mrp_production_ids.filtered(
                    lambda production: production.product_id == line.product_id
                )
                if already_created:
                    continue
                Production.create({
                    'product_id': line.product_id.id,
                    'product_qty': line.qty,
                    'product_uom_id': line.product_id.uom_id.id,
                    'bom_id': bom.id,
                    'origin': order.pos_reference or order.name,
                    'company_id': order.company_id.id,
                    'pos_restaurant_order_id': order.id,
                })

    def action_restaurant_prebill(self):
        self.ensure_one()
        return self.env.ref('pos_restaurante_flujo.action_report_restaurant_prebill').report_action(self)

    def action_view_restaurant_manufacturing(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Fabricaciones'),
            'res_model': 'mrp.production',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self.restaurant_mrp_production_ids.ids)],
        }


class MrpProduction(models.Model):
    _inherit = 'mrp.production'

    pos_restaurant_order_id = fields.Many2one('pos.order', string='Pedido POS restaurante', readonly=True, copy=False, index=True)


class PosPaymentMethod(models.Model):
    _inherit = 'pos.payment.method'

    bold_qr_enabled = fields.Boolean(string='Pago QR Bold',
        help='Identifica el medio para una futura conexión con la API de Bold. No guarda credenciales ni procesa pagos por sí solo.')
    bold_qr_integration_status = fields.Selection([
        ('manual', 'Manual: confirmar pago en Bold'),
        ('pending', 'Pendiente de conectar API Bold'),
    ], string='Estado integración Bold', default='manual')
