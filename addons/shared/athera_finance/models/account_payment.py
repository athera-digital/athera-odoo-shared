from odoo import models


class AccountPayment(models.Model):
    _inherit = "account.payment"

    def action_open_paired_payment(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Transfer Pair"),
            "res_model": "account.payment",
            "res_id": self.paired_internal_transfer_payment_id.id,
            "view_mode": "form",
        }
