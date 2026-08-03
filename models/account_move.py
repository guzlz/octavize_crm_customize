import logging

from dateutil.relativedelta import relativedelta

from odoo import _, fields, models
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)


class AccountMove(models.Model):
    _inherit = 'account.move'

    def _get_protected_vals(self, vals, records):
        """Unprotect delivery_date so users can set it on draft invoices.

        sale_stock protects delivery_date on all writes. We remove that
        protection to allow users to manually set the delivery date
        before posting.
        """
        res = super()._get_protected_vals(vals, records)
        delivery_date_field = self._fields.get('delivery_date')
        if delivery_date_field:
            res = [
                (protected_fields, recs)
                for protected_fields, recs in res
                if delivery_date_field not in protected_fields
            ]
        return res

    def _post(self, soft=True):
        """On invoice posting: validate delivery_date, set commitment_date,
        and trigger procurement for linked SOs.
        """
        # Validate delivery_date before posting
        for invoice in self.filtered(
            lambda m: m.is_invoice(include_receipts=False) and m.delivery_date
        ):
            min_date = fields.Date.today() + relativedelta(weeks=5)
            if invoice.delivery_date < min_date:
                raise ValidationError(
                    _("Delivery date %s on invoice %s is less than 5 weeks from today. "
                      "The minimum delivery date is %s.")
                    % (invoice.delivery_date, invoice.name or _('Draft'), min_date)
                )

        posted = super()._post(soft=soft)

        for invoice in posted.filtered(
            lambda m: m.is_invoice(include_receipts=False)
        ):
            sale_orders = invoice.line_ids.sale_line_ids.order_id
            sale_orders = sale_orders.filtered(lambda so: not so.mo_created)
            for order in sale_orders:
                try:
                    # Set commitment_date from delivery_date or fallback to 5 weeks
                    if invoice.delivery_date:
                        order.commitment_date = fields.Datetime.to_datetime(
                            invoice.delivery_date
                        )
                    else:
                        order.commitment_date = (
                            fields.Datetime.now() + relativedelta(weeks=5)
                        )

                    # Trigger standard procurement for all SO lines.
                    # BOM lines → MOs via _run_manufacture
                    # All lines → single delivery picking (Waiting state)
                    order.order_line._action_launch_stock_rule()

                    order.mo_created = True
                    order.message_post(
                        body=_("Procurement triggered by invoice %s posting.")
                        % invoice.name,
                    )
                except Exception as e:
                    _logger.error(
                        "Failed to trigger procurement for SO %s: %s",
                        order.name, str(e),
                    )
                    order.message_post(
                        body=_("Procurement failed on invoice posting: %s") % str(e),
                    )

        return posted
