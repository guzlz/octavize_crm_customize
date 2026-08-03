from odoo import api, models, Command


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    @api.onchange('product_id')
    def _onchange_product_id_set_route_ids(self):
        if self.product_id:
            self.route_ids = [Command.set(self.product_id.route_ids.ids)]
        else:
            self.route_ids = [Command.clear()]

    def _get_location_final(self):
        """When a line has a manufacturing route, use that rule's
        destination location instead of the default customer location.
        """
        self.ensure_one()
        manufacture_rule = self.env['stock.rule']
        if self.product_id and self.product_id.route_ids:
            manufacture_rule = self.product_id.route_ids.rule_ids.filtered(
                lambda r: r.action == 'manufacture'
            )
        if self.route_ids:
            manufacture_rule = self.route_ids.rule_ids.filtered(
                lambda r: r.action == 'manufacture'
            )

        if manufacture_rule:
            return manufacture_rule[0].location_dest_id
        return super()._get_location_final()
