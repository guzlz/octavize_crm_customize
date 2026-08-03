import logging

from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models, Command

_logger = logging.getLogger(__name__)


class MrpProduction(models.Model):
    _inherit = 'mrp.production'

    @api.model
    def _get_default_date_start(self):
        if self.env.context.get('default_date_deadline'):
            date_finished = fields.Datetime.to_datetime(
                self.env.context.get('default_date_deadline')
            )
            return date_finished - relativedelta(weeks=5)
        return fields.Datetime.now()

    @api.depends('sale_line_id.order_id.commitment_date')
    def _compute_date_deadline(self):
        super()._compute_date_deadline()
        for production in self:
            commitment_date = production.sale_line_id.order_id.commitment_date
            if commitment_date:
                production.date_deadline = commitment_date

    @api.constrains('date_start', 'date_deadline')
    def _check_date_start_before_deadline(self):
        for production in self:
            if production.date_deadline and production.date_start:
                min_start = production.date_deadline - relativedelta(weeks=5)
                if production.date_start > min_start:
                    production.date_start = min_start

    def _prepare_stock_lot_values(self):
        if self.product_tracking == 'serial':
            return {
                'product_id': self.product_id.id,
                'name': self.name,
            }
        return super()._prepare_stock_lot_values()

    def button_mark_done(self):
        for production in self:
            if (production.product_tracking == 'serial'
                    and not production.lot_producing_ids):
                production.action_generate_serial()

        result = super().button_mark_done()

        for production in self.filtered(lambda p: p.state == 'done' and p.sale_line_id):
            try:
                production._grev_append_to_delivery()
            except Exception as e:
                _logger.error(
                    "Failed to append delivery for MO %s: %s",
                    production.name, str(e),
                )
                production.message_post(
                    body=_("Auto delivery creation failed: %s") % str(e),
                )
        return result

    def _grev_append_to_delivery(self):
        """Append manufactured product to existing SO delivery picking,
        or create a new one if none exists.
        """
        self.ensure_one()
        sale_line = self.sale_line_id
        sale_order = sale_line.order_id
        warehouse = sale_order.warehouse_id
        picking_type = warehouse.out_type_id

        if not picking_type:
            _logger.error("No outgoing picking type for warehouse %s", warehouse.name)
            return

        # Check if a delivery move already exists for this SO line
        existing_move = self.env['stock.move'].search([
            ('sale_line_id', '=', sale_line.id),
            ('picking_type_id', '=', picking_type.id),
            ('state', '!=', 'cancel'),
        ], limit=1)
        if existing_move:
            return

        # Find existing delivery picking for this SO
        existing_picking = self.env['stock.picking'].search([
            ('origin', '=', sale_order.name),
            ('picking_type_id', '=', picking_type.id),
            ('state', 'not in', ['done', 'cancel']),
        ], limit=1)

        move_vals = {
            'product_id': self.product_id.id,
            'product_uom_qty': self.qty_produced,
            'product_uom': self.product_uom_id.id,
            'location_id': picking_type.default_location_src_id.id,
            'location_dest_id': picking_type.default_location_dest_id.id,
            'sale_line_id': sale_line.id,
            'origin': sale_order.name,
            'picking_type_id': picking_type.id,
            'lot_ids':[Command.set(self.lot_producing_ids.ids)]
        }

        if existing_picking:
            # Append move to existing picking
            move_vals['picking_id'] = existing_picking.id
            move = self.env['stock.move'].sudo().create(move_vals)
            move._action_confirm()
            move._action_assign()
            sale_order.message_post(
                body=_("Manufactured product %s from MO %s appended to delivery %s.")
                % (self.product_id.display_name, self.name, existing_picking.name),
            )
        else:
            # Create new delivery picking with this move
            picking = self.env['stock.picking'].sudo().create({
                'picking_type_id': picking_type.id,
                'partner_id': sale_order.partner_shipping_id.id,
                'origin': sale_order.name,
                'location_id': picking_type.default_location_src_id.id,
                'location_dest_id': picking_type.default_location_dest_id.id,
                'scheduled_date': fields.Datetime.now(),
                'move_ids': [Command.create(move_vals)],
            })
            picking.action_confirm()
            picking.action_assign()
            sale_order.message_post(
                body=_("Delivery %s created from MO %s.")
                % (picking.name, self.name),
            )
