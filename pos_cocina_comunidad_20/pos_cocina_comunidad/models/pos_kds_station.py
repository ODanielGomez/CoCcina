import json
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

STATES = ['new', 'preparing', 'ready', 'done']


def _is_held(pos_line):
    """Un tiempo sin disparar solo retiene mientras la cuenta sigue abierta."""
    course = pos_line.course_id
    return bool(course) and not course.fired and pos_line.order_id.state == 'draft'


def _note_text(value):
    """Las notas internas del PdV se guardan como JSON [{'text': ...}] o texto plano."""
    if not value:
        return ''
    try:
        data = json.loads(value)
    except ValueError:
        return value
    if isinstance(data, list):
        return ', '.join(str(n.get('text', '')) if isinstance(n, dict) else str(n) for n in data)
    return value


class PosKdsStation(models.Model):
    _name = 'pos.kds.station'
    _description = 'Estación de cocina'
    _inherit = ['pos.bus.mixin']
    _order = 'sequence, id'

    name = fields.Char('Nombre', required=True)
    sequence = fields.Integer('Secuencia', default=10)
    active = fields.Boolean('Activo', default=True)
    company_id = fields.Many2one('res.company', 'Compañía', required=True, default=lambda self: self.env.company)
    pos_config_ids = fields.Many2many(
        'pos.config', string='Puntos de venta', check_company=True,
        help='Vacío = todos los puntos de venta de la compañía.')
    pos_category_ids = fields.Many2many(
        'pos.category', string='Categorías del PdV',
        help='Vacío = todas las categorías. Incluye las subcategorías.')
    warn_minutes = fields.Integer('Alerta amarilla (min)', default=8)
    late_minutes = fields.Integer('Alerta roja (min)', default=15)
    history_hours = fields.Integer(
        'Antigüedad máxima (horas)', default=12,
        help='Las comandas más antiguas dejan de mostrarse.')
    sound = fields.Boolean('Sonido en comandas nuevas', default=True)
    notify_pos = fields.Boolean('Avisar al PdV cuando esté listo', default=True)

    @api.constrains('warn_minutes', 'late_minutes', 'history_hours')
    def _check_times(self):
        for station in self:
            if station.warn_minutes < 0 or station.late_minutes < station.warn_minutes:
                raise ValidationError('La alerta roja debe ser mayor o igual que la amarilla.')
            if station.history_hours <= 0:
                raise ValidationError('La antigüedad máxima debe ser mayor que cero.')

    # ---------------------------------------------------------------- helpers
    def _get_category_ids(self):
        self.ensure_one()
        Category = self.env['pos.category'].sudo()
        if not self.pos_category_ids:
            return set(Category.search([]).ids)
        return set(Category.search([('id', 'child_of', self.pos_category_ids.ids)]).ids)

    def _handles_config(self, config):
        self.ensure_one()
        return config.company_id == self.company_id and (
            not self.pos_config_ids or config in self.pos_config_ids)

    def _check_user(self):
        """Los métodos públicos validan permisos y luego leen con sudo."""
        self.ensure_one()
        self.check_access('read')

    def _kds_notify(self):
        for station in self:
            station._notify('KDS_UPDATE', {'station_id': station.id})

    @api.model
    def _notify_for_configs(self, configs):
        if not configs:
            return
        for station in self.sudo().search([('company_id', 'in', configs.company_id.ids)]):
            if any(station._handles_config(config) for config in configs):
                station._kds_notify()

    def _get_prep_lines(self, prep_orders):
        """Líneas de preparación que corresponden a esta estación."""
        categories = self._get_category_ids()
        return prep_orders.prep_line_ids.filtered(
            lambda line: not line.pos_order_line_id.combo_line_ids
            and categories.intersection(line.product_id.pos_categ_ids.ids)
            and (line.quantity > 0 or line.cancelled > 0)
        )

    def _search_prep_orders(self):
        self.ensure_one()
        domain = [
            ('create_date', '>=', fields.Datetime.now() - timedelta(hours=self.history_hours)),
            ('pos_order_id.company_id', '=', self.company_id.id),
        ]
        if self.pos_config_ids:
            domain.append(('pos_order_id.config_id', 'in', self.pos_config_ids.ids))
        return self.env['pos.prep.order'].sudo().search(domain, order='create_date, id')

    def _status_map(self, lines):
        statuses = self.env['pos.kds.status'].sudo().search([
            ('station_id', '=', self.id), ('prep_line_id', 'in', lines.ids)])
        return {status.prep_line_id.id: status for status in statuses}

    def _line_data(self, line, status):
        pos_line = line.pos_order_line_id
        order = line.prep_order_id.pos_order_id
        cancelled = line.quantity if order.state == 'cancel' else line.cancelled
        course = pos_line.course_id
        attributes = line.attribute_value_ids.mapped('name')
        attributes += [v.custom_value for v in pos_line.custom_attribute_value_ids if v.custom_value]
        notes = [_note_text(pos_line.note), pos_line.customer_note or '']
        parent = pos_line.combo_parent_id
        return {
            'id': line.id,
            'name': line.product_id.with_context(display_default_code=False).name,
            'qty': line.quantity - cancelled,
            'cancelled': cancelled,
            'attributes': ', '.join(attributes),
            'note': ' · '.join(n for n in notes if n),
            'combo': parent.product_id.name if parent else '',
            'course': course.name or '',
            'course_index': course.index if course else 0,
            'held': _is_held(pos_line),
            'state': status.state if status else 'new',
        }

    def _ticket_data(self, prep_order, lines):
        order = prep_order.pos_order_id
        active = [line for line in lines if not line['held']] or lines
        states = {line['state'] for line in active if line['state'] != 'done'}
        if states == {'ready'}:
            state = 'ready'
        elif states - {'new'} or any(line['state'] == 'done' for line in active):
            state = 'preparing'
        else:
            state = 'new'
        # El cronómetro de un tiempo retenido empieza cuando se dispara.
        start = prep_order.create_date
        fired = [d for d in prep_order.prep_line_ids.filtered(
            lambda line: line.id in {item['id'] for item in active}
        ).pos_order_line_id.course_id.mapped('fired_date') if d]
        if fired:
            start = max(start, min(fired))
        table = order.table_id
        title = (f'Mesa {table.table_number}' if table
                 else order.floating_order_name or f'Pedido {order.tracking_number or order.id}')
        notes = [_note_text(order.internal_note), order.general_customer_note or '']
        return {
            'id': prep_order.id,
            'title': title,
            'floor': table.floor_id.name or '',
            'number': order.tracking_number or '',
            'config': order.config_id.name,
            'user': order.user_id.name or '',
            'preset': order.preset_id.name or '',
            'preset_time': fields.Datetime.to_string(order.preset_time) if order.preset_time else '',
            'guests': order.customer_count,
            'note': ' · '.join(n for n in notes if n),
            'start': fields.Datetime.to_string(start),
            'state': state,
            'held': all(line['held'] for line in lines),
            'lines': sorted(lines, key=lambda line: (line['course_index'], line['id'])),
        }

    # ------------------------------------------------------------ API pantalla
    def get_board(self):
        self._check_user()
        station = self.sudo()
        station._ensure_access_token()
        prep_orders = station._search_prep_orders()
        lines = station._get_prep_lines(prep_orders)
        statuses = station._status_map(lines)
        tickets, totals = [], {}
        for prep_order in prep_orders:
            data = [
                station._line_data(line, statuses.get(line.id))
                for line in lines.filtered(lambda l: l.prep_order_id == prep_order)
            ]
            data = [line for line in data if line['state'] != 'done']
            if not data:
                continue
            ticket = station._ticket_data(prep_order, data)
            tickets.append(ticket)
            for line in data:
                if line['qty'] > 0 and not line['held'] and line['state'] != 'ready':
                    key = (line['name'], line['attributes'])
                    totals[key] = totals.get(key, 0) + line['qty']
        return {
            'station': {
                'id': station.id, 'name': station.name,
                'warn': station.warn_minutes, 'late': station.late_minutes,
                'sound': station.sound,
            },
            'channel': station.access_token,
            'now': fields.Datetime.to_string(fields.Datetime.now()),
            'tickets': tickets,
            'totals': [
                {'name': name, 'attributes': attributes, 'qty': qty}
                for (name, attributes), qty in sorted(totals.items(), key=lambda i: -i[1])
            ],
        }

    def _check_prep_order(self, prep_order_id):
        prep_order = self.env['pos.prep.order'].sudo().browse(prep_order_id).exists()
        if not prep_order or not self._handles_config(prep_order.pos_order_id.config_id):
            raise UserError('La comanda ya no existe o no pertenece a esta estación.')
        return prep_order

    def advance_ticket(self, prep_order_id, target):
        """Mueve toda la comanda a 'preparing', 'ready' o 'done'."""
        self._check_user()
        if target not in STATES[1:]:
            raise UserError('Estado no válido.')
        station = self.sudo()
        prep_order = station._check_prep_order(prep_order_id)
        lines = station._get_prep_lines(prep_order)
        statuses = station._status_map(lines)
        changed = lines.filtered(
            lambda line: not _is_held(line.pos_order_line_id)
            and STATES.index(statuses[line.id].state if line.id in statuses else 'new') < STATES.index(target)
        )
        station._apply_state(changed, statuses, target)
        if target == 'ready' and changed:
            station._notify_ready(prep_order)
        return True

    def set_line_state(self, line_id, state):
        self._check_user()
        if state not in STATES:
            raise UserError('Estado no válido.')
        station = self.sudo()
        line = self.env['pos.prep.line'].sudo().browse(line_id).exists()
        if not line:
            raise UserError('La línea ya no existe.')
        prep_order = station._check_prep_order(line.prep_order_id.id)
        lines = station._get_prep_lines(prep_order)
        if line not in lines:
            raise UserError('La línea no pertenece a esta estación.')
        if _is_held(line.pos_order_line_id):
            raise UserError('Este tiempo todavía no se ha enviado a preparar desde la caja.')
        station._apply_state(line, station._status_map(line), state)
        if state == 'ready':
            statuses = station._status_map(lines)
            if all(item.id in statuses and statuses[item.id].state in ('ready', 'done') for item in lines):
                station._notify_ready(prep_order)
        return True

    def recall_last(self):
        """Devuelve a 'Listo' la última comanda entregada."""
        self._check_user()
        station = self.sudo()
        Status = self.env['pos.kds.status'].sudo()
        domain = [
            ('station_id', '=', station.id), ('state', '=', 'done'),
            ('done_date', '>=', fields.Datetime.now() - timedelta(hours=station.history_hours)),
        ]
        last = Status.search(domain, order='done_date desc, id desc', limit=1)
        if not last:
            return False
        statuses = Status.search(domain + [
            ('prep_line_id.prep_order_id', '=', last.prep_line_id.prep_order_id.id),
            ('done_date', '=', last.done_date),
        ])
        statuses.write({'state': 'ready', 'done_date': False})
        station._kds_notify()
        return True

    def _apply_state(self, lines, statuses, state):
        now = fields.Datetime.now()
        for line in lines:
            status = statuses.get(line.id) or self.env['pos.kds.status'].sudo().create(
                {'station_id': self.id, 'prep_line_id': line.id})
            vals = {'state': state}
            if state == 'new':
                vals.update(start_date=False, ready_date=False, done_date=False)
            elif state == 'preparing':
                vals.update(start_date=status.start_date or now, ready_date=False, done_date=False)
            elif state == 'ready':
                vals.update(ready_date=now, done_date=False)
            else:
                vals.update(ready_date=status.ready_date or now, done_date=now)
            status.write(vals)
        if lines:
            self._kds_notify()

    def _notify_ready(self, prep_order):
        order = prep_order.pos_order_id
        if not self.notify_pos or order.state == 'cancel':
            return
        table = order.table_id
        label = (f'Mesa {table.table_number}' if table
                 else order.floating_order_name or f'Pedido {order.tracking_number or order.id}')
        order.config_id._notify('KDS_READY', {'label': label, 'station': self.name})

    def action_open_screen(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.client',
            'tag': 'pos_cocina_comunidad.board',
            'name': self.name,
            'params': {'station_id': self.id},
            'context': {'station_id': self.id},
        }
