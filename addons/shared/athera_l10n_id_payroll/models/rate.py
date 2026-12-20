import math

from odoo import api, fields, models
from odoo.exceptions import UserError

TABLES = [
    ("ter_a", "TER Monthly A"),
    ("ter_b", "TER Monthly B"),
    ("ter_c", "TER Monthly C"),
    ("ter_daily", "TER Daily"),
    ("pasal17", "Pasal 17 (yearly)"),
    ("param", "Parameter"),
]


class AtheraPayrollRate(models.Model):
    """Dated rates: tax brackets and parameters (caps, percentages). A new regulation = a new record."""

    _name = "athera.payroll.rate"
    _description = "Payroll Rate"
    _order = "table, key, date_from desc, amount_to"

    table = fields.Selection(TABLES, required=True, index=True)
    key = fields.Char(index=True, help="Parameter name, e.g. jp_cap.")
    name = fields.Char(string="Description", translate=True)
    date_from = fields.Date(string="Valid From", required=True)
    date_to = fields.Date(string="Valid Until", help="Empty: until replaced.")
    amount_to = fields.Float(string="Up To (inclusive)", digits=(16, 0), help="Bracket upper bound; 0 = no limit.")
    rate = fields.Float(string="Rate (%)", digits=(16, 4))
    value = fields.Float(digits=(16, 4), help="Parameter value (amount or percentage).")
    source = fields.Char(help="Regulation the figure comes from.")

    @api.model
    def _valid(self, day):
        return ["&", ("date_from", "<=", day), "|", ("date_to", "=", False), ("date_to", ">=", day)]

    @api.model
    def _param(self, key, day, default=None):
        rec = self.sudo().search([("table", "=", "param"), ("key", "=", key), *self._valid(day)], limit=1)
        if not rec:
            if default is not None:
                return default
            raise UserError(self.env._("No payroll rate %(key)s valid on %(day)s.", key=key, day=day))
        return rec.value

    @api.model
    def _brackets(self, table, day):
        recs = self.sudo().search([("table", "=", table), *self._valid(day)])
        if not recs:
            raise UserError(self.env._("No %(table)s table valid on %(day)s.", table=table, day=day))
        limited = recs.filtered("amount_to").sorted("amount_to")
        return [(r.amount_to, r.rate) for r in limited] + [(math.inf, r.rate) for r in recs - limited]

    @api.model
    def _bracket_rate(self, table, amount, day):
        """Rate (%) of the bracket holding amount (TER: one rate on the whole amount)."""
        for upper, rate in self._brackets(table, day):
            if amount <= upper:
                return rate
        return 0.0

    @api.model
    def _progressive(self, table, amount, day):
        """Progressive tax (Pasal 17): each slice at its rate."""
        tax, lower = 0.0, 0.0
        for upper, rate in self._brackets(table, day):
            if amount <= lower:
                break
            tax += (min(amount, upper) - lower) * rate / 100.0
            lower = upper
        return tax
