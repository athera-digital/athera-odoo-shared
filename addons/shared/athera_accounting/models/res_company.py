from datetime import timedelta

from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    athera_retained_earnings_account_id = fields.Many2one(
        "account.account",
        string="Retained Earnings Account",
        check_company=True,
        domain="[('account_type', 'in', ('equity', 'equity_retained', 'liability_current'))]",
        help="Default destination of the year-end earnings allocation.",
    )

    def _athera_period_result(self, date_from, date_to):
        """Return (result, allocated) of the posted entries between two dates.

        result: income - expense (profit is positive).
        allocated: what was already moved out of the current-year earnings account
        in that period by allocation entries (positive when a profit was allocated).
        """
        self.ensure_one()
        lines = self.env["account.move.line"].sudo()
        base = [
            ("company_id", "child_of", self.id),
            ("parent_state", "=", "posted"),
            ("date", ">=", date_from),
            ("date", "<=", date_to),
        ]
        [[pl]] = lines._read_group(
            base + [("account_id.internal_group", "in", ("income", "expense"))], [], ["balance:sum"]
        )
        # Only entries made by the allocation wizard count: CE also books opening-balance differences
        # on the current-year earnings account, and those are not an allocation.
        [[unaffected]] = lines._read_group(
            base
            + [
                ("account_id.account_type", "=", "equity_unaffected"),
                ("move_id.athera_allocation_date_to", "!=", False),
            ],
            [],
            ["balance:sum"],
        )
        return -(pl or 0.0), unaffected or 0.0

    def _athera_fiscal_year(self, offset=0):
        """Dates of the fiscal year containing today, shifted by `offset` years."""
        self.ensure_one()
        today = fields.Date.context_today(self)
        dates = self.compute_fiscalyear_dates(today)
        for _i in range(-offset):
            dates = self.compute_fiscalyear_dates(dates["date_from"] - timedelta(days=1))
        return dates["date_from"], dates["date_to"]
