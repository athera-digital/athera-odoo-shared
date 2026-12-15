from odoo import _, api, fields, models
from odoo.exceptions import UserError

# Layout items: ("section", key, label, account types, sign) or ("total", key, label, [(sign, key), ...]).
# Sign turns the debit-positive balance into the amount shown: +1 debit-normal, -1 credit-normal.
CURRENT_YEAR_RESULT = "current_year_result"  # pseudo type: this fiscal year's income - expense on the balance sheet
INCOME_EXPENSE_TYPES = (
    "income",
    "income_other",
    "expense",
    "expense_other",
    "expense_depreciation",
    "expense_direct_cost",
)
PROFIT_LOSS = [
    ("section", "revenue", "Pendapatan Usaha", ("income",), -1),
    ("section", "cost_of_revenue", "Beban Pokok Pendapatan", ("expense_direct_cost",), 1),
    ("total", "gross_profit", "Laba Kotor", [(1, "revenue"), (-1, "cost_of_revenue")]),
    ("section", "operating_expense", "Beban Usaha", ("expense", "expense_depreciation"), 1),
    ("total", "operating_profit", "Laba Usaha", [(1, "gross_profit"), (-1, "operating_expense")]),
    ("section", "other_income", "Pendapatan Lain-lain", ("income_other",), -1),
    ("section", "other_expense", "Beban Lain-lain", ("expense_other",), 1),
    (
        "total",
        "net_profit",
        "Laba (Rugi) Bersih",
        [(1, "operating_profit"), (1, "other_income"), (-1, "other_expense")],
    ),
]
BALANCE_SHEET = [
    (
        "section",
        "current_assets",
        "Aset Lancar",
        ("asset_cash", "asset_receivable", "asset_current", "asset_prepayments"),
        1,
    ),
    ("section", "non_current_assets", "Aset Tidak Lancar", ("asset_fixed", "asset_non_current"), 1),
    ("total", "total_assets", "Total Aset", [(1, "current_assets"), (1, "non_current_assets")]),
    (
        "section",
        "current_liabilities",
        "Liabilitas Jangka Pendek",
        ("liability_payable", "liability_credit_card", "liability_current"),
        -1,
    ),
    ("section", "non_current_liabilities", "Liabilitas Jangka Panjang", ("liability_non_current",), -1),
    (
        "total",
        "total_liabilities",
        "Total Liabilitas",
        [(1, "current_liabilities"), (1, "non_current_liabilities")],
    ),
    ("section", "equity", "Ekuitas", ("equity", "equity_retained", "equity_unaffected", CURRENT_YEAR_RESULT), -1),
    (
        "total",
        "total_liabilities_equity",
        "Total Liabilitas dan Ekuitas",
        [(1, "total_liabilities"), (1, "equity")],
    ),
]


