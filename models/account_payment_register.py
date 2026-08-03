from odoo import models


class AccountPaymentRegister(models.TransientModel):
    _inherit = 'account.payment.register'

    # Payment no longer triggers manufacturing workflow.
    # Procurement is triggered on invoice posting (see account_move.py).
