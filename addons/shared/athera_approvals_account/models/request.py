from odoo import fields, models


class AtheraApprovalRequest(models.Model):
    _inherit = "athera.approval.request"

    payment_id = fields.Many2one("account.payment", string="Payment", readonly=True, copy=False, index="btree_not_null")

    def _on_approved(self):
        super()._on_approved()
        for rec in self.filtered("payment_id"):
            rec.payment_id.sudo().message_post(
                body=self.env._("Approved through %(name)s: the payment can be confirmed.", name=rec.name)
            )

    def _on_refused(self):
        super()._on_refused()
        for rec in self.filtered("payment_id"):
            rec.payment_id.sudo().message_post(
                body=self.env._("Approval %(name)s refused: %(reason)s", name=rec.name, reason=rec.refuse_reason)
            )

    def action_open_payment(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Payment"),
            "res_model": "account.payment",
            "view_mode": "form",
            "res_id": self.payment_id.id,
        }
