from odoo import api, fields, models


class AtheraApprovalCategory(models.Model):
    _inherit = "athera.approval.category"

    kind = fields.Selection(
        selection_add=[("purchase_request", "Purchase Request"), ("purchase_order", "Purchase Order Approval")],
        ondelete={"purchase_request": "set default", "purchase_order": "set default"},
    )

    @api.onchange("kind")
    def _onchange_kind(self):
        super()._onchange_kind()
        if self.kind == "purchase_request":
            self.has_product = "required"
        elif self.kind == "purchase_order":
            self.has_amount = "required"
            self.has_partner = "optional"

    @api.model
    def _po_category(self, order):
        """The active purchase-order approval type that applies to `order`, if any."""
        amount = order.currency_id._convert(
            order.amount_total, order.company_id.currency_id, order.company_id, order.date_order or fields.Date.today()
        )
        categories = self.sudo().search(
            [("kind", "=", "purchase_order"), ("company_id", "in", (order.company_id.id, False))],
            order="trigger_amount desc, sequence",
        )
        return categories.filtered(lambda c: amount >= c.trigger_amount)[:1]
