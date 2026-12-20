from odoo import api, fields, models


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    athera_subscription_id = fields.Many2one(
        "sale.order", string="Subscription", index="btree_not_null", copy=False, readonly=True
    )
    athera_period_start = fields.Date(string="Period Start", copy=False, readonly=True)
    athera_period_end = fields.Date(string="Period End", copy=False, readonly=True)


class AccountMove(models.Model):
    _inherit = "account.move"

    athera_subscription_id = fields.Many2one(
        "sale.order", string="Subscription", compute="_compute_athera_subscription", store=True, index="btree_not_null"
    )

    @api.depends("invoice_line_ids.athera_subscription_id")
    def _compute_athera_subscription(self):
        for move in self:
            move.athera_subscription_id = move.invoice_line_ids.athera_subscription_id[:1]

    def action_open_athera_subscription(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": "sale.order",
            "res_id": self.athera_subscription_id.id,
            "view_mode": "form",
        }
