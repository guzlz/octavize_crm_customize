from odoo import _, api, fields, models
from odoo.exceptions import UserError


class ChangeBomBatch(models.TransientModel):
    _name = 'change.bom.batch'
    _description = 'Change BOM Batch'

    change_type = fields.Selection(
        selection=[
            ('component', 'Modifier article'),
            ('delete_component', 'Supprimer article'),
            ('operation', 'Modifier operation'),
            ('consumed_operation', 'Modifier article contenu dans les operations'),
        ],
        string="Type de modification",
        required=True,
        default='component',
    )
    apply_mode = fields.Selection(
        selection=[
            ('batch', 'Modifier en lot'),
            ('line', 'Modifier ligne par ligne'),
        ],
        string="Mode d'application",
        required=True,
        default='batch',
    )
    bom_ids = fields.Many2many('mrp.bom', string="Nomenclatures")
    product_tmpl_id = fields.Many2one(
        'product.template',
        string="Article",
        compute='_compute_product_tmpl_id',
    )
    source_product_id = fields.Many2one(
        'product.product',
        string="Article a modifier",
    )
    source_operation_id = fields.Many2one(
        'mrp.routing.workcenter',
        string="Operation a modifier",
    )
    product_ids = fields.Many2many(
        'product.product',
        relation='change_bom_batch_product_ids_rel',
        compute='_compute_product_ids_from_bom_ids',
    )
    operation_ids = fields.Many2many(
        'mrp.routing.workcenter',
        relation='change_bom_batch_operation_ids_rel',
        compute='_compute_operation_ids_from_bom_ids',
    )
    component_line_ids = fields.One2many(
        'change.bom.batch.component.line',
        'wizard_id',
        string="Modifications d'articles",
    )
    operation_line_ids = fields.One2many(
        'change.bom.batch.operation.line',
        'wizard_id',
        string="Modifications d'operations",
    )
    consumed_operation_line_ids = fields.One2many(
        'change.bom.batch.consumed.operation.line',
        'wizard_id',
        string="Modifications des articles consommes",
    )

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

    @api.depends('bom_ids', 'bom_ids.bom_line_ids.product_id')
    def _compute_product_ids_from_bom_ids(self):
        for wizard in self:
            product_ids = (
                wizard.bom_ids.mapped('bom_line_ids.product_id')
                if wizard.bom_ids
                else self.env['product.product']
            )
            wizard.product_ids = [(6, 0, product_ids.ids)]

    @api.depends('bom_ids', 'bom_ids.operation_ids')
    def _compute_operation_ids_from_bom_ids(self):
        for wizard in self:
            operations = (
                wizard.bom_ids.mapped('operation_ids')
                if wizard.bom_ids
                else self.env['mrp.routing.workcenter']
            )
            wizard.operation_ids = [(6, 0, operations.ids)]

    @api.onchange('change_type')
    def _onchange_change_type(self):
        self.source_product_id = False
        self.source_operation_id = False
        self.component_line_ids = [fields.Command.clear()]
        self.operation_line_ids = [fields.Command.clear()]
        self.consumed_operation_line_ids = [fields.Command.clear()]

    @api.onchange('apply_mode')
    def _onchange_apply_mode(self):
        if self.change_type == 'operation' and self.source_operation_id:
            self.operation_line_ids = [fields.Command.clear()]
            self.operation_line_ids = self._prepare_operation_lines()
        elif self.source_product_id:
            self.component_line_ids = [fields.Command.clear()]
            self.consumed_operation_line_ids = [fields.Command.clear()]
            if self.change_type in ('component', 'delete_component'):
                self.component_line_ids = self._prepare_component_lines()
            elif self.change_type == 'consumed_operation':
                self.consumed_operation_line_ids = self._prepare_consumed_operation_lines()

    @api.onchange('source_product_id', 'change_type')
    def _onchange_source_product_id(self):
        self.component_line_ids = [fields.Command.clear()]
        self.consumed_operation_line_ids = [fields.Command.clear()]
        if not self.source_product_id:
            return
        if self.change_type in ('component', 'delete_component'):
            self.component_line_ids = self._prepare_component_lines()
        elif self.change_type == 'consumed_operation':
            self.consumed_operation_line_ids = self._prepare_consumed_operation_lines()

    @api.onchange('source_operation_id', 'change_type')
    def _onchange_source_operation_id(self):
        self.operation_line_ids = [fields.Command.clear()]
        if self.change_type != 'operation' or not self.source_operation_id:
            return
        self.operation_line_ids = self._prepare_operation_lines()

    def _prepare_component_lines(self):
        lines = []
        boms = self.bom_ids.sorted('id')
        if self.apply_mode == 'batch':
            boms = boms[:1]
        for bom in boms:
            bom_line = bom.bom_line_ids.filtered(
                lambda line: line.product_id == self.source_product_id
            )
            if bom_line:
                bom_line = bom_line[0]
                lines.append(fields.Command.create({
                    'bom_id': bom.id,
                    'bom_line_id': bom_line.id,
                    'bom_display_name': bom.display_name,
                    'new_product_id': bom_line.product_id.id,
                    'new_qty': bom_line.product_qty,
                }))
            elif self.change_type != 'delete_component':
                lines.append(fields.Command.create({
                    'bom_id': bom.id,
                    'bom_display_name': bom.display_name,
                    'new_product_id': self.source_product_id.id,
                    'new_qty': 1,
                }))
        return lines

    def _prepare_operation_lines(self):
        lines = []
        source = self.source_operation_id
        boms = self.bom_ids.sorted('id')
        if self.apply_mode == 'batch':
            boms = boms[:1]
        for bom in boms:
            operation = bom.operation_ids.filtered(
                lambda op: op.name == source.name and op.workcenter_id == source.workcenter_id
            )
            if operation:
                operation = operation[0]
                lines.append(fields.Command.create({
                    'bom_id': bom.id,
                    'bom_display_name': bom.display_name,
                    'operation_id': operation.id,
                    'name': operation.name,
                    'workcenter_id': operation.workcenter_id.id,
                    'time_cycle': operation.time_cycle_manual,
                }))
            else:
                lines.append(fields.Command.create({
                    'bom_id': bom.id,
                    'bom_display_name': bom.display_name,
                    'name': source.name,
                    'workcenter_id': source.workcenter_id.id,
                    'time_cycle': source.time_cycle_manual,
                }))
        return lines

    def _prepare_consumed_operation_lines(self):
        lines = []
        boms = self.bom_ids.sorted('id')
        if self.apply_mode == 'batch':
            boms = boms[:1]
        for bom in boms:
            bom_lines = bom.bom_line_ids.filtered(
                lambda line: line.product_id == self.source_product_id
            )
            for bom_line in bom_lines:
                lines.append(fields.Command.create({
                    'bom_id': bom.id,
                    'bom_line_id': bom_line.id,
                    'bom_display_name': bom.display_name,
                    'new_operation_id': bom_line.operation_id.id,
                }))
        return lines

    def action_apply(self):
        self.ensure_one()
        if self.change_type == 'component':
            self._apply_component_changes()
        elif self.change_type == 'delete_component':
            self._delete_component_changes()
        elif self.change_type == 'operation':
            self._apply_operation_changes()
        else:
            self._apply_consumed_operation_changes()
        return {'type': 'ir.actions.act_window_close'}

    def _apply_component_changes(self):
        lines = self.component_line_ids.sorted(lambda line: (line.bom_id.id or 0, line.id))
        if self.apply_mode == 'batch':
            if not lines:
                return
            template_line = lines[0]
            if not template_line.new_product_id:
                raise UserError(_("A replacement component is required."))
            for bom in self.bom_ids.sorted('id'):
                bom_line = bom.bom_line_ids.filtered(
                    lambda line: line.product_id == self.source_product_id
                )
                if bom_line:
                    bom_line[0].write({
                        'product_id': template_line.new_product_id.id,
                        'product_qty': template_line.new_qty,
                    })
                else:
                    self.env['mrp.bom.line'].create({
                        'bom_id': bom.id,
                        'product_id': template_line.new_product_id.id,
                        'product_qty': template_line.new_qty,
                    })
            return
        for line in lines:
            if not line.bom_id:
                raise UserError(_("Each change line must be linked to a Bill of Materials."))
            if not line.new_product_id:
                raise UserError(_("Each change line must define a replacement component."))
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

    def _delete_component_changes(self):
        lines = self.component_line_ids.sorted(lambda line: (line.bom_id.id or 0, line.id))
        if self.apply_mode == 'batch':
            for bom in self.bom_ids.sorted('id'):
                bom.bom_line_ids.filtered(
                    lambda line: line.product_id == self.source_product_id
                ).unlink()
            return
        if not lines:
            raise UserError(_("No BOM line was found for the selected component."))
        for line in lines:
            if line.bom_line_id:
                line.bom_line_id.unlink()

    def _apply_operation_changes(self):
        lines = self.operation_line_ids.sorted(lambda line: (line.bom_id.id or 0, line.id))
        if self.apply_mode == 'batch':
            if not lines:
                return
            template_line = lines[0]
            source = self.source_operation_id
            for bom in self.bom_ids.sorted('id'):
                operation = bom.operation_ids.filtered(
                    lambda op: op.name == source.name and op.workcenter_id == source.workcenter_id
                )
                vals = {
                    'name': template_line.name,
                    'workcenter_id': template_line.workcenter_id.id,
                    'time_cycle_manual': template_line.time_cycle,
                }
                if operation:
                    operation[0].write(vals)
                else:
                    vals['bom_id'] = bom.id
                    self.env['mrp.routing.workcenter'].create(vals)
            return
        for line in lines:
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

    def _apply_consumed_operation_changes(self):
        lines = self.consumed_operation_line_ids.sorted(lambda line: (line.bom_id.id or 0, line.id))
        if not lines:
            raise UserError(_("No BOM line was found for the selected component."))
        if self.apply_mode == 'batch':
            template_line = lines[0]
            for bom in self.bom_ids.sorted('id'):
                bom_lines = bom.bom_line_ids.filtered(
                    lambda line: line.product_id == self.source_product_id
                )
                bom_lines.write({
                    'operation_id': template_line.new_operation_id.id or False,
                })
            return
        for line in lines:
            if not line.bom_line_id:
                raise UserError(_("Each change line must be linked to a BOM line."))
            line.bom_line_id.write({
                'operation_id': line.new_operation_id.id or False,
            })


