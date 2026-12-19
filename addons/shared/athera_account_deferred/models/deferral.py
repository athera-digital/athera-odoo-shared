import calendar
from datetime import date

from odoo import api, fields, models
from odoo.exceptions import UserError


def month_end(day):
    return date(day.year, day.month, calendar.monthrange(day.year, day.month)[1])


def schedule(start, end, amount, method, rounding):
    """Monthly shares of ``amount`` over [start, end]: [(month end, share)]; the last month takes the rest.

    ``method`` = "month" (equal share per month, the start month counts in full) or "day" (by days in each month).
    ``rounding`` = function rounding an amount to the currency.
    """
    months = []
    cursor = date(start.year, start.month, 1)
    while cursor <= end:
        months.append(cursor)
        cursor = date(cursor.year + cursor.month // 12, cursor.month % 12 + 1, 1)
    total_days = (end - start).days + 1
    rows, done = [], 0.0
    for index, first in enumerate(months):
        last = month_end(first)
        if index == len(months) - 1:
            share = rounding(amount - done)
        elif method == "day":
            days = (min(last, end) - max(first, start)).days + 1
            share = rounding(amount * days / total_days)
        else:
            share = rounding(amount / len(months))
        done += share
        rows.append((last, share))
    return rows


class AtheraDeferral(models.Model):
    _name = "athera.deferral"
    _description = "Deferred Revenue / Expense"
    _inherit = ["mail.thread"]
    _order = "start_date desc, id desc"

    name = fields.Char(required=True, tracking=True)
    company_id = fields.Many2one("res.company", required=True, readonly=True, index=True)
    currency_id = fields.Many2one(related="company_id.currency_id")
    kind = fields.Selection(
        [("revenue", "Deferred Revenue"), ("expense", "Deferred Expense")], required=True, readonly=True
    )
    state = fields.Selection(
        [("running", "Running"), ("done", "Done"), ("cancelled", "Cancelled")],
        default="running",
        required=True,
        readonly=True,
        tracking=True,
    )
    source_move_id = fields.Many2one(
        "account.move", string="Invoice / Bill", readonly=True, index=True, ondelete="restrict"
    )
    source_line_id = fields.Many2one("account.move.line", string="Source Line", readonly=True, ondelete="set null")
    partner_id = fields.Many2one("res.partner", readonly=True)
    account_id = fields.Many2one("account.account", string="Income / Expense Account", required=True, readonly=True)
    deferred_account_id = fields.Many2one("account.account", string="Deferred Account", required=True, readonly=True)
    journal_id = fields.Many2one("account.journal", required=True, readonly=True)
    analytic_distribution = fields.Json(readonly=True)
    amount = fields.Monetary(required=True, readonly=True, help="Amount without tax; negative for credit notes.")
    start_date = fields.Date(required=True, readonly=True)
    end_date = fields.Date(required=True, readonly=True)
    method = fields.Selection([("month", "By months"), ("day", "By days")], required=True, readonly=True)
    line_ids = fields.One2many("athera.deferral.line", "deferral_id", string="Recognition Schedule", readonly=True)
    initial_move_id = fields.Many2one("account.move", string="Deferral Entry", readonly=True, copy=False)
    move_ids = fields.One2many("account.move", "athera_deferral_id", string="Entries", readonly=True)
    move_count = fields.Integer(compute="_compute_move_count", string="Entry Count")
    recognized_amount = fields.Monetary(string="Recognised", compute="_compute_amounts", store=True)
    remaining_amount = fields.Monetary(string="To Recognise", compute="_compute_amounts", store=True)
    due_count = fields.Integer(compute="_compute_due_count", string="Due Lines")

    @api.depends("move_ids")
    def _compute_move_count(self):
        for rec in self:
            rec.move_count = len(rec.move_ids)

    @api.depends("amount", "state", "line_ids.posted", "line_ids.amount")
    def _compute_amounts(self):
        for rec in self:
            recognized = sum(rec.line_ids.filtered("posted").mapped("amount"))
            rec.recognized_amount = recognized
            rec.remaining_amount = 0.0 if rec.state == "cancelled" else rec.amount - recognized

    def _compute_due_count(self):
        today = fields.Date.context_today(self)
        for rec in self:
            rec.due_count = len(rec.line_ids.filtered(lambda line: not line.posted and line.date <= today))

    @api.ondelete(at_uninstall=False)
    def _unlink_never(self):
        raise UserError(self.env._("A deferral cannot be deleted; reset its invoice or bill to draft instead."))

    # ------------------------------------------------------------------
    # Schedule and entries
    # ------------------------------------------------------------------
    def _source_balance(self, amount):
        """Balance of the source line's account side for ``amount`` (revenue amounts are credits)."""
        self.ensure_one()
        return -amount if self.kind == "revenue" else amount

    def _build(self):
        for rec in self:
            rows = schedule(rec.start_date, rec.end_date, rec.amount, rec.method, rec.currency_id.round)
            self.env["athera.deferral.line"].create(
                [{"deferral_id": rec.id, "date": day, "amount": share} for day, share in rows]
            )
            balance = rec._source_balance(rec.amount)
            label = self.env._("Deferral %s", rec.name)
            rec.initial_move_id = rec._create_move(
                rec.source_move_id.date,
                label,
                [(rec.account_id, -balance, label, True), (rec.deferred_account_id, balance, label, False)],
            )

    def _create_move(self, day, ref, lines):
        """Post an entry for this deferral. ``lines`` = [(account, debit - credit, label, is P&L side)]."""
        self.ensure_one()
        move = (
            self.env["account.move"]
            .sudo()
            .create(
                {
                    "move_type": "entry",
                    "date": day,
                    "journal_id": self.journal_id.id,
                    "company_id": self.company_id.id,
                    "ref": ref,
                    "athera_deferral_id": self.id,
                    "line_ids": [
                        (
                            0,
                            0,
                            {
                                "account_id": account.id,
                                "name": label,
                                "debit": max(balance, 0.0),
                                "credit": max(-balance, 0.0),
                                "partner_id": self.partner_id.id,
                                "analytic_distribution": self.analytic_distribution if pnl else False,
                            },
                        )
                        for account, balance, label, pnl in lines
                    ],
                }
            )
        )
        move.action_post()
        return move

    def _close_if_done(self):
        for rec in self.filtered(lambda r: r.state == "running"):
            if all(rec.line_ids.mapped("posted")):
                rec.state = "done"

    def _cancel(self):
        """Invoice reset to draft: reverse the deferral entry, keep the record as cancelled."""
        blocked = self.filtered(lambda r: r.line_ids.filtered("posted"))
        if blocked:
            raise UserError(
                self.env._(
                    "These deferrals already recognised months; reverse those entries first: %s",
                    ", ".join(blocked.mapped("display_name")),
                )
            )
        for rec in self.filtered(lambda r: r.state != "cancelled"):
            if rec.initial_move_id.state == "posted":
                rec.initial_move_id._reverse_moves(
                    [{"date": rec.initial_move_id.date, "ref": self.env._("Reversal of %s", rec.initial_move_id.name)}],
                    cancel=True,
                )
            rec.line_ids.unlink()
            rec.state = "cancelled"

    # ------------------------------------------------------------------
    # Buttons and cron
    # ------------------------------------------------------------------
    def action_recognize_due(self):
        if not self.env.user.has_group("athera_accounting.group_user"):
            raise UserError(self.env._("Only Accounting users can recognise deferrals."))
        today = fields.Date.context_today(self)
        self.sudo().line_ids.filtered(lambda line: not line.posted and line.date <= today)._post()
        return True

    @api.model
    def _cron_recognize_due(self):
        lines = (
            self.env["athera.deferral.line"]
            .sudo()
            .search(
                [("posted", "=", False), ("date", "<=", fields.Date.context_today(self)), ("state", "=", "running")]
            )
        )
        lines._post()

    def action_open_moves(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Entries"),
            "res_model": "account.move",
            "view_mode": "list,form",
            "domain": [("athera_deferral_id", "=", self.id)],
            "context": {"create": False},
        }

    def action_open_source(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": "account.move",
            "view_mode": "form",
            "res_id": self.source_move_id.id,
        }

    @api.model
    def overview_figures(self, companies=None):
        """Key figures per company for dashboards outside Odoo (e.g. Insight)."""
        companies = companies or self.env.companies
        today = fields.Date.context_today(self)
        first = today.replace(day=1)
        figures = []
        for company in companies:
            running = self.search([("company_id", "=", company.id), ("state", "=", "running")])
            lines = self.env["athera.deferral.line"].sudo().search([("company_id", "=", company.id)])
            figures.append(
                {
                    "company_id": company.id,
                    "deferred_revenue": sum(running.filtered(lambda r: r.kind == "revenue").mapped("remaining_amount")),
                    "deferred_expense": sum(running.filtered(lambda r: r.kind == "expense").mapped("remaining_amount")),
                    "due_count": len(lines.filtered(lambda line: not line.posted and line.date <= today)),
                    "recognized_this_month_revenue": sum(
                        lines.filtered(
                            lambda line: line.posted and line.kind == "revenue" and line.date >= first
                        ).mapped("amount")
                    ),
                    "recognized_this_month_expense": sum(
                        lines.filtered(
                            lambda line: line.posted and line.kind == "expense" and line.date >= first
                        ).mapped("amount")
                    ),
                }
            )
        return figures
