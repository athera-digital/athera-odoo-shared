from odoo import api, fields, models


class AtheraApprovalCategory(models.Model):
    _inherit = "athera.approval.category"

    kind = fields.Selection(
        selection_add=[("payment", "Outgoing Payment Approval")], ondelete={"payment": "set default"}
    )
    journal_ids = fields.Many2many(
        "account.journal",
        string="Payment Journals",
        domain="[('type', 'in', ('bank', 'cash', 'credit'))]",
        help="Outgoing payment types: only payments from these journals. Empty: every journal.",
    )

    @api.onchange("kind")
    def _onchange_kind(self):
        super()._onchange_kind()
        if self.kind == "payment":
            self.has_amount = "required"
            self.has_partner = "optional"

    @api.model
    def _payment_category(self, payment):
        """The active outgoing-payment approval type that applies to `payment`, if any."""
        if payment.payment_type != "outbound":
            return self.browse()
        amount = payment.currency_id._convert(
            payment.amount, payment.company_id.currency_id, payment.company_id, payment.date
        )
        categories = self.sudo().search(
            [("kind", "=", "payment"), ("company_id", "in", (payment.company_id.id, False))],
            order="trigger_amount desc, sequence",
        )
        return categories.filtered(
            lambda c: amount >= c.trigger_amount and (not c.journal_ids or payment.journal_id in c.journal_ids)
        )[:1]
