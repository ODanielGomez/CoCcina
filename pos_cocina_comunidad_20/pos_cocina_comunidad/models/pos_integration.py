from odoo import api, fields, models


class PosConfig(models.Model):
    _inherit = 'pos.config'

    kds_category_ids_json = fields.Json(compute='_compute_kds_categories')

    def _compute_kds_categories(self):
        stations = self.env['pos.kds.station'].sudo().search([])
        for config in self:
            ids = set()
            for station in stations:
                if station._handles_config(config):
                    ids |= station._get_category_ids()
            config.kds_category_ids_json = sorted(ids)


class PosPrepLine(models.Model):
    _inherit = 'pos.prep.line'

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines._kds_notify()
        return lines

    def write(self, vals):
        result = super().write(vals)
        if {'quantity', 'cancelled', 'pos_order_line_id', 'prep_order_id'} & vals.keys():
            self._kds_notify()
        return result

    def _kds_notify(self):
        configs = self.sudo().prep_order_id.pos_order_id.config_id
        self.env['pos.kds.station']._notify_for_configs(configs)


class PosOrder(models.Model):
    _inherit = 'pos.order'

    def _process_saved_order(self, draft):
        result = super()._process_saved_order(draft)
        # Cobro sin pulsar "Enviar": en Community el PdV no vuelve a sincronizar
        # la preparación de un pedido ya pagado, así que se registra en el servidor.
        if (not draft and self.state == 'paid' and not self.is_refund
                and any(station._handles_config(self.config_id)
                        for station in self.env['pos.kds.station'].sudo().search([]))):
            self.env['pos.prep.order'].sudo().update_last_order_change(self.sudo())
        return result

    def write(self, vals):
        result = super().write(vals)
        if {'state', 'internal_note', 'general_customer_note', 'table_id'} & vals.keys():
            configs = self.sudo().filtered('prep_order_ids').config_id
            self.env['pos.kds.station']._notify_for_configs(configs)
        return result


class PosOrderLine(models.Model):
    _inherit = 'pos.order.line'

    def write(self, vals):
        result = super().write(vals)
        if {'note', 'customer_note', 'course_id'} & vals.keys():
            configs = self.sudo().filtered('prep_line_ids').order_id.config_id
            self.env['pos.kds.station']._notify_for_configs(configs)
        return result


class RestaurantOrderCourse(models.Model):
    _inherit = 'restaurant.order.course'

    def write(self, vals):
        result = super().write(vals)
        if 'fired' in vals:
            self.env['pos.kds.station']._notify_for_configs(self.sudo().order_id.config_id)
        return result
