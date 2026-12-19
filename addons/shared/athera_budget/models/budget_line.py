from collections import defaultdict

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

LOCKED_OK = {"actual_amount", "theoretical_amount"}


class AtheraBudgetLine(models.Model):
    _name = "athera.budget.line"
    _description = "Budget Line"
    _order = "budget_id, date_from, account_id, analytic_account_id, id"
    _check_company_auto = True

    budget_id = fields.Many2one("athera.budget", required=True, ondelete="cascade", index=True)
    company_id = fields.Many2one(related="budget_id.company_id", store=True, index=True)
    currency_id = fields.Many2one(related="company_id.currency_id")
    budget_state = fields.Selection(related="budget_id.state", store=True, string="Budget Status")
    account_id = fields.Many2one(
        "account.account", string="Account", check_company=True, index=True, domain="[('active', '=', True)]"
    )
    analytic_account_id = fields.Many2one(
        "account.analytic.account", string="Analytic Account", check_company=True, index=True
    )
    date_from = fields.Date(
        string="Start Date",
        required=True,
        compute="_compute_dates",
        store=True,
        readonly=False,
        precompute=True,
    )
    date_to = fields.Date(
        string="End Date", required=True, compute="_compute_dates", store=True, readonly=False, precompute=True
    )
    line_type = fields.Selection(
        [("expense", "Expense"), ("revenue", "Revenue")],
        string="Type",
        required=True,
        compute="_compute_line_type",
        store=True,
        readonly=False,
        precompute=True,
    )
    planned_amount = fields.Monetary(string="Planned")
    actual_amount = fields.Monetary(string="Actual", readonly=True, copy=False)
    theoretical_amount = fields.Monetary(
        string="Theoretical",
        readonly=True,
        copy=False,
        help="Planned amount pro rata to the days elapsed in the line's period (at the last refresh).",
    )
    variance = fields.Monetary(compute="_compute_variance", store=True, help="Planned − actual.")
    achievement = fields.Float(string="Achievement (%)", compute="_compute_variance", store=True, aggregator=None)
    overspent = fields.Boolean(
        compute="_compute_variance",
        store=True,
        help="Expense above plan, or revenue below plan after the period ended.",
    )

    _planned_positive = models.Constraint("CHECK(planned_amount >= 0)", "The planned amount cannot be negative.")
    _date_check = models.Constraint("CHECK(date_from <= date_to)", "The start date must be before the end date.")
    _target_required = models.Constraint(
        "CHECK(account_id IS NOT NULL OR analytic_account_id IS NOT NULL)",
        "A budget line needs an account or an analytic account.",
    )

    @api.depends("budget_id")
    def _compute_dates(self):
        for line in self:
            line.date_from = line.date_from or line.budget_id.date_from
            line.date_to = line.date_to or line.budget_id.date_to

    @api.depends("account_id")
    def _compute_line_type(self):
        for line in self:
            line.line_type = "revenue" if line.account_id.internal_group == "income" else "expense"

    @api.depends("planned_amount", "actual_amount", "line_type", "date_to")
    def _compute_variance(self):
        today = fields.Date.context_today(self)
        for line in self:
            line.variance = line.planned_amount - line.actual_amount
            line.achievement = line.planned_amount and 100.0 * line.actual_amount / line.planned_amount
            if line.line_type == "expense":
                line.overspent = line.actual_amount > line.planned_amount
            else:
                line.overspent = line.date_to < today and line.actual_amount < line.planned_amount

    @api.depends("account_id", "analytic_account_id", "date_from", "date_to")
    def _compute_display_name(self):
        for line in self:
            target = " / ".join(filter(None, [line.account_id.display_name, line.analytic_account_id.display_name]))
            line.display_name = f"{target} ({line.date_from} – {line.date_to})"

    @api.constrains("date_from", "date_to", "budget_id")
    def _check_period(self):
        for line in self:
            if line.date_from < line.budget_id.date_from or line.date_to > line.budget_id.date_to:
                raise ValidationError(self.env._("Budget lines must lie inside the budget period."))

    # Lines are editable only while the budget is a draft
    def _check_editable(self, budgets):
        if budgets.filtered(lambda b: b.state != "draft"):
            raise UserError(self.env._("Budget lines can only be changed while the budget is a draft."))

    @api.model_create_multi
    def create(self, vals_list):
        budgets = self.env["athera.budget"].browse({v.get("budget_id") for v in vals_list if v.get("budget_id")})
        self._check_editable(budgets)
        return super().create(vals_list)

    def write(self, vals):
        if not set(vals) <= LOCKED_OK:
            self._check_editable(self.budget_id)
            if "budget_id" in vals:
                self._check_editable(self.env["athera.budget"].browse(vals["budget_id"]))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_only_draft(self):
        self._check_editable(self.budget_id)

    # Actuals
    def _refresh_actual(self):
        """Recompute actual and theoretical amounts: one grouped query per company and source."""
        today = fields.Date.context_today(self)
        for company, lines in self.grouped("company_id").items():
            start, end = min(lines.mapped("date_from")), max(lines.mapped("date_to"))
            by_account = lines.filtered(lambda line: not line.analytic_account_id)
            totals = {}
            if by_account:
                totals.update(by_account._account_totals(company, start, end))
            by_analytic = lines - by_account
            if by_analytic:
                totals.update(by_analytic._analytic_totals(company, start, end))
            for line in lines:
                actual = totals.get(line.id, 0.0)
                vals = {
                    "actual_amount": company.currency_id.round(actual),
                    "theoretical_amount": line._theoretical(today),
                }
                if any(line[f] != v for f, v in vals.items()):
                    line.sudo().write(vals)

    def _theoretical(self, today):
        if today < self.date_from:
            return 0.0
        if today >= self.date_to:
            return self.planned_amount
        days = (self.date_to - self.date_from).days + 1
        elapsed = (today - self.date_from).days + 1
        return self.currency_id.round(self.planned_amount * elapsed / days)

    def _account_totals(self, company, start, end):
        groups = (
            self.env["account.move.line"]
            .sudo()
            ._read_group(
                [
                    ("company_id", "=", company.id),
                    ("parent_state", "=", "posted"),
                    ("account_id", "in", self.account_id.ids),
                    ("date", ">=", start),
                    ("date", "<=", end),
                ],
                ["account_id", "date:day"],
                ["balance:sum"],
            )
        )
        per_account = defaultdict(list)
        for account, day, balance in groups:
            per_account[account.id].append((day, balance))
        totals = {}
        for line in self:
            balance = sum(b for day, b in per_account[line.account_id.id] if line.date_from <= day <= line.date_to)
            totals[line.id] = -balance if line.line_type == "revenue" else balance
        return totals

    def _analytic_totals(self, company, start, end):
        analytic_line = self.env["account.analytic.line"].sudo()
        totals = {}
        for plan, lines in self.grouped(lambda line: line.analytic_account_id.plan_id).items():
            column = plan._column_name()
            groups = analytic_line._read_group(
                [
                    ("company_id", "in", [company.id, False]),
                    (column, "in", lines.analytic_account_id.ids),
                    ("date", ">=", start),
                    ("date", "<=", end),
                ],
                [column, "general_account_id", "date:day"],
                ["amount:sum"],
            )
            for line in lines:
                amount = sum(
                    a
                    for analytic, account, day, a in groups
                    if analytic == line.analytic_account_id
                    and (not line.account_id or account == line.account_id)
                    and line.date_from <= day <= line.date_to
                )
                totals[line.id] = amount if line.line_type == "revenue" else -amount
        return totals

    # Drill-down
    def action_open_actual(self):
        self.ensure_one()
        period = [("date", ">=", self.date_from), ("date", "<=", self.date_to)]
        if self.analytic_account_id:
            domain = [(self.analytic_account_id.plan_id._column_name(), "=", self.analytic_account_id.id)] + period
            if self.account_id:
                domain.append(("general_account_id", "=", self.account_id.id))
            model = "account.analytic.line"
        else:
            domain = [
                ("company_id", "=", self.company_id.id),
                ("parent_state", "=", "posted"),
                ("account_id", "=", self.account_id.id),
            ] + period
            model = "account.move.line"
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Actual: %s", self.display_name),
            "res_model": model,
            "view_mode": "list,pivot,graph" if model == "account.analytic.line" else "list,pivot",
            "domain": domain,
            "context": {"create": False},
        }

    @api.model
    def action_open_analysis(self):
        self.env["athera.budget"]._refresh_open()
        return self.env["ir.actions.act_window"]._for_xml_id("athera_budget.action_budget_line_window")
