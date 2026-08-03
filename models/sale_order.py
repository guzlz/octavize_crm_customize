import logging

from odoo import _, api, fields, models

_logger = logging.getLogger(__name__)


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    mo_created = fields.Boolean(default=False)

    def _action_confirm(self):
        """Suppress standard procurement and auto-create draft invoice on SO confirmation.

        All procurement (manufacturing + delivery) is deferred until
        the invoice is posted (see account_move.py override).
        """
        self = self.with_context(skip_procurement=True)
        result = super()._action_confirm()

        for order in self:
            try:
                order._grev_auto_create_invoice()
            except Exception as e:
                _logger.error(
                    "Failed to auto-create invoice for SO %s: %s",
                    order.name, str(e),
                )
                order.message_post(
                    body=_("Auto-invoice creation failed: %s") % str(e),
                )
        return result

    def _grev_auto_create_invoice(self):
        """Create a DRAFT invoice for the confirmed SO.

        The invoice is NOT posted automatically. The user must manually
        confirm (post) the invoice, which then triggers procurement
        for all lines (MOs for BOM lines, deliveries for all).
        """
        self.ensure_one()
        self._force_lines_to_invoice_policy_order()
        invoices = self.with_context(
            raise_if_nothing_to_invoice=False,
        )._create_invoices(grouped=False, final=False)
        if not invoices:
            self.message_post(body=_("No invoiceable lines found. Invoice not created."))
            return
        self.message_post(
            body=_("Draft invoice auto-created upon SO confirmation.")
        )

    def _prepare_invoice(self):
        result = super()._prepare_invoice()
        result['delivery_date'] = self.commitment_date
        return result