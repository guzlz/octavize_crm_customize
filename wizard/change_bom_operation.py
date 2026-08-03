from odoo import _, api, fields, models
from odoo.exceptions import UserError


class ChangeBomOperation(models.TransientModel):
    _name = 'change.bom.operation'
    _description = 'Change BOM Operation'

    bom_ids = fields.Many2many('mrp.bom', string="Bills of Materials")
    product_tmpl_id = fields.Many2one(
        'product.template',
        string="Product",
        compute='_compute_product_tmpl_id',
    )
    source_operation_id = fields.Many2one(
        'mrp.routing.workcenter',
        string="Operation to Change",
    )
    operation_ids = fields.Many2many(
        'mrp.routing.workcenter',
        relation="change_bom_operation_ids_rel",
        compute='_compute_operation_ids_from_bom_ids',
    )
    line_ids = fields.One2many('change.bom.operation.line', 'wizard_id', string="Changes")

    @api.depends('bom_ids', 'bom_ids.operation_ids')
    def _compute_operation_ids_from_bom_ids(self):
        for record in self:
            operations = record.bom_ids.mapped('operation_ids') if record.bom_ids else self.env['mrp.routing.workcenter']
            record.operation_ids = [(6, 0, operations.ids)]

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

    @api.onchange('source_operation_id')
    def _onchange_source_operation_id(self):
        self.line_ids = [fields.Command.clear()]
        if not self.source_operation_id:
            return
        source = self.source_operation_id
        lines = []
        for bom in self.bom_ids:
            operation = bom.operation_ids.filtered(
                lambda o: o.name == source.name
                and o.workcenter_id == source.workcenter_id
            )
            if operation:
                operation = operation[0]
                lines.append(fields.Command.create({
                    'bom_id': bom.id,
                    'operation_id': operation.id,
                    'name': operation.name,
                    'workcenter_id': operation.workcenter_id.id,
                    'time_cycle': operation.time_cycle_manual,
                }))
            else:
                lines.append(fields.Command.create({
                    'bom_id': bom.id,
                    'name': source.name,
                    'workcenter_id': source.workcenter_id.id,
                    'time_cycle': source.time_cycle_manual,
                }))
        self.line_ids = lines

    def action_apply(self):
        self.ensure_one()
        for line in self.line_ids:
            vals = {
                'name': line.name,
                'workcenter_id': line.workcenter_id.id,
                'time_cycle_manual': line.time_cycle,
            }
            if line.operation_id:
                line.operation_id.write(vals)
            else:
                vals['bom_id'] = line.bom_id.id
                self.env['mrp.routing.workcenter'].create(vals)
        return {'type': 'ir.actions.act_window_close'}


class ChangeBomOperationLine(models.TransientModel):
    _name = 'change.bom.operation.line'
    _description = 'Change BOM Operation Line'

    wizard_id = fields.Many2one('change.bom.operation', required=True, ondelete='cascade')
    bom_id = fields.Many2one('mrp.bom', string="Bill of Materials", readonly=True)
    operation_id = fields.Many2one('mrp.routing.workcenter', string="Operation", readonly=True)
    name = fields.Char(string="Name", required=True)
    workcenter_id = fields.Many2one('mrp.workcenter', string="Work Center", required=True)
    time_cycle = fields.Float(string="Duration", required=True)
