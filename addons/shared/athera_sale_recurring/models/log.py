from odoo import fields, models

EVENTS = [
    ("new", "New"),
    ("expansion", "Expansion"),
    ("contraction", "Contraction"),
    ("churn", "Churn"),
    ("renewal", "Renewal"),
    ("pause", "Paused"),
    ("resume", "Resumed"),
]


class AtheraRecurringLog(models.Model):
    """One row per MRR event of a subscription. Reports sum `mrr_change`, so past MRR survives line edits."""

    _name = "athera.recurring.log"
    _description = "Subscription MRR Log"
    _order = "date desc, id desc"

    order_id = fields.Many2one("sale.order", string="Subscription", required=True, ondelete="cascade", index=True)
    company_id = fields.Many2one(related="order_id.company_id", store=True, index=True)
    partner_id = fields.Many2one(related="order_id.partner_id", store=True, string="Customer")
    plan_id = fields.Many2one(related="order_id.athera_plan_id", store=True, string="Plan")
    user_id = fields.Many2one(related="order_id.user_id", store=True, string="Salesperson")
    currency_id = fields.Many2one(related="company_id.currency_id", string="Currency")
    date = fields.Date(required=True, index=True)
    event = fields.Selection(EVENTS, required=True)
    mrr_change = fields.Monetary(string="MRR Change")
    mrr_after = fields.Monetary(string="MRR After")
