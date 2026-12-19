from odoo import api, fields, models
from odoo.exceptions import UserError

SECTIONS = [
    ("operating", "Operating Activities"),
    ("investing", "Investing Activities"),
    ("financing", "Financing Activities"),
    ("unreconciled", "Unreconciled Bank Transactions"),
]
SECTION_BY_TYPE = {
    "asset_fixed": "investing",
    "asset_non_current": "investing",
    "equity": "financing",
    "equity_retained": "financing",
    "equity_unaffected": "financing",
    "liability_non_current": "financing",
}


class AtheraAccountingCashFlow(models.TransientModel):
    """Direct-method cash-flow statement.

    Liquidity = bank/cash accounts plus the outstanding receipt/payment accounts of bank and cash journals.
    In every posted entry that touches liquidity, the other lines add up exactly to the cash movement, so each
    of them is reported under the section of its account type; entries made only of liquidity lines (transfers,
    matching a payment with the bank) move no cash and are left out.
    """

    _name = "athera.accounting.cash.flow"
    _description = "Cash-flow Statement"

    company_id = fields.Many2one("res.company", required=True, readonly=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(related="company_id.currency_id")
    date_from = fields.Date(required=True, default=lambda self: fields.Date.context_today(self).replace(day=1))
    date_to = fields.Date(required=True, default=fields.Date.context_today)
    opening_cash = fields.Monetary(readonly=True)
    closing_cash = fields.Monetary(readonly=True)
    operating = fields.Monetary(string="Operating Activities", readonly=True)
    investing = fields.Monetary(string="Investing Activities", readonly=True)
    financing = fields.Monetary(string="Financing Activities", readonly=True)
    unreconciled = fields.Monetary(string="Unreconciled Bank Transactions", readonly=True)
    net_change = fields.Monetary(readonly=True)
    line_ids = fields.One2many("athera.accounting.cash.flow.line", "cash_flow_id")

    @api.model
    def action_open(self):
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Cash-flow Statement"),
            "res_model": self._name,
            "view_mode": "form",
            "target": "new",
        }

    def _liquidity_accounts(self):
        self.ensure_one()
        company_domain = self.env["account.account"]._check_company_domain(self.company_id)
        journals = self.env["account.journal"].search(
            [("type", "in", ("bank", "cash", "credit")), ("company_id", "child_of", self.company_id.id)]
        )
        cash_accounts = self.env["account.account"].search([*company_domain, ("account_type", "=", "asset_cash")])
        outstanding = (
            journals.inbound_payment_method_line_ids.payment_account_id
            | journals.outbound_payment_method_line_ids.payment_account_id
        )
        return journals.default_account_id | cash_accounts | outstanding, journals.suspense_account_id

    def _cash(self, accounts, date_domain):
        [[balance]] = self.env["account.move.line"]._read_group(
            [
                ("company_id", "child_of", self.company_id.id),
                ("parent_state", "=", "posted"),
                ("account_id", "in", accounts.ids),
                *date_domain,
            ],
            [],
            ["balance:sum"],
        )
        return balance or 0.0

    def _section(self, account, suspense):
        if account in suspense:
            return "unreconciled"
        return SECTION_BY_TYPE.get(account.account_type, "operating")

    def _compute_statement(self):
        """Return (summary values, line values)."""
        self.ensure_one()
        if self.date_from > self.date_to:
            raise UserError(self.env._("The start date must be before the end date."))
        liquidity, suspense = self._liquidity_accounts()
        period = [("date", ">=", self.date_from), ("date", "<=", self.date_to)]
        lines = self.env["account.move.line"]
        moves = lines.search(
            [
                ("company_id", "child_of", self.company_id.id),
                ("parent_state", "=", "posted"),
                ("account_id", "in", liquidity.ids),
                *period,
            ]
        ).move_id
        per_account = lines._read_group(
            [
                ("move_id", "in", moves.ids),
                ("account_id", "not in", liquidity.ids),
                ("display_type", "!=", "line_section"),
            ],
            ["account_id"],
            ["balance:sum"],
        )
        line_values = []
        totals = dict.fromkeys([key for key, _label in SECTIONS], 0.0)
        for account, balance in per_account:
            amount = -balance  # cash in when the other side is credited
            if self.currency_id.is_zero(amount):
                continue
            section = self._section(account, suspense)
            totals[section] += amount
            line_values.append({"section": section, "account_id": account.id, "amount": amount})
        opening = self._cash(liquidity, [("date", "<", self.date_from)])
        closing = self._cash(liquidity, [("date", "<=", self.date_to)])
        summary = {"opening_cash": opening, "closing_cash": closing, "net_change": sum(totals.values()), **totals}
        return summary, line_values

    def action_generate(self):
        self.ensure_one()
        summary, line_values = self._compute_statement()
        self.line_ids.unlink()
        self.write({**summary, "line_ids": [fields.Command.create(values) for values in line_values]})
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Cash-flow Statement"),
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "views": [(self.env.ref("athera_accounting_reports.view_cash_flow_result_form").id, "form")],
            "target": "current",
        }

    def action_open_lines(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Cash-flow Statement Lines"),
            "res_model": "athera.accounting.cash.flow.line",
            "view_mode": "list,pivot,graph",
            "domain": [("cash_flow_id", "=", self.id)],
            "context": {"search_default_group_section": 1, "create": False},
        }


class AtheraAccountingCashFlowLine(models.TransientModel):
    _name = "athera.accounting.cash.flow.line"
    _description = "Cash-flow Statement Line"
    _order = "section, amount"

    cash_flow_id = fields.Many2one(
        "athera.accounting.cash.flow", string="Cash-flow Statement", required=True, ondelete="cascade"
    )
    currency_id = fields.Many2one(related="cash_flow_id.currency_id")
    section = fields.Selection(SECTIONS, readonly=True)
    account_id = fields.Many2one("account.account", readonly=True)
    amount = fields.Monetary(readonly=True)

    def action_open_items(self):
        self.ensure_one()
        statement = self.cash_flow_id
        liquidity, _suspense = statement._liquidity_accounts()
        moves = (
            self.env["account.move.line"]
            .search(
                [
                    ("company_id", "child_of", statement.company_id.id),
                    ("parent_state", "=", "posted"),
                    ("account_id", "in", liquidity.ids),
                    ("date", ">=", statement.date_from),
                    ("date", "<=", statement.date_to),
                ]
            )
            .move_id
        )
        return {
            "type": "ir.actions.act_window",
            "name": self.account_id.display_name,
            "res_model": "account.move.line",
            "view_mode": "list,pivot,graph",
            "domain": [("move_id", "in", moves.ids), ("account_id", "=", self.account_id.id)],
            "context": {"create": False},
        }
