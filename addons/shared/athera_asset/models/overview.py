from datetime import date

from odoo import api, fields, models

from .depreciation import fiscal_year, month_index


class AtheraAssetOverview(models.Model):
    """One card per company on the Assets app's home screen."""

    _name = "athera.asset.overview"
    _description = "Assets Overview"
    _order = "company_id"

    company_id = fields.Many2one("res.company", required=True, ondelete="cascade", readonly=True)
    currency_id = fields.Many2one(related="company_id.currency_id")
    running_count = fields.Integer(string="Running Assets", compute="_compute_figures")
    gross_value = fields.Monetary(compute="_compute_figures")
    book_value = fields.Monetary(compute="_compute_figures")
    depreciation_month = fields.Monetary(string="Depreciation This Month", compute="_compute_figures")
    depreciation_year = fields.Monetary(string="Depreciation This Fiscal Year", compute="_compute_figures")
    due_count = fields.Integer(string="Lines Due, Not Posted", compute="_compute_figures")
    draft_bill_count = fields.Integer(string="Draft Assets from Bills", compute="_compute_figures")

    _company_unique = models.Constraint("UNIQUE(company_id)", "One overview per company.")

    def _running_domain(self):
        return [("company_id", "=", self.company_id.id), ("state", "=", "running")]

    def _due_domain(self):
        return [
            ("company_id", "=", self.company_id.id),
            ("posted", "=", False),
            ("date", "<=", fields.Date.context_today(self)),
            ("asset_id.state", "=", "running"),
        ]

    def _draft_bill_domain(self):
        return [("company_id", "=", self.company_id.id), ("state", "=", "draft"), ("bill_move_id", "!=", False)]

    def _year_start(self):
        today = fields.Date.context_today(self)
        last = int(self.company_id.fiscalyear_last_month)
        year = fiscal_year(month_index(today), last)
        return date(year - 1, last + 1, 1) if last < 12 else date(year, 1, 1)

    def _compute_figures(self):
        assets = self.env["athera.asset"]
        lines = self.env["athera.asset.line"]
        for rec in self:
            [[count, gross, book]] = assets._read_group(
                rec._running_domain(), [], ["__count", "value:sum", "book_value:sum"]
            )
            today = fields.Date.context_today(self)
            company = [("company_id", "=", rec.company_id.id)]
            [[month]] = lines._read_group(
                company + [("date", ">=", today.replace(day=1)), ("date", "<", rec._next_month(today))],
                [],
                ["amount:sum"],
            )
            [[year]] = lines._read_group(
                company + [("date", ">=", rec._year_start()), ("date", "<=", today), ("posted", "=", True)],
                [],
                ["amount:sum"],
            )
            rec.running_count = count
            rec.gross_value = gross or 0.0
            rec.book_value = book or 0.0
            rec.depreciation_month = month or 0.0
            rec.depreciation_year = year or 0.0
            rec.due_count = lines.search_count(rec._due_domain())
            rec.draft_bill_count = assets.search_count(rec._draft_bill_domain())

    @staticmethod
    def _next_month(day):
        return date(day.year + (day.month == 12), day.month % 12 + 1, 1)

    @api.model
    def action_open(self):
        companies = self.env.companies
        existing = self.sudo().search([("company_id", "in", companies.ids)]).company_id
        self.sudo().create([{"company_id": c.id} for c in companies - existing])
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Assets Overview"),
            "res_model": self._name,
            "view_mode": "kanban",
            "domain": [("company_id", "in", companies.ids)],
            "context": {"create": False},
        }

    def _window(self, name, model, domain, view_mode="list,form,pivot,graph"):
        return {
            "type": "ir.actions.act_window",
            "name": name,
            "res_model": model,
            "view_mode": view_mode,
            "domain": domain,
            "context": {"create": False},
        }

    def action_open_running(self):
        self.ensure_one()
        return self._window(self.env._("Running Assets"), "athera.asset", self._running_domain())

    def action_open_due(self):
        self.ensure_one()
        return self._window(self.env._("Depreciation Due"), "athera.asset.line", self._due_domain(), "list,pivot,graph")

    def action_open_draft_bill(self):
        self.ensure_one()
        return self._window(self.env._("Draft Assets from Bills"), "athera.asset", self._draft_bill_domain())

    def action_post_due(self):
        self.ensure_one()
        self.env["athera.asset"]._check_group()
        self.env["athera.asset.line"].search(self._due_domain())._post()
        return True

    def overview_figures(self):
        """Key figures per company, for Insight."""
        return [
            {
                "company_id": rec.company_id.id,
                "running_count": rec.running_count,
                "gross_value": rec.gross_value,
                "book_value": rec.book_value,
                "depreciation_month": rec.depreciation_month,
                "depreciation_year": rec.depreciation_year,
                "due_count": rec.due_count,
                "draft_bill_count": rec.draft_bill_count,
            }
            for rec in self
        ]
