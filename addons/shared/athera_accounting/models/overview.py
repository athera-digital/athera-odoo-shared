from odoo import api, fields, models


class AtheraAccountingOverview(models.Model):
    """One card per company on the Accounting app's home screen."""

    _name = "athera.accounting.overview"
    _description = "Accounting Overview"
    _order = "company_id"

    company_id = fields.Many2one("res.company", required=True, ondelete="cascade", readonly=True)
    currency_id = fields.Many2one(related="company_id.currency_id")
    draft_count = fields.Integer(compute="_compute_counts")
    to_review_count = fields.Integer(compute="_compute_counts")
    anomaly_count = fields.Integer(compute="_compute_counts")
    fiscalyear_lock_date = fields.Date(related="company_id.fiscalyear_lock_date")
    tax_lock_date = fields.Date(related="company_id.tax_lock_date")
    sale_lock_date = fields.Date(related="company_id.sale_lock_date")
    purchase_lock_date = fields.Date(related="company_id.purchase_lock_date")
    hard_lock_date = fields.Date(related="company_id.hard_lock_date")
    current_year_label = fields.Char(compute="_compute_results")
    current_year_result = fields.Monetary(compute="_compute_results")
    prior_year_label = fields.Char(compute="_compute_results")
    prior_year_unallocated = fields.Monetary(compute="_compute_results")

    _company_unique = models.Constraint("UNIQUE(company_id)", "One overview per company.")

    def _move_domain(self, extra):
        self.ensure_one()
        return [("company_id", "child_of", self.company_id.id)] + extra

    _DRAFT = [("state", "=", "draft")]
    _TO_REVIEW = [("state", "=", "posted"), ("review_state", "=", "todo")]
    _ANOMALY = [("review_state", "=", "anomaly")]

    def _compute_counts(self):
        moves = self.env["account.move"]
        for rec in self:
            rec.draft_count = moves.search_count(rec._move_domain(self._DRAFT))
            rec.to_review_count = moves.search_count(rec._move_domain(self._TO_REVIEW))
            rec.anomaly_count = moves.search_count(rec._move_domain(self._ANOMALY))

    def _compute_results(self):
        for rec in self:
            company = rec.company_id
            cur_from, cur_to = company._athera_fiscal_year()
            prev_from, prev_to = company._athera_fiscal_year(-1)
            rec.current_year_label = (
                f"{cur_from.year}" if cur_from.year == cur_to.year else f"{cur_from.year}/{cur_to.year}"
            )
            rec.prior_year_label = (
                f"{prev_from.year}" if prev_from.year == prev_to.year else f"{prev_from.year}/{prev_to.year}"
            )
            rec.current_year_result = company._athera_period_result(cur_from, cur_to)[0]
            result, allocated = company._athera_period_result(prev_from, prev_to)
            rec.prior_year_unallocated = result - allocated

    @api.model
    def action_open(self):
        companies = self.env.companies
        existing = self.sudo().search([("company_id", "in", companies.ids)]).company_id
        self.sudo().create([{"company_id": c.id} for c in companies - existing])
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Accounting Overview"),
            "res_model": self._name,
            "view_mode": "kanban",
            "domain": [("company_id", "in", companies.ids)],
            "context": {"create": False},
        }

    def _open_moves(self, name, extra):
        return {
            "type": "ir.actions.act_window",
            "name": name,
            "res_model": "account.move",
            "view_mode": "list,form,pivot,graph",
            "domain": self._move_domain(extra),
            "context": {"create": False},
        }

    def action_open_drafts(self):
        return self._open_moves(self.env._("Draft Entries"), self._DRAFT)

    def action_open_to_review(self):
        return self._open_moves(self.env._("Entries to Review"), self._TO_REVIEW)

    def action_open_anomalies(self):
        return self._open_moves(self.env._("Anomalies"), self._ANOMALY)

    def action_open_result_graph(self):
        self.ensure_one()
        date_from, date_to = self.company_id._athera_fiscal_year()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Profit and Loss Items %s", self.current_year_label),
            "res_model": "account.move.line",
            "view_mode": "graph,pivot,list",
            "domain": [
                ("company_id", "child_of", self.company_id.id),
                ("parent_state", "=", "posted"),
                ("account_id.internal_group", "in", ("income", "expense")),
                ("date", ">=", date_from),
                ("date", "<=", date_to),
            ],
            "context": {"group_by": ["date:month"], "graph_measure": "balance", "create": False},
        }

    def action_open_lock_wizard(self):
        return self.env["athera.accounting.lock.wizard"].with_company(self.company_id).action_open()

    def action_open_allocation_wizard(self):
        return self.env["athera.accounting.allocation.wizard"].with_company(self.company_id).action_open()

    def overview_figures(self):
        """Key figures for dashboards outside Odoo (e.g. Insight), one dict per company."""
        return [
            {
                "company_id": rec.company_id.id,
                "draft_count": rec.draft_count,
                "to_review_count": rec.to_review_count,
                "anomaly_count": rec.anomaly_count,
                "current_year_result": rec.current_year_result,
                "prior_year_unallocated": rec.prior_year_unallocated,
                "fiscalyear_lock_date": rec.fiscalyear_lock_date and rec.fiscalyear_lock_date.isoformat(),
            }
            for rec in self
        ]
