from odoo import fields, models


class AccountAnalyticAccount(models.Model):
    _inherit = "account.analytic.account"

    athera_budget_line_count = fields.Integer(string="Budget Lines", compute="_compute_athera_budget_line_count")

    def _compute_athera_budget_line_count(self):
        counts = dict(
            self.env["athera.budget.line"]._read_group(
                [("analytic_account_id", "in", self.ids)], ["analytic_account_id"], ["__count"]
            )
        )
        for account in self:
            account.athera_budget_line_count = counts.get(account, 0)

    def action_open_athera_budget_lines(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Budget Lines"),
            "res_model": "athera.budget.line",
            "view_mode": "list,pivot,graph,form",
            "domain": [("analytic_account_id", "=", self.id)],
            "context": {"create": False},
        }
