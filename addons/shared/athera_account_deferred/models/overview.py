from odoo import fields, models


class AtheraAccountingOverview(models.Model):
    _inherit = "athera.accounting.overview"

    deferred_revenue = fields.Monetary(compute="_compute_deferral_figures")
    deferred_expense = fields.Monetary(compute="_compute_deferral_figures")
    deferral_due_count = fields.Integer(compute="_compute_deferral_figures")

    def _compute_deferral_figures(self):
        deferral = self.env["athera.deferral"]
        for rec in self:
            figures = deferral.overview_figures(rec.company_id)[0]
            rec.deferred_revenue = figures["deferred_revenue"]
            rec.deferred_expense = figures["deferred_expense"]
            rec.deferral_due_count = figures["due_count"]

    def _open_deferrals(self, xmlid, domain):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(xmlid)
        action["domain"] = [("company_id", "=", self.company_id.id)] + domain
        action["context"] = {"create": False}
        return action

    def action_open_deferred_revenue(self):
        return self._open_deferrals(
            "athera_account_deferred.action_deferral_all", [("kind", "=", "revenue"), ("state", "=", "running")]
        )

    def action_open_deferred_expense(self):
        return self._open_deferrals(
            "athera_account_deferred.action_deferral_all", [("kind", "=", "expense"), ("state", "=", "running")]
        )

    def action_open_deferral_due(self):
        return self._open_deferrals(
            "athera_account_deferred.action_deferral_line",
            [("posted", "=", False), ("state", "=", "running"), ("date", "<=", fields.Date.context_today(self))],
        )

    def overview_figures(self):
        figures = super().overview_figures()
        for item, rec in zip(figures, self, strict=True):
            extra = self.env["athera.deferral"].overview_figures(rec.company_id)[0]
            item.update({key: value for key, value in extra.items() if key != "company_id"})
        return figures