class ChangeBomBatchComponentLine(models.TransientModel):
    _name = 'change.bom.batch.component.line'
    _description = 'Change BOM Batch Component Line'

    wizard_id = fields.Many2one('change.bom.batch', required=True, ondelete='cascade')
    bom_id = fields.Many2one('mrp.bom', string="Nomenclature")
    bom_line_id = fields.Many2one('mrp.bom.line', string="Ligne de nomenclature")
    bom_display_name = fields.Char(string="Nomenclature")
    current_product_id = fields.Many2one(
        related='bom_line_id.product_id',
        string="Article actuel",
        readonly=True,
    )
    current_qty = fields.Float(
        related='bom_line_id.product_qty',
        string="Qte actuelle",
        readonly=True,
    )
    new_product_id = fields.Many2one('product.product', string="Nouvel article")
    new_qty = fields.Float(string="Nouvelle quantite")


class ChangeBomBatchOperationLine(models.TransientModel):
    _name = 'change.bom.batch.operation.line'
    _description = 'Change BOM Batch Operation Line'

    wizard_id = fields.Many2one('change.bom.batch', required=True, ondelete='cascade')
    bom_id = fields.Many2one('mrp.bom', string="Nomenclature")
    bom_display_name = fields.Char(string="Nomenclature", required=True)
    operation_id = fields.Many2one('mrp.routing.workcenter', string="Operation")
    name = fields.Char(string="Nom", required=True)
    workcenter_id = fields.Many2one('mrp.workcenter', string="Poste de charge", required=True)
    time_cycle = fields.Float(string="Duree", required=True)