class AtheraL10nIdReport(models.AbstractModel):
    """Laba rugi and neraca from posted journal items, grouped by account type.

    Balances come from ``athera.gl.tb.report.trial_balance`` (same access
    check, posted only, company currency). Public methods are the API, over
    JSON-2 like the GL/TB (``POST /json/2/athera.l10n.id.report/profit_loss``).
    """

    _name = "athera.l10n.id.report"
    _description = "Athera Indonesian financial statements"

    def _balances(self, company, date_from, date_to, movement):
        """``{code: (name, account_type, debit-positive amount)}``: the period's
        movement (P&L) or the closing balance (balance sheet, ``date_from`` =
        fiscal year start, so income and expense hold this year's result)."""
        tb = self.env["athera.gl.tb.report"].trial_balance(date_from, date_to, company.id)
        balances = {}
        for row in tb["rows"]:
            if movement:
                amount = row["debit"] - row["credit"]
            else:
                amount = row["closing_debit"] - row["closing_credit"]
            balances[row["code"]] = (row["name"], row["account_type"], amount)
        return balances

    def _build(self, company, layout, columns):
        """Lines for the screen and XLSX plus ``totals`` per layout key, one amount per column."""
        currency = company.currency_id
        lines, totals = [], {}
        for item in layout:
            if item[0] == "total":
                _kind, key, label, parts = item
                totals[key] = [
                    currency.round(sum(sign * totals[part][i] for sign, part in parts)) for i in range(len(columns))
                ]
                lines.append({"type": "total", "code": "", "label": label, "amounts": totals[key]})
                continue
            _kind, key, label, types, sign = item
            lines.append({"type": "section", "code": "", "label": label, "amounts": []})
            codes = sorted({code for col in columns for code, (_n, t, _a) in col["balances"].items() if t in types})
            section = [0.0] * len(columns)
            for code in codes:
                name = next(col["balances"][code][0] for col in columns if code in col["balances"])
                amounts = []
                for i, col in enumerate(columns):
                    _name, account_type, amount = col["balances"].get(code, ("", "", 0.0))
                    amount = currency.round(sign * amount) if account_type in types else 0.0
                    section[i] += amount
                    amounts.append(amount)
                if any(not currency.is_zero(a) for a in amounts):
                    lines.append({"type": "account", "code": code, "label": name, "amounts": amounts})
            totals[key] = [currency.round(a) for a in section]
            lines.append({"type": "subtotal", "code": "", "label": f"Total {label}", "amounts": totals[key]})
        return {
            "company": company.name,
            "currency": currency.name,
            "columns": [{k: col[k] for k in ("label", "date_from", "date_to")} for col in columns],
            "lines": lines,
            "totals": totals,
        }

    @staticmethod
    def _label(date_from, date_to):
        end = date_to.strftime("%d/%m/%Y")
        return f"{date_from.strftime('%d/%m/%Y')} – {end}" if date_from else end

    def _company(self, company_id):
        return self.env["athera.gl.tb.report"]._check_reader(company_id)

    @api.model
    @api.readonly
    def profit_loss(self, date_from, date_to, company_id=None, compare_date_from=None, compare_date_to=None):
        """Laba rugi for the period, with an optional comparison period."""
        company = self._company(company_id)
        gl_tb = self.env["athera.gl.tb.report"]
        periods = [gl_tb._period(date_from, date_to)]
        if compare_date_from or compare_date_to:
            periods.append(gl_tb._period(compare_date_from, compare_date_to))
        columns = [
            {
                "label": self._label(start, end),
                "date_from": fields.Date.to_string(start),
                "date_to": fields.Date.to_string(end),
                "balances": self._balances(company, start, end, movement=True),
            }
            for start, end in periods
        ]
        return {"title": _("Laporan Laba Rugi"), **self._build(company, PROFIT_LOSS, columns)}

    @api.model
    @api.readonly
    def balance_sheet(self, date_to, company_id=None, compare_date_to=None):
        """Neraca (laporan posisi keuangan) at ``date_to``, with an optional comparison date.
        This fiscal year's result is one equity line; earlier results stay on their equity accounts."""
        company = self._company(company_id)
        dates = [fields.Date.to_date(date_to)]
        if compare_date_to:
            dates.append(fields.Date.to_date(compare_date_to))
        if not all(dates):
            raise UserError(_("Isi tanggal neraca."))
        columns = []
        for end in dates:
            start = company.compute_fiscalyear_dates(end)["date_from"]
            balances = self._balances(company, start, end, movement=False)
            result = sum(amount for _n, t, amount in balances.values() if t in INCOME_EXPENSE_TYPES)
            balances[""] = (_("Laba (Rugi) Tahun Berjalan"), CURRENT_YEAR_RESULT, result)
            columns.append(
                {
                    "label": self._label(None, end),
                    "date_from": fields.Date.to_string(start),
                    "date_to": fields.Date.to_string(end),
                    "balances": balances,
                }
            )
        return {"title": _("Laporan Posisi Keuangan (Neraca)"), **self._build(company, BALANCE_SHEET, columns)}
