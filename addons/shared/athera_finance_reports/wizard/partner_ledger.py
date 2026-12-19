from odoo import api, fields, models
from odoo.exceptions import UserError

ACCOUNT_TYPES = {
    "receivable": ("asset_receivable",),
    "payable": ("liability_payable",),
    "both": ("asset_receivable", "liability_payable"),
}


class AtheraFinancePartnerLedger(models.TransientModel):
    _name = "athera.finance.partner.ledger"
    _description = "Partner Ledger"

    company_id = fields.Many2one("res.company", required=True, readonly=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(related="company_id.currency_id")
    date_from = fields.Date(required=True, default=lambda self: fields.Date.context_today(self).replace(day=1))
    date_to = fields.Date(required=True, default=fields.Date.context_today)
    kind = fields.Selection(
        [("receivable", "Receivable"), ("payable", "Payable"), ("both", "Receivable and Payable")],
        required=True,
        default="receivable",
    )
    partner_ids = fields.Many2many("res.partner", string="Partners", help="Empty: every partner with a balance.")
    line_ids = fields.One2many("athera.finance.partner.ledger.line", "ledger_id")

    @api.model
    def action_open(self):
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Partner Ledger"),
            "res_model": self._name,
            "view_mode": "form",
            "target": "new",
        }

    def _domain(self):
        domain = [
            ("company_id", "child_of", self.company_id.id),
            ("parent_state", "=", "posted"),
            ("account_id.account_type", "in", ACCOUNT_TYPES[self.kind]),
            ("date", "<=", self.date_to),
        ]
        if self.partner_ids:
            domain.append(("partner_id", "in", self.partner_ids.ids))
        return domain

    def _compute_lines(self):
        """Return one dict per partner: opening, debit, credit, closing."""
        self.ensure_one()
        if self.date_from > self.date_to:
            raise UserError(self.env._("The start date must be before the end date."))
        lines = self.env["account.move.line"]
        rows = {}
        for partner, balance in lines._read_group(
            self._domain() + [("date", "<", self.date_from)], ["partner_id"], ["balance:sum"]
        ):
            rows.setdefault(partner, {"opening": 0.0, "debit": 0.0, "credit": 0.0})["opening"] = balance
        for partner, debit, credit in lines._read_group(
            self._domain() + [("date", ">=", self.date_from)], ["partner_id"], ["debit:sum", "credit:sum"]
        ):
            row = rows.setdefault(partner, {"opening": 0.0, "debit": 0.0, "credit": 0.0})
            row.update(debit=debit, credit=credit)
        rounding = self.currency_id.rounding
        return [
            {"partner_id": partner.id, **row, "closing": row["opening"] + row["debit"] - row["credit"]}
            for partner, row in rows.items()
            if any(abs(value) >= rounding for value in row.values())
        ]

    def action_generate(self):
        self.ensure_one()
        self.line_ids.unlink()
        self.line_ids = [fields.Command.create(values) for values in self._compute_lines()]
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Partner Ledger %(from)s – %(to)s", **{"from": self.date_from, "to": self.date_to}),
            "res_model": "athera.finance.partner.ledger.line",
            "view_mode": "list,pivot,graph",
            "domain": [("ledger_id", "=", self.id)],
            "context": {"create": False},
        }


class AtheraFinancePartnerLedgerLine(models.TransientModel):
    _name = "athera.finance.partner.ledger.line"
    _description = "Partner Ledger Line"
    _order = "partner_id"

    ledger_id = fields.Many2one("athera.finance.partner.ledger", required=True, ondelete="cascade")
    currency_id = fields.Many2one(related="ledger_id.currency_id")
    partner_id = fields.Many2one("res.partner", readonly=True)
    opening = fields.Monetary(string="Opening Balance", readonly=True)
    debit = fields.Monetary(readonly=True)
    credit = fields.Monetary(readonly=True)
    closing = fields.Monetary(string="Closing Balance", readonly=True)

    def action_open_items(self):
        self.ensure_one()
        ledger = self.ledger_id
        return {
            "type": "ir.actions.act_window",
            "name": self.partner_id.display_name or self.env._("No Partner"),
            "res_model": "account.move.line",
            "view_mode": "list,pivot,graph",
            "domain": ledger._domain() + [("partner_id", "=", self.partner_id.id), ("date", ">=", ledger.date_from)],
            "context": {"create": False},
        }
