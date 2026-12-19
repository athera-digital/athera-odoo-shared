from dateutil.relativedelta import relativedelta

from odoo import fields, models
from odoo.exceptions import UserError


class AtheraBudgetGenerate(models.TransientModel):
    _name = "athera.budget.generate"
    _description = "Fill Monthly Budget Lines"

    budget_id = fields.Many2one("athera.budget", required=True, ondelete="cascade")
    company_id = fields.Many2one(related="budget_id.company_id")
    currency_id = fields.Many2one(related="company_id.currency_id")
    account_ids = fields.Many2many("account.account", string="Accounts", check_company=True)
    analytic_account_ids = fields.Many2many("account.analytic.account", string="Analytic Accounts", check_company=True)
    amount = fields.Monetary(
        string="Total per Target",
        required=True,
        help="Total for the whole budget period, per account (× analytic account), split evenly over the months.",
    )

    def _months(self):
        budget = self.budget_id
        start = budget.date_from.replace(day=1)
        months = []
        while start <= budget.date_to:
            end = start + relativedelta(months=1, days=-1)
            months.append((max(start, budget.date_from), min(end, budget.date_to)))
            start = end + relativedelta(days=1)
        return months

    def _targets(self):
        accounts = self.account_ids or [self.env["account.account"]]
        analytics = self.analytic_account_ids or [self.env["account.analytic.account"]]
        return [(account, analytic) for account in accounts for analytic in analytics]

    def action_generate(self):
        self.ensure_one()
        if not (self.account_ids or self.analytic_account_ids):
            raise UserError(self.env._("Choose at least one account or analytic account."))
        if self.amount <= 0:
            raise UserError(self.env._("The total must be positive."))
        months = self._months()
        share = self.currency_id.round(self.amount / len(months))
        amounts = [share] * (len(months) - 1) + [self.currency_id.round(self.amount - share * (len(months) - 1))]
        self.env["athera.budget.line"].create(
            [
                {
                    "budget_id": self.budget_id.id,
                    "account_id": account.id,
                    "analytic_account_id": analytic.id,
                    "date_from": start,
                    "date_to": end,
                    "planned_amount": amount,
                }
                for account, analytic in self._targets()
                for (start, end), amount in zip(months, amounts, strict=True)
            ]
        )
        return {"type": "ir.actions.act_window_close"}
