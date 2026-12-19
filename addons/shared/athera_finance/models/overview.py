from odoo import api, fields, models

PAYMENT_DONE = ("draft", "canceled", "rejected")


class AtheraFinanceOverview(models.Model):
    """One card per company on the Finance app's home screen."""

    _name = "athera.finance.overview"
    _description = "Finance Overview"
    _order = "company_id"

    company_id = fields.Many2one("res.company", required=True, ondelete="cascade", readonly=True)
    currency_id = fields.Many2one(related="company_id.currency_id")
    cash_balance = fields.Monetary(string="Cash and Bank", compute="_compute_figures")
    unreconciled_count = fields.Integer(string="Bank Transactions to Reconcile", compute="_compute_figures")
    draft_payment_count = fields.Integer(string="Draft Payments", compute="_compute_figures")
    unmatched_payment_count = fields.Integer(string="Payments Not Matched", compute="_compute_figures")
    receivable_open = fields.Monetary(string="Open Receivable", compute="_compute_figures")
    payable_open = fields.Monetary(string="Open Payable", compute="_compute_figures")

    _company_unique = models.Constraint("UNIQUE(company_id)", "One overview per company.")

    def _company_domain(self):
        self.ensure_one()
        return [("company_id", "child_of", self.company_id.id)]

    def _liquidity_journals(self):
        return self.env["account.journal"].search(self._company_domain() + [("type", "in", ("bank", "cash"))])

    def _unreconciled_domain(self):
        return self._company_domain() + [("is_reconciled", "=", False), ("journal_id.type", "in", ("bank", "cash"))]

    def _draft_payment_domain(self):
        return self._company_domain() + [("state", "=", "draft")]

    def _unmatched_payment_domain(self):
        return self._company_domain() + [("is_matched", "=", False), ("state", "not in", PAYMENT_DONE)]

    def _open_lines_domain(self, account_type):
        return self._company_domain() + [
            ("parent_state", "=", "posted"),
            ("account_id.account_type", "=", account_type),
            ("reconciled", "=", False),
        ]

    def _compute_figures(self):
        lines = self.env["account.move.line"]
        for rec in self:
            accounts = rec._liquidity_journals().default_account_id
            [[cash]] = lines._read_group(
                rec._company_domain() + [("parent_state", "=", "posted"), ("account_id", "in", accounts.ids)],
                [],
                ["balance:sum"],
            )
            [[receivable]] = lines._read_group(rec._open_lines_domain("asset_receivable"), [], ["amount_residual:sum"])
            [[payable]] = lines._read_group(rec._open_lines_domain("liability_payable"), [], ["amount_residual:sum"])
            rec.cash_balance = cash or 0.0
            rec.receivable_open = receivable or 0.0
            rec.payable_open = -(payable or 0.0)
            rec.unreconciled_count = self.env["account.bank.statement.line"].search_count(rec._unreconciled_domain())
            rec.draft_payment_count = self.env["account.payment"].search_count(rec._draft_payment_domain())
            rec.unmatched_payment_count = self.env["account.payment"].search_count(rec._unmatched_payment_domain())

    @api.model
    def action_open(self):
        companies = self.env.companies
        existing = self.sudo().search([("company_id", "in", companies.ids)]).company_id
        self.sudo().create([{"company_id": c.id} for c in companies - existing])
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Finance Overview"),
            "res_model": self._name,
            "view_mode": "kanban",
            "domain": [("company_id", "in", companies.ids)],
            "context": {"create": False},
        }

    def _window(self, name, model, domain, view_mode="list,form,pivot,graph", **extra):
        return {
            "type": "ir.actions.act_window",
            "name": name,
            "res_model": model,
            "view_mode": view_mode,
            "domain": domain,
            "context": {"create": False},
            **extra,
        }

    def action_open_unreconciled(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id("athera_finance.action_bank_transactions")
        action["domain"] = self._unreconciled_domain()
        return action

    def action_open_draft_payments(self):
        return self._window(self.env._("Draft Payments"), "account.payment", self._draft_payment_domain())

    def action_open_unmatched_payments(self):
        return self._window(self.env._("Payments Not Matched"), "account.payment", self._unmatched_payment_domain())

    def action_open_receivable(self):
        return self._window(
            self.env._("Open Receivable"),
            "account.move.line",
            self._open_lines_domain("asset_receivable"),
            "list,pivot,graph",
        )

    def action_open_payable(self):
        return self._window(
            self.env._("Open Payable"),
            "account.move.line",
            self._open_lines_domain("liability_payable"),
            "list,pivot,graph",
        )

    def action_open_bank_dashboard(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id("account.open_account_journal_dashboard_kanban")
        action["domain"] = self._company_domain() + [("type", "in", ("bank", "cash"))]
        return action

    def action_open_transfer(self):
        return self.env["athera.finance.transfer.wizard"].with_company(self.company_id).action_open()

    def action_open_import(self):
        return self.env["ir.actions.act_window"]._for_xml_id(
            "athera_bank_statement_import.action_athera_bank_statement_import_wizard"
        )

    def overview_figures(self):
        """Key figures for dashboards outside Odoo (e.g. Insight), one dict per company."""
        return [
            {
                "company_id": rec.company_id.id,
                "cash_balance": rec.cash_balance,
                "unreconciled_count": rec.unreconciled_count,
                "draft_payment_count": rec.draft_payment_count,
                "unmatched_payment_count": rec.unmatched_payment_count,
                "receivable_open": rec.receivable_open,
                "payable_open": rec.payable_open,
            }
            for rec in self
        ]
