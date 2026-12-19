from odoo import api, fields, models


class AtheraBudgetOverview(models.Model):
    """One card per company on the Budget app's home screen."""

    _name = "athera.budget.overview"
    _description = "Budget Overview"
    _order = "company_id"

    company_id = fields.Many2one("res.company", required=True, ondelete="cascade", readonly=True)
    currency_id = fields.Many2one(related="company_id.currency_id")
    open_count = fields.Integer(string="Approved Budgets", compute="_compute_figures")
    draft_count = fields.Integer(string="Draft Budgets", compute="_compute_figures")
    planned_year = fields.Monetary(string="Planned This Fiscal Year", compute="_compute_figures")
    actual_year = fields.Monetary(string="Actual This Fiscal Year", compute="_compute_figures")
    used_percent = fields.Float(string="Used (%)", compute="_compute_figures")
    overspent_count = fields.Integer(string="Overspent Lines", compute="_compute_figures")

    _company_unique = models.Constraint("UNIQUE(company_id)", "One overview per company.")

    def _budget_domain(self, state):
        return [("company_id", "=", self.company_id.id), ("state", "=", state)]

    def _year_line_domain(self):
        year = self.company_id.compute_fiscalyear_dates(fields.Date.context_today(self))
        return [
            ("company_id", "=", self.company_id.id),
            ("budget_state", "in", ("open", "done")),
            ("date_to", ">=", year["date_from"]),
            ("date_from", "<=", year["date_to"]),
        ]

    def _overspent_domain(self):
        return [("company_id", "=", self.company_id.id), ("budget_state", "=", "open"), ("overspent", "=", True)]

    def _compute_figures(self):
        budgets = self.env["athera.budget"]
        lines = self.env["athera.budget.line"]
        for rec in self:
            [[planned, actual]] = lines._read_group(
                rec._year_line_domain(), [], ["planned_amount:sum", "actual_amount:sum"]
            )
            rec.open_count = budgets.search_count(rec._budget_domain("open"))
            rec.draft_count = budgets.search_count(rec._budget_domain("draft"))
            rec.planned_year = planned or 0.0
            rec.actual_year = actual or 0.0
            rec.used_percent = planned and 100.0 * (actual or 0.0) / planned
            rec.overspent_count = lines.search_count(rec._overspent_domain())

    @api.model
    def action_open(self):
        self.env["athera.budget"]._refresh_open()
        companies = self.env.companies
        existing = self.sudo().search([("company_id", "in", companies.ids)]).company_id
        self.sudo().create([{"company_id": c.id} for c in companies - existing])
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Budget Overview"),
            "res_model": self._name,
            "view_mode": "kanban",
            "domain": [("company_id", "in", companies.ids)],
            "context": {"create": False},
        }

    def _window(self, name, model, domain, view_mode):
        return {
            "type": "ir.actions.act_window",
            "name": name,
            "res_model": model,
            "view_mode": view_mode,
            "domain": domain,
            "context": {"create": False},
        }

    def action_open_open(self):
        self.ensure_one()
        return self._window(
            self.env._("Approved Budgets"), "athera.budget", self._budget_domain("open"), "list,kanban,form"
        )

    def action_open_draft(self):
        self.ensure_one()
        return self._window(self.env._("Draft Budgets"), "athera.budget", self._budget_domain("draft"), "list,form")

    def action_open_year(self):
        self.ensure_one()
        return self._window(
            self.env._("Budget This Fiscal Year"), "athera.budget.line", self._year_line_domain(), "pivot,graph,list"
        )

    def action_open_overspent(self):
        self.ensure_one()
        return self._window(
            self.env._("Overspent Lines"), "athera.budget.line", self._overspent_domain(), "list,pivot,graph"
        )

    def overview_figures(self):
        """Key figures per company, for Insight."""
        return [
            {
                "company_id": rec.company_id.id,
                "open_count": rec.open_count,
                "draft_count": rec.draft_count,
                "planned_year": rec.planned_year,
                "actual_year": rec.actual_year,
                "used_percent": rec.used_percent,
                "overspent_count": rec.overspent_count,
            }
            for rec in self
        ]
