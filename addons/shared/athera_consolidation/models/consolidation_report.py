from collections import defaultdict

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

from odoo.addons.athera_l10n_id_reports.models.l10n_id_report import (
    BALANCE_SHEET,
    CURRENT_YEAR_RESULT,
    INCOME_EXPENSE_TYPES,
    PROFIT_LOSS,
)

IC_BALANCE_TYPES = ("asset_receivable", "liability_payable")
# Pseudo account codes of the worksheet (never real accounts).
CODE_IC_BALANCE = "IC-NERACA"
CODE_IC_PL = "IC-LABARUGI"
CODE_INVESTMENT = "INV-SELISIH"


class AtheraConsolidationReport(models.AbstractModel):
    """Consolidated trial balance, laba rugi, neraca and inter-company reconciliation.

    A worksheet from posted journal items: one column per member (the company
    and its branches), then *Eliminasi*, *Penyesuaian* and *Konsolidasi*.
    Nothing is posted. Lines match by account code (members share the
    ``l10n_id`` chart). Public methods are the API over JSON-2, e.g.
    ``POST /json/2/athera.consolidation.report/profit_loss``.
    """

    _name = "athera.consolidation.report"
    _description = "Athera consolidation report"

    # ------------------------------------------------------------------ access
    def _check_group(self, group_id):
        user = self.env.user
        if not user.has_group("athera_consolidation.group_user"):
            raise AccessError(_("You need the Consolidation / User right to read consolidated reports."))
        group = self.env["athera.consolidation.group"].browse(group_id).exists()
        if not group:
            raise UserError(_("This consolidation group does not exist."))
        group.check_access("read")
        companies = group.sudo().member_ids._companies()
        if companies - user.company_ids:
            raise AccessError(_("You have no access to every company of %s.", group.sudo().name))
        if len(group.member_ids) < 2:
            raise UserError(_("Add at least one subsidiary to %s.", group.name))
        return group

    def _can_read(self, group):
        try:
            self._check_group(group.id)
        except (AccessError, UserError):
            return False
        return True

    # ---------------------------------------------------------------- columns
    def _member_balances(self, member, date_from, date_to, movement):
        """``{code: (name, type, amount)}`` of a member and its branches (debit positive)."""
        l10n = self.env["athera.l10n.id.report"]
        total = {}
        for company in member._companies():
            for code, (name, account_type, amount) in (
                l10n.with_company(company)._balances(company, date_from, date_to, movement).items()
            ):
                old = total.get(code)
                total[code] = (old[0] if old else name, account_type, (old[2] if old else 0.0) + amount)
        return total

    def _ic_items(self, group, date_to, pl_from, balance_side=True):
        """Inter-company balances: ``[{member, other, code, name, type, side, amount}]``.

        Items of a member whose (commercial) partner is another member's company
        partner, on receivable / payable / income / expense accounts or accounts
        tagged *Inter-company*. Balance-sheet types at ``date_to`` (all history),
        income / expense types from ``pl_from`` to ``date_to``."""
        members = group.member_ids
        partner_member = {}
        for member in members:
            for company in member._companies():
                partner_member[company.partner_id.commercial_partner_id.id] = member
        tag = self.env.ref("athera_consolidation.tag_intercompany")
        items = []
        for member in members:
            companies = member._companies()
            others = [pid for pid, m in partner_member.items() if m != member]
            allowed = member.company_id.ids + (companies - member.company_id).ids
            aml = self.env["account.move.line"].with_context(allowed_company_ids=allowed)
            base = [
                ("company_id", "in", companies.ids),
                ("parent_state", "=", "posted"),
                ("partner_id.commercial_partner_id", "in", others),
                ("date", "<=", date_to),
                "|",
                ("account_id.account_type", "in", IC_BALANCE_TYPES + INCOME_EXPENSE_TYPES),
                ("account_id.tag_ids", "in", tag.ids),
            ]
            sides = [("pl", [("account_id.account_type", "in", INCOME_EXPENSE_TYPES), ("date", ">=", pl_from)])]
            if balance_side:
                sides.append(("balance", [("account_id.account_type", "not in", INCOME_EXPENSE_TYPES)]))
            for side, domain in sides:
                for account, partner, balance in aml._read_group(
                    base + domain, ["account_id", "partner_id"], ["balance:sum"]
                ):
                    if group.currency_id.is_zero(balance):
                        continue
                    items.append(
                        {
                            "member": member,
                            "other": partner_member[partner.commercial_partner_id.id],
                            "code": account.code,
                            "name": account.name,
                            "type": account.account_type,
                            "side": side,
                            "amount": balance,
                        }
                    )
        return items

    @staticmethod
    def _add(balances, code, name, account_type, amount):
        old = balances.get(code)
        balances[code] = (old[0] if old else name, old[1] if old else account_type, (old[2] if old else 0.0) + amount)

    def _elimination(self, group, member_columns, date_to, pl_from, balance_side):
        """Elimination column and warnings. ``member_columns`` maps member → balances."""
        elim, warnings = {}, []
        currency = group.currency_id
        residual = defaultdict(float)
        for item in self._ic_items(group, date_to, pl_from, balance_side):
            self._add(elim, item["code"], item["name"], item["type"], -item["amount"])
            residual[item["side"]] += item["amount"]
        if not currency.is_zero(residual["pl"]):
            self._add(elim, CODE_IC_PL, _("Selisih antar perusahaan (laba rugi)"), "expense_other", residual["pl"])
            warnings.append(_("Inter-company revenue and expenses do not match: see the reconciliation report."))
        if not currency.is_zero(residual["balance"]):
            self._add(
                elim, CODE_IC_BALANCE, _("Selisih antar perusahaan (neraca)"), "liability_current", residual["balance"]
            )
            warnings.append(_("Inter-company receivables and payables do not match: see the reconciliation report."))
        if balance_side:
            parent = group.member_ids.filtered("is_parent")
            for member in group.member_ids - parent:
                account = member.investment_account_id
                if not account:
                    warnings.append(_("%s: no investment account, capital not eliminated.", member.company_id.name))
                    continue
                code = account.with_company(group.company_id).code
                investment = self._investment(group, member, date_to)
                self._add(elim, code, account.name, account.account_type, -investment)
                capital = 0.0
                for equity_code, (name, account_type, amount) in member_columns[member].items():
                    if account_type == "equity":
                        self._add(elim, equity_code, name, account_type, -amount)
                        capital += amount
                difference = investment + capital
                if not currency.is_zero(difference):
                    self._add(elim, CODE_INVESTMENT, _("Selisih eliminasi investasi"), "equity", difference)
                    warnings.append(
                        _(
                            "%(company)s: investment and paid-in capital differ by %(amount)s; book goodwill or "
                            "other differences as a consolidation adjustment.",
                            company=member.company_id.name,
                            amount=currency.format(abs(difference)),
                        )
                    )
        return elim, warnings

    def _investment(self, group, member, date_to):
        """Parent's balance on the member's investment account at ``date_to`` (only items with the member as
        partner when other members share the account)."""
        account = member.investment_account_id
        parent = group.member_ids.filtered("is_parent")
        companies = parent._companies()
        domain = [
            ("company_id", "in", companies.ids),
            ("parent_state", "=", "posted"),
            ("account_id", "=", account.id),
            ("date", "<=", date_to),
        ]
        if len(group.member_ids.filtered(lambda m: m.investment_account_id == account)) > 1:
            partners = member._companies().partner_id.commercial_partner_id
            domain.append(("partner_id.commercial_partner_id", "in", partners.ids))
        allowed = parent.company_id.ids + (companies - parent.company_id).ids
        aml = self.env["account.move.line"].with_context(allowed_company_ids=allowed)
        [[balance]] = aml._read_group(domain, [], ["balance:sum"])
        return balance or 0.0

    def _adjustments(self, group, date_from, date_to):
        balances = {}
        lines = self.env["athera.consolidation.adjustment.line"].search(
            [
                ("adjustment_id.group_id", "=", group.id),
                ("adjustment_id.state", "=", "confirmed"),
                ("adjustment_id.date", ">=", date_from),
                ("adjustment_id.date", "<=", date_to),
            ]
        )
        for line in lines:
            account = line.account_id.with_company(group.company_id)
            self._add(balances, account.code, account.name, account.account_type, line.debit - line.credit)
        return balances

    def _columns(self, group, date_from, date_to, kind):
        """Worksheet columns for ``kind`` in ``trial_balance`` / ``profit_loss`` / ``balance_sheet``."""
        date_from, date_to = self.env["athera.gl.tb.report"]._period(date_from, date_to)
        movement = kind == "profit_loss"
        pl_from = date_from if movement else group.company_id.compute_fiscalyear_dates(date_from)["date_from"]
        member_columns = {m: self._member_balances(m, date_from, date_to, movement) for m in group.member_ids}
        elim, warnings = self._elimination(group, member_columns, date_to, pl_from, balance_side=not movement)
        adjust = self._adjustments(group, date_from if movement else pl_from, date_to)
        parts = [(m.company_id.name, b) for m, b in member_columns.items()] + [
            (_("Eliminasi"), elim),
            (_("Penyesuaian"), adjust),
        ]
        consolidated = {}
        for _label, balances in parts:
            for code, (name, account_type, amount) in balances.items():
                self._add(consolidated, code, name, account_type, amount)
        parts.append((_("Konsolidasi"), consolidated))
        columns = [
            {
                "label": label,
                "date_from": fields.Date.to_string(date_from),
                "date_to": fields.Date.to_string(date_to),
                "balances": balances,
            }
            for label, balances in parts
        ]
        return columns, warnings

    def _result(self, group, data, title, warnings):
        return {
            **data,
            "title": title,
            "group": group.name,
            "company": group.name,
            "warnings": warnings,
        }

    # -------------------------------------------------------------------- API
    @api.model
    @api.readonly
    def trial_balance(self, group_id, date_from, date_to):
        """Rows ``{code, name, account_type, amounts}`` (closing balance, debit positive, one amount per column)."""
        group = self._check_group(group_id)
        columns, warnings = self._columns(group, date_from, date_to, "trial_balance")
        currency = group.currency_id
        codes = sorted({code for col in columns for code in col["balances"]})
        rows = []
        for code in codes:
            name, account_type = next(col["balances"][code][:2] for col in columns if code in col["balances"])
            amounts = [currency.round(col["balances"].get(code, ("", "", 0.0))[2]) for col in columns]
            if any(not currency.is_zero(a) for a in amounts):
                rows.append({"code": code, "name": name, "account_type": account_type, "amounts": amounts})
        data = {
            "currency": currency.name,
            "columns": [{k: col[k] for k in ("label", "date_from", "date_to")} for col in columns],
            "rows": rows,
            "totals": [currency.round(sum(row["amounts"][i] for row in rows)) for i in range(len(columns))],
        }
        return self._result(group, data, _("Neraca Saldo Konsolidasi"), warnings)

    @api.model
    @api.readonly
    def profit_loss(self, group_id, date_from, date_to):
        """Consolidated laba rugi for the period (layout of ``athera.l10n.id.report``)."""
        group = self._check_group(group_id)
        columns, warnings = self._columns(group, date_from, date_to, "profit_loss")
        data = self.env["athera.l10n.id.report"]._build(group.company_id, PROFIT_LOSS, columns)
        return self._result(group, data, _("Laporan Laba Rugi Konsolidasian"), warnings)

    @api.model
    @api.readonly
    def balance_sheet(self, group_id, date_to):
        """Consolidated neraca at ``date_to``; this fiscal year's result is one equity line per column."""
        group = self._check_group(group_id)
        date_to = fields.Date.to_date(date_to)
        if not date_to:
            raise UserError(_("Isi tanggal neraca."))
        start = group.company_id.compute_fiscalyear_dates(date_to)["date_from"]
        columns, warnings = self._columns(group, start, date_to, "balance_sheet")
        for col in columns:
            result = sum(amount for _n, t, amount in col["balances"].values() if t in INCOME_EXPENSE_TYPES)
            col["balances"][""] = (_("Laba (Rugi) Tahun Berjalan"), CURRENT_YEAR_RESULT, result)
        data = self.env["athera.l10n.id.report"]._build(group.company_id, BALANCE_SHEET, columns)
        return self._result(group, data, _("Laporan Posisi Keuangan Konsolidasian"), warnings)

    @api.model
    @api.readonly
    def intercompany(self, group_id, date_from, date_to):
        """Reconciliation per pair of members: receivables / payables at ``date_to`` and revenue / expenses of
        the period. ``amount_a`` + ``amount_b`` should be zero; ``difference`` is what is left."""
        group = self._check_group(group_id)
        date_from, date_to = self.env["athera.gl.tb.report"]._period(date_from, date_to)
        currency = group.currency_id
        order = {member: i for i, member in enumerate(group.member_ids)}
        sums = defaultdict(float)
        for item in self._ic_items(group, date_to, date_from):
            sums[(item["member"], item["other"], item["side"])] += item["amount"]
        side_labels = {"balance": _("Piutang / utang"), "pl": _("Pendapatan / beban")}
        rows = []
        pairs = {(a, b, side) if order[a] < order[b] else (b, a, side) for (a, b, side) in list(sums)}
        for a, b, side in sorted(pairs, key=lambda p: (order[p[0]], order[p[1]], p[2])):
            amount_a = currency.round(sums.get((a, b, side), 0.0))
            amount_b = currency.round(sums.get((b, a, side), 0.0))
            rows.append(
                {
                    "company_a": a.company_id.name,
                    "company_b": b.company_id.name,
                    "side": side,
                    "side_label": side_labels[side],
                    "amount_a": amount_a,
                    "amount_b": amount_b,
                    "difference": currency.round(amount_a + amount_b),
                }
            )
        data = {
            "currency": currency.name,
            "date_from": fields.Date.to_string(date_from),
            "date_to": fields.Date.to_string(date_to),
            "rows": rows,
        }
        return self._result(group, data, _("Rekonsiliasi Antar Perusahaan"), [])
