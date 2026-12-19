from datetime import datetime, time

from odoo import api, fields, models


class AtheraHelpdeskOverview(models.Model):
    """One card per company on the Helpdesk overview (managers)."""

    _name = "athera.helpdesk.overview"
    _description = "Helpdesk Overview"
    _order = "company_id"

    company_id = fields.Many2one("res.company", required=True, ondelete="cascade", readonly=True)
    open_count = fields.Integer(string="Open", compute="_compute_figures")
    closed_month = fields.Integer(string="Closed This Month", compute="_compute_figures")
    sla_success_rate = fields.Float(string="SLA Met This Month (%)", compute="_compute_figures")
    avg_first_response = fields.Float(string="Average Working Hours to First Response", compute="_compute_figures")
    avg_close = fields.Float(string="Average Working Hours to Close", compute="_compute_figures")

    _company_unique = models.Constraint("UNIQUE(company_id)", "One overview per company.")

    def _month_start(self):
        return datetime.combine(fields.Date.context_today(self).replace(day=1), time.min)

    def _compute_figures(self):
        Ticket = self.env["athera.helpdesk.ticket"]
        Status = self.env["athera.helpdesk.sla.status"]
        for rec in self:
            company = [("company_id", "=", rec.company_id.id)]
            month = rec._month_start()
            rec.open_count = Ticket.search_count([*company, ("is_closed", "=", False)])
            closed = [*company, ("is_closed", "=", True), ("date_closed", ">=", month)]
            rec.closed_month = Ticket.search_count(closed)
            decided = Status.search(
                [
                    *company,
                    "|",
                    ("date_reached", ">=", month),
                    "&",
                    ("status", "=", "failed"),
                    ("deadline", ">=", month),
                ]
            )
            reached = decided.filtered(lambda s: s.status == "reached")
            rec.sla_success_rate = 100.0 * len(reached) / len(decided) if decided else 0.0
            [[first]] = Ticket._read_group(
                [*company, ("date_first_response", ">=", month)], [], ["hours_first_response:avg"]
            )
            [[close]] = Ticket._read_group(closed, [], ["hours_close:avg"])
            rec.avg_first_response = first or 0.0
            rec.avg_close = close or 0.0

    @api.model
    def action_open(self):
        companies = self.env.companies
        existing = self.sudo().search([("company_id", "in", companies.ids)]).company_id
        self.sudo().create([{"company_id": c.id} for c in companies - existing])
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Helpdesk by Company"),
            "res_model": self._name,
            "view_mode": "kanban",
            "domain": [("company_id", "in", companies.ids)],
            "context": {"create": False},
        }

    def overview_figures(self):
        """Key figures per company, for Insight."""
        return [
            {
                "company_id": rec.company_id.id,
                "open_count": rec.open_count,
                "closed_month": rec.closed_month,
                "sla_success_rate": rec.sla_success_rate,
                "avg_first_response": rec.avg_first_response,
                "avg_close": rec.avg_close,
            }
            for rec in self
        ]
