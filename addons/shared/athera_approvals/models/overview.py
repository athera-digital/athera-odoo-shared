from datetime import datetime, time

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models


class AtheraApprovalOverview(models.Model):
    """One card per company on the Approvals app's home screen (managers)."""

    _name = "athera.approval.overview"
    _description = "Approvals Overview"
    _order = "company_id"

    company_id = fields.Many2one("res.company", required=True, ondelete="cascade", readonly=True)
    pending_count = fields.Integer(string="Waiting", compute="_compute_figures")
    approved_month = fields.Integer(string="Approved This Month", compute="_compute_figures")
    refused_month = fields.Integer(string="Refused This Month", compute="_compute_figures")
    avg_days = fields.Float(string="Average Days to Decide", compute="_compute_figures")

    _company_unique = models.Constraint("UNIQUE(company_id)", "One overview per company.")

    def _month_start(self):
        today = fields.Date.context_today(self)
        return datetime.combine(today.replace(day=1), time.min)

    def _domain(self, state):
        domain = [("company_id", "=", self.company_id.id), ("state", "=", state)]
        if state in ("approved", "refused"):
            domain.append(("date_decided", ">=", self._month_start()))
        return domain

    def _compute_figures(self):
        requests = self.env["athera.approval.request"]
        for rec in self:
            rec.pending_count = requests.search_count(rec._domain("pending"))
            rec.approved_month = requests.search_count(rec._domain("approved"))
            rec.refused_month = requests.search_count(rec._domain("refused"))
            since = rec._month_start() - relativedelta(months=3)
            [[avg]] = requests._read_group(
                [
                    ("company_id", "=", rec.company_id.id),
                    ("state", "in", ("approved", "refused")),
                    ("date_decided", ">=", since),
                ],
                [],
                ["days_to_decide:avg"],
            )
            rec.avg_days = avg or 0.0

    @api.model
    def action_open(self):
        companies = self.env.companies
        existing = self.sudo().search([("company_id", "in", companies.ids)]).company_id
        self.sudo().create([{"company_id": c.id} for c in companies - existing])
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Approvals by Company"),
            "res_model": self._name,
            "view_mode": "kanban",
            "domain": [("company_id", "in", companies.ids)],
            "context": {"create": False},
        }

    def _window(self, name, state):
        return {
            "type": "ir.actions.act_window",
            "name": name,
            "res_model": "athera.approval.request",
            "view_mode": "list,kanban,form,pivot,graph",
            "domain": self._domain(state),
            "context": {"create": False},
        }

    def action_open_pending(self):
        self.ensure_one()
        return self._window(self.env._("Waiting Requests"), "pending")

    def action_open_approved(self):
        self.ensure_one()
        return self._window(self.env._("Approved This Month"), "approved")

    def action_open_refused(self):
        self.ensure_one()
        return self._window(self.env._("Refused This Month"), "refused")

    def overview_figures(self):
        """Key figures per company, for Insight."""
        return [
            {
                "company_id": rec.company_id.id,
                "pending_count": rec.pending_count,
                "approved_month": rec.approved_month,
                "refused_month": rec.refused_month,
                "avg_days": rec.avg_days,
            }
            for rec in self
        ]
