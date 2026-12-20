from datetime import timedelta

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models

FIGURES = (
    "active_count",
    "mrr",
    "arr",
    "new_mrr_month",
    "churn_mrr_month",
    "churn_rate_last_month",
    "unpaid_count",
    "renewal_count",
)


class AtheraRecurringOverview(models.Model):
    """One card per company on the Subscriptions overview."""

    _name = "athera.recurring.overview"
    _description = "Subscriptions Overview"
    _order = "company_id"

    company_id = fields.Many2one("res.company", required=True, ondelete="cascade", readonly=True)
    currency_id = fields.Many2one(related="company_id.currency_id")
    active_count = fields.Integer(string="Active Subscriptions", compute="_compute_figures")
    mrr = fields.Monetary(string="MRR", compute="_compute_figures")
    arr = fields.Monetary(string="ARR", compute="_compute_figures")
    new_mrr_month = fields.Monetary(string="New MRR This Month", compute="_compute_figures")
    churn_mrr_month = fields.Monetary(string="Churned MRR This Month", compute="_compute_figures")
    churn_rate_last_month = fields.Float(string="Churn Rate Last Month (%)", compute="_compute_figures")
    unpaid_count = fields.Integer(string="With Unpaid Invoices", compute="_compute_figures")
    renewal_count = fields.Integer(string="Renewals in 30 Days", compute="_compute_figures")

    _company_unique = models.Constraint("UNIQUE(company_id)", "One overview per company.")

    def _compute_figures(self):
        Order = self.env["sale.order"]
        Log = self.env["athera.recurring.log"]
        today = fields.Date.context_today(self)
        month = today.replace(day=1)
        last_month = month - relativedelta(months=1)
        for rec in self:
            company = [("company_id", "=", rec.company_id.id)]
            running = [*company, ("athera_state", "in", ("in_progress", "paused"))]
            [[count, mrr]] = Order._read_group(running, [], ["__count", "athera_mrr:sum"])
            rec.active_count = count
            rec.mrr = mrr or 0.0
            rec.arr = rec.mrr * 12

            def change(events, start, end, company=company):
                [[total]] = Log._read_group(
                    [*company, ("event", "in", events), ("date", ">=", start), ("date", "<", end)],
                    [],
                    ["mrr_change:sum"],
                )
                return total or 0.0

            next_month = month + relativedelta(months=1)
            rec.new_mrr_month = change(["new"], month, next_month)
            rec.churn_mrr_month = -change(["churn"], month, next_month)
            [[opening]] = Log._read_group([*company, ("date", "<", last_month)], [], ["mrr_change:sum"])
            churned = -change(["churn"], last_month, month)
            rec.churn_rate_last_month = 100.0 * churned / opening if opening else 0.0
            rec.unpaid_count = Order.search_count([*running, ("athera_has_unpaid", "=", True)])
            rec.renewal_count = Order.search_count(
                [*running, ("athera_end_date", ">=", today), ("athera_end_date", "<=", today + timedelta(days=30))]
            )

    @api.model
    def action_open(self):
        companies = self.env.companies
        existing = self.sudo().search([("company_id", "in", companies.ids)]).company_id
        self.sudo().create([{"company_id": c.id} for c in companies - existing])
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Subscriptions by Company"),
            "res_model": self._name,
            "view_mode": "kanban",
            "domain": [("company_id", "in", companies.ids)],
            "context": {"create": False},
        }

    def overview_figures(self):
        """Key figures per company, for Insight."""
        return [{"company_id": rec.company_id.id, **{key: rec[key] for key in FIGURES}} for rec in self]
