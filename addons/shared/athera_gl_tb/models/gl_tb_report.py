from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError


class AtheraGlTbReport(models.AbstractModel):
    """Trial balance and general ledger from posted journal items.

    Public methods are the API: call them over JSON-2
    (``POST /json/2/athera.gl.tb.report/trial_balance`` with an API key).
    Amounts are in the company currency.
    """

    _name = "athera.gl.tb.report"
    _description = "Athera general ledger and trial balance"

    def _check_reader(self, company_id):
        user = self.env.user
        if not (user.has_group("account.group_account_readonly") or user.has_group("account.group_account_manager")):
            raise AccessError(_("You need accounting access to read the general ledger and trial balance."))
        company = self.env["res.company"].browse(company_id) if company_id else self.env.company
        if company not in user.company_ids:
            raise AccessError(_("You have no access to this company."))
        return company

    def _period(self, date_from, date_to):
        date_from, date_to = fields.Date.to_date(date_from), fields.Date.to_date(date_to)
        if not date_from or not date_to or date_from > date_to:
            raise UserError(_("Give a start date on or before the end date."))
        return date_from, date_to

    def _sums(self, domain):
        groups = self.env["account.move.line"]._read_group(
            domain, ["account_id"], ["debit:sum", "credit:sum", "balance:sum"]
        )
        return {account: (debit, credit, balance) for account, debit, credit, balance in groups}

    def _opening_balances(self, company, date_from):
        """Balance per account before ``date_from``.

        Balance sheet accounts carry everything forward; income and expense
        accounts start at zero each fiscal year, and their result from
        earlier years goes to the current year earnings account, so the
        opening column still balances.
        """
        aml = self.env["account.move.line"]
        base = [("company_id", "=", company.id), ("parent_state", "=", "posted")]
        fy_start = company.compute_fiscalyear_dates(date_from)["date_from"]
        opening = {}
        for account, (_d, _c, balance) in self._sums(base + [("date", "<", date_from)]).items():
            if account.include_initial_balance:
                opening[account] = opening.get(account, 0.0) + balance
        for account, (_d, _c, balance) in self._sums(
            base
            + [("date", ">=", fy_start), ("date", "<", date_from), ("account_id.include_initial_balance", "=", False)]
        ).items():
            opening[account] = opening.get(account, 0.0) + balance
        earlier_result = sum(
            aml.search(base + [("date", "<", fy_start), ("account_id.include_initial_balance", "=", False)]).mapped(
                "balance"
            )
        )
        if not company.currency_id.is_zero(earlier_result):
            earnings = self.env["account.account"].search(
                [
                    *self.env["account.account"]._check_company_domain(company),
                    ("account_type", "=", "equity_unaffected"),
                ],
                limit=1,
            )
            if not earnings:
                raise UserError(_("Create an account of type 'Current Year Earnings' first."))
            opening[earnings] = opening.get(earnings, 0.0) + earlier_result
        return opening

    @staticmethod
    def _split(amount):
        return (amount, 0.0) if amount > 0 else (0.0, -amount)

    @api.model
    @api.readonly
    def trial_balance(self, date_from, date_to, company_id=None):
        """Rows ``{code, name, account_type, opening_debit, opening_credit,
        debit, credit, closing_debit, closing_credit}`` sorted by code, plus
        ``totals``. Opening and closing are net balances."""
        company = self._check_reader(company_id)
        date_from, date_to = self._period(date_from, date_to)
        currency = company.currency_id
        opening = self._opening_balances(company, date_from)
        moves = self._sums(
            [
                ("company_id", "=", company.id),
                ("parent_state", "=", "posted"),
                ("date", ">=", date_from),
                ("date", "<=", date_to),
            ]
        )
        rows = []
        for account in sorted(set(opening) | set(moves), key=lambda a: a.code or ""):
            open_balance = opening.get(account, 0.0)
            debit, credit, balance = moves.get(account, (0.0, 0.0, 0.0))
            if all(currency.is_zero(x) for x in (open_balance, debit, credit)):
                continue
            opening_debit, opening_credit = self._split(currency.round(open_balance))
            closing_debit, closing_credit = self._split(currency.round(open_balance + balance))
            rows.append(
                {
                    "code": account.code,
                    "name": account.name,
                    "account_type": account.account_type,
                    "opening_debit": opening_debit,
                    "opening_credit": opening_credit,
                    "debit": currency.round(debit),
                    "credit": currency.round(credit),
                    "closing_debit": closing_debit,
                    "closing_credit": closing_credit,
                }
            )
        keys = ["opening_debit", "opening_credit", "debit", "credit", "closing_debit", "closing_credit"]
        totals = {key: currency.round(sum(row[key] for row in rows)) for key in keys}
        return {
            "company": company.name,
            "currency": currency.name,
            "date_from": fields.Date.to_string(date_from),
            "date_to": fields.Date.to_string(date_to),
            "rows": rows,
            "totals": totals,
        }

    @api.model
    @api.readonly
    def general_ledger(self, date_from, date_to, company_id=None, account_codes=None):
        """Per account: opening balance, posted lines in the period with a
        running balance, and closing balance. ``account_codes`` limits the
        accounts (list of codes)."""
        company = self._check_reader(company_id)
        date_from, date_to = self._period(date_from, date_to)
        currency = company.currency_id
        opening = self._opening_balances(company, date_from)
        domain = [
            ("company_id", "=", company.id),
            ("parent_state", "=", "posted"),
            ("date", ">=", date_from),
            ("date", "<=", date_to),
        ]
        lines = self.env["account.move.line"].search(domain, order="date, move_name, id")
        by_account = {}
        for line in lines:
            by_account.setdefault(line.account_id, []).append(line)
        accounts = sorted(set(opening) | set(by_account), key=lambda a: a.code or "")
        if account_codes:
            accounts = [a for a in accounts if a.code in account_codes]
        result = []
        for account in accounts:
            running = opening.get(account, 0.0)
            if currency.is_zero(running) and account not in by_account:
                continue
            start = running
            entries = []
            for line in by_account.get(account, []):
                running += line.balance
                entries.append(
                    {
                        "date": fields.Date.to_string(line.date),
                        "move": line.move_name,
                        "journal": line.journal_id.code,
                        "partner": line.partner_id.display_name or "",
                        "label": line.name or "",
                        "debit": currency.round(line.debit),
                        "credit": currency.round(line.credit),
                        "balance": currency.round(running),
                    }
                )
            result.append(
                {
                    "code": account.code,
                    "name": account.name,
                    "opening_balance": currency.round(start),
                    "lines": entries,
                    "debit": currency.round(sum(e["debit"] for e in entries)),
                    "credit": currency.round(sum(e["credit"] for e in entries)),
                    "closing_balance": currency.round(running),
                }
            )
        return {
            "company": company.name,
            "currency": currency.name,
            "date_from": fields.Date.to_string(date_from),
            "date_to": fields.Date.to_string(date_to),
            "accounts": result,
        }
