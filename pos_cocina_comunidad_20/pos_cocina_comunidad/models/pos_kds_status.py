from odoo import api, fields, models
from odoo.exceptions import AccessError


class PosKdsStatus(models.Model):
    """Avance de una línea de preparación en una estación.

    Se guarda aparte de pos.prep.line para que la sincronización del PdV nunca
    sobrescriba el estado de la cocina y cada estación avance por separado.
    """
    _name = 'pos.kds.status'
    _description = 'Estado de cocina'
    _order = 'id desc'
    _rec_name = 'product_id'

    station_id = fields.Many2one('pos.kds.station', 'Estación', required=True, ondelete='cascade', index=True)
    prep_line_id = fields.Many2one('pos.prep.line', 'Línea', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='station_id.company_id', store=True)
    product_id = fields.Many2one(related='prep_line_id.product_id', store=True, string='Producto')
    state = fields.Selection([
        ('new', 'Nuevo'), ('preparing', 'En preparación'),
        ('ready', 'Listo'), ('done', 'Entregado'),
    ], 'Estado', required=True, default='new')
    start_date = fields.Datetime('Inicio')
    ready_date = fields.Datetime('Listo')
    done_date = fields.Datetime('Entregado')
    prep_minutes = fields.Float(
        'Minutos hasta listo', compute='_compute_prep_minutes', store=True, aggregator='avg')

    _station_line_uniq = models.Constraint(
        'unique (station_id, prep_line_id)', 'La línea ya tiene estado en esta estación.')

    @api.depends('ready_date', 'prep_line_id')
    def _compute_prep_minutes(self):
        for status in self:
            sent = status.prep_line_id.create_date
            status.prep_minutes = (
                (status.ready_date - sent).total_seconds() / 60 if status.ready_date and sent else 0)

    @api.model
    def transfer_from_pos(self, pairs):
        """Al dividir cuentas o armar combos, la línea nueva hereda el avance."""
        if not self.env.user.has_group('point_of_sale.group_pos_user'):
            raise AccessError('Solo un usuario del Punto de Venta puede hacer esto.')
        Line = self.env['pos.prep.line'].sudo()
        stations = self.env['pos.kds.station']
        for old_uuid, new_uuid in pairs:
            old = Line.search([('uuid', '=', old_uuid)], limit=1)
            new = Line.search([('uuid', '=', new_uuid)], limit=1)
            if not old or not new or old.prep_order_id.pos_order_id.company_id not in self.env.companies:
                continue
            for status in self.sudo().search([('prep_line_id', '=', old.id)]):
                if not self.sudo().search_count([
                        ('station_id', '=', status.station_id.id), ('prep_line_id', '=', new.id)]):
                    status.copy({
                        'prep_line_id': new.id, 'state': status.state,
                        'start_date': status.start_date, 'ready_date': status.ready_date,
                        'done_date': status.done_date,
                    })
                    stations |= status.station_id
        stations.sudo()._kds_notify()
        return True