class ChangeBomBatchConsumedOperationLine(models.TransientModel):
    _name = 'change.bom.batch.consumed.operation.line'
    _description = 'Change BOM Batch Consumed Operation Line'

    wizard_id = fields.Many2one('change.bom.batch', required=True, ondelete='cascade')
    bom_id = fields.Many2one('mrp.bom', string="Nomenclature")
    bom_line_id = fields.Many2one('mrp.bom.line', string="Ligne de nomenclature", required=True)
    bom_display_name = fields.Char(string="Nomenclature", required=True)
    current_product_id = fields.Many2one(
        related='bom_line_id.product_id',
        string="Article actuel",
        readonly=True,
    )
    current_qty = fields.Float(
        related='bom_line_id.product_qty',
        string="Qte actuelle",
        readonly=True,
    )
    current_operation_id = fields.Many2one(
        related='bom_line_id.operation_id',
        string="Consomme dans l'operation actuelle",
        readonly=True,
    )
    available_operation_ids = fields.Many2many(
        'mrp.routing.workcenter',
        compute='_compute_available_operation_ids',
    )
    new_operation_id = fields.Many2one(
        'mrp.routing.workcenter',
        string="Nouveau consomme dans l'operation",
    )

    @api.depends('bom_id', 'bom_id.operation_ids')
    def _compute_available_operation_ids(self):
        for line in self:
            line.available_operation_ids = [(6, 0, line.bom_id.operation_ids.ids)]
