from odoo import fields, models


class AtheraFinanceOverview(models.Model):
    _inherit = "athera.finance.overview"

    followup_count = fields.Integer(string="Customers to Remind", compute="_compute_followup_count")

    def _followup_domain(self):
        return [("company_id", "child_of", self.company_id.id), ("status", "=", "action")]

    def _compute_followup_count(self):
        rows = self.env["athera.followup.partner"]
        for rec in self:
            rec.followup_count = rows.search_count(rec._followup_domain())

    def action_open_followup(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id("athera_account_followup.action_followup_partner")
        action["domain"] = self._followup_domain()
        return action

    def overview_figures(self):
        figures = super().overview_figures()
        by_company = {rec.company_id.id: rec.followup_count for rec in self}
        for figure in figures:
            figure["followup_count"] = by_company.get(figure["company_id"], 0)
        return figures
