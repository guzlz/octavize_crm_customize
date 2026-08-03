from odoo import _, api, fields, models
from odoo.exceptions import UserError


class ChangeBomConsumedOperation(models.TransientModel):
    _name = 'change.bom.consumed.operation'
    _description = 'Change BOM Consumed Operation'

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
    product_ids = fields.Many2many(
        'product.product',
        relation='change_bom_consumed_operation_product_ids_rel',
        compute='_compute_product_ids_from_bom_ids',
    )
    line_ids = fields.One2many(
        'change.bom.consumed.operation.line',
        'wizard_id',
        string="Changes",
    )

    @api.depends('bom_ids', 'bom_ids.bom_line_ids.product_id')
    def _compute_product_ids_from_bom_ids(self):
        for record in self:
            product_ids = (
                record.bom_ids.mapped('bom_line_ids.product_id')
                if record.bom_ids
                else self.env['product.product']
            )
            record.product_ids = [(6, 0, product_ids.ids)]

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
            bom_lines = bom.bom_line_ids.filtered(
                lambda line: line.product_id == self.source_product_id
            )
            for bom_line in bom_lines:
                lines.append(fields.Command.create({
                    'bom_id': bom.id,
                    'bom_line_id': bom_line.id,
                    'new_operation_id': bom_line.operation_id.id,
                }))
        self.line_ids = lines

    def action_apply(self):
        self.ensure_one()
        if not self.line_ids:
            raise UserError(_("No BOM line was found for the selected component."))
        for line in self.line_ids:
            if not line.bom_line_id:
                raise UserError(_("Each change line must be linked to a BOM line."))
            line.bom_line_id.write({
                'operation_id': line.new_operation_id.id or False,
            })
        return {'type': 'ir.actions.act_window_close'}


class ChangeBomConsumedOperationLine(models.TransientModel):
    _name = 'change.bom.consumed.operation.line'
    _description = 'Change BOM Consumed Operation Line'

    wizard_id = fields.Many2one(
        'change.bom.consumed.operation',
        required=True,
        ondelete='cascade',
    )
    bom_id = fields.Many2one('mrp.bom', string="Bill of Materials", readonly=True, required=True)
    bom_line_id = fields.Many2one('mrp.bom.line', string="BOM Line", readonly=True, required=True)
    current_product_id = fields.Many2one(
        related='bom_line_id.product_id',
        string="Current Component",
        readonly=True,
    )
    current_qty = fields.Float(
        related='bom_line_id.product_qty',
        string="Current Qty",
        readonly=True,
    )
    current_operation_id = fields.Many2one(
        related='bom_line_id.operation_id',
        string="Current Consumed in Operation",
        readonly=True,
    )
    available_operation_ids = fields.Many2many(
        'mrp.routing.workcenter',
        compute='_compute_available_operation_ids',
    )
    new_operation_id = fields.Many2one(
        'mrp.routing.workcenter',
        string="New Consumed in Operation",
    )

    @api.depends('bom_id', 'bom_id.operation_ids')
    def _compute_available_operation_ids(self):
        for line in self:
            line.available_operation_ids = [(6, 0, line.bom_id.operation_ids.ids)]
