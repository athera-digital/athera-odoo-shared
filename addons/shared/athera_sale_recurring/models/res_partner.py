from odoo import fields, models


class ResPartner(models.Model):
    _inherit = "res.partner"

    athera_subscription_count = fields.Integer(string="Subscriptions", compute="_compute_athera_subscriptions")
    athera_subscription_mrr = fields.Monetary(
        string="Subscription MRR", compute="_compute_athera_subscriptions", currency_field="athera_mrr_currency_id"
    )
    athera_mrr_currency_id = fields.Many2one("res.currency", compute="_compute_athera_subscriptions")

    def _athera_subscription_domain(self):
        return [
            ("partner_id", "child_of", self.commercial_partner_id.ids),
            ("athera_state", "in", ("in_progress", "paused")),
        ]

    def _compute_athera_subscriptions(self):
        Order = self.env["sale.order"]
        for partner in self:
            [[count, mrr]] = Order._read_group(partner._athera_subscription_domain(), [], ["__count", "athera_mrr:sum"])
            partner.athera_subscription_count = count
            partner.athera_subscription_mrr = mrr or 0.0
            partner.athera_mrr_currency_id = self.env.company.currency_id

    def action_view_athera_subscriptions(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id("athera_sale_recurring.action_subscriptions")
        action["domain"] = self._athera_subscription_domain()
        return action
