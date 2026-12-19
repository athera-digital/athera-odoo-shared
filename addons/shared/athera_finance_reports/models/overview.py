from odoo import models


class AtheraFinanceOverview(models.Model):
    _inherit = "athera.finance.overview"

    def _aged(self, xmlid, kind):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(xmlid)
        action["domain"] = [("kind", "=", kind), ("company_id", "child_of", self.company_id.id)]
        return action

    def action_open_receivable(self):
        # The overview's receivable figure opens the aged report instead of plain journal items.
        return self._aged("athera_finance_reports.action_aged_receivable", "receivable")

    def action_open_payable(self):
        return self._aged("athera_finance_reports.action_aged_payable", "payable")
