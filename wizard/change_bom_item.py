from odoo import _, api, fields, models,Command
from odoo.exceptions import UserError


class ChangeBomItem(models.TransientModel):
    _name = 'change.bom.item'
    _description = 'Change BOM Item'

    bom_ids = fields.Many2many('mrp.bom', string="Bills of Materials")
    product_tmpl_id = fields.Many2one(
        'product.template',
        string="Product",
        compute='_compute_product_tmpl_id',
    )
    source_product_id = fields.Many2one(
        'product.product',
        string="Component to Change",
    )
    line_ids = fields.One2many('change.bom.item.line', 'wizard_id', string="Changes")

    product_ids = fields.Many2many('product.product',relation="change_bom_item_product_ids_rel",compute='_compute_produt_ids_from_bom_ids')

    @api.depends('bom_ids','bom_ids.bom_line_ids.product_id')
    def _compute_produt_ids_from_bom_ids(self):
        for record in self:
            product_ids = record.bom_ids.mapped('bom_line_ids').mapped('product_id') if record.bom_ids and record.bom_ids.bom_line_ids else self.env['product.product']
            record.product_ids = [(6,0,product_ids.ids)]

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        active_ids = self.env.context.get('active_ids', [])
        if not active_ids:
            raise UserError(_("Please select at least one Bill of Materials."))
        boms = self.env['mrp.bom'].browse(active_ids)
        templates = boms.mapped('product_tmpl_id')
        if len(templates) > 1:
            raise UserError(_("All selected BOMs must belong to the same product template."))
        res['bom_ids'] = [fields.Command.set(active_ids)]
        return res

    @api.depends('bom_ids')
    def _compute_product_tmpl_id(self):
        for wizard in self:
            templates = wizard.bom_ids.mapped('product_tmpl_id')
            wizard.product_tmpl_id = templates[0] if len(templates) == 1 else False

    @api.onchange('source_product_id')
    def _onchange_source_product_id(self):
        self.line_ids = [fields.Command.clear()]
        if not self.source_product_id:
            return
        lines = []
        for bom in self.bom_ids:
            bom_line = bom.bom_line_ids.filtered(
                lambda l: l.product_id == self.source_product_id
            )
            if bom_line:
                bom_line = bom_line[0]
                lines.append(fields.Command.create({
                    'bom_id': bom.id,
                    'bom_line_id': bom_line.id,
                    'new_product_id': bom_line.product_id.id,
                    'new_qty': bom_line.product_qty,
                }))
            else:
                lines.append(fields.Command.create({
                    'bom_id': bom.id,
                    'new_product_id': self.source_product_id.id,
                    'new_qty': 1,
                }))
                
        self.line_ids = lines

    def action_apply(self):
        self.ensure_one()
        for line in self.line_ids:
            if not line.bom_id:
                raise UserError(_("Each change line must be linked to a Bill of Materials."))
            if line.bom_line_id:
                line.bom_line_id.write({
                    'product_id': line.new_product_id.id,
                    'product_qty': line.new_qty,
                })
            else:
                self.env['mrp.bom.line'].create({
                    'bom_id': line.bom_id.id,
                    'product_id': line.new_product_id.id,
                    'product_qty': line.new_qty,
                })
        return {'type': 'ir.actions.act_window_close'}


class ChangeBomItemLine(models.TransientModel):
    _name = 'change.bom.item.line'
    _description = 'Change BOM Item Line'

    wizard_id = fields.Many2one('change.bom.item', required=True, ondelete='cascade')
    bom_id = fields.Many2one('mrp.bom', string="Bill of Materials", readonly=True, required=True)
    bom_line_id = fields.Many2one('mrp.bom.line', string="BOM Line", readonly=True)
    current_product_id = fields.Many2one(
        related='bom_line_id.product_id', string="Current Component", readonly=True,
    )
    current_qty = fields.Float(
        related='bom_line_id.product_qty', string="Current Qty", readonly=True,
    )
    new_product_id = fields.Many2one('product.product', string="New Component", required=True)
    new_qty = fields.Float(string="New Qty", required=True)
