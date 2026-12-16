import re

from odoo import Command, _, models
from odoo.exceptions import AccessError, UserError

SCORE_REFERENCE = 100
SCORE_AMOUNT = 50
SCORE_PARTNER = 20
MAX_CANDIDATES = 50


def _normalize(text):
    return re.sub(r"\s+", "", text or "").upper()


class AccountBankStatementLine(models.Model):
    _inherit = "account.bank.statement.line"

    def _athera_check_access(self):
        if not (
            self.env.user.has_group("account.group_account_user")
            or self.env.user.has_group("account.group_account_manager")
        ):
            raise AccessError(_("Rekonsiliasi bank hanya untuk pengguna Akuntansi."))

    def _athera_check_currency(self):
        self.ensure_one()
        company_currency = self.company_id.currency_id
        if (
            self.journal_id.currency_id and self.journal_id.currency_id != company_currency
        ) or self.foreign_currency_id:
            raise UserError(
                _("Rekonsiliasi hanya untuk mutasi dalam mata uang perusahaan (%s).", company_currency.name)
            )

    def _athera_remaining(self):
        """Signed part of the line still on the suspense account (> 0 = money in)."""
        self.ensure_one()
        _liquidity, suspense, _other = self._seek_for_lines()
        return -sum(suspense.mapped("balance"))

    def _athera_candidates(self, limit=MAX_CANDIDATES):
        """Open journal items that can clear this line, best first: list of (move line, score)."""
        self.ensure_one()
        self._athera_check_access()
        self._athera_check_currency()
        currency = self.company_id.currency_id
        remaining = self._athera_remaining()
        if currency.is_zero(remaining):
            return []
        domain = [
            *self._get_default_amls_matching_domain(),
            ("currency_id", "=", currency.id),
            ("amount_residual", ">" if remaining > 0 else "<", 0),
        ]
        if self.partner_id:
            domain.append(("partner_id", "=", self.partner_id.id))
        amls = self.env["account.move.line"].search(domain, order="date desc, id desc", limit=2000)
        label = _normalize(f"{self.payment_ref or ''} {self.ref or ''}")
        scored = []
        for aml in amls:
            score = 0
            refs = {_normalize(r) for r in (aml.move_id.name, aml.move_id.ref, aml.move_id.payment_reference)}
            if any(len(r) >= 4 and r in label for r in refs):
                score += SCORE_REFERENCE
            if currency.compare_amounts(abs(aml.amount_residual), abs(remaining)) == 0:
                score += SCORE_AMOUNT
            if self.partner_id and aml.partner_id == self.partner_id:
                score += SCORE_PARTNER
            scored.append((aml, score))
        scored.sort(key=lambda pair: -pair[1])  # stable: newest first within a score
        return scored[:limit]

    def _athera_reconcile(self, amls, writeoffs=()):
        """Replace the suspense line by counterparts of `amls` (reconciled with them) and write-off lines.

        `writeoffs`: dicts with `account_id`, `name`, `amount` (> 0, taken in the line's direction).
        Whatever is not covered stays on the suspense account.
        """
        self.ensure_one()
        self._athera_check_access()
        self._athera_check_currency()
        currency = self.company_id.currency_id
        remaining = self._athera_remaining()
        if currency.is_zero(remaining):
            raise UserError(_("Mutasi ini sudah direkonsiliasi."))
        sign = 1 if remaining > 0 else -1
        liquidity, suspense, _other = self._seek_for_lines()

        partners = amls.partner_id
        new_partner = partners if not self.partner_id and len(partners) == 1 else self.env["res.partner"]
        partner = self.partner_id or new_partner

        commands = [Command.delete(suspense.id)]
        if new_partner:
            commands.append(Command.update(liquidity.id, {"partner_id": new_partner.id}))
        pairs = []
        left = abs(remaining)
        for aml in amls:
            if aml.reconciled or currency.compare_amounts(aml.amount_residual * sign, 0) <= 0:
                raise UserError(_("%s tidak bisa dicocokkan dengan mutasi ini.", aml.move_id.display_name))
            take = min(abs(aml.amount_residual), left)
            if currency.is_zero(take):
                raise UserError(_("Jumlah yang dipilih melebihi sisa mutasi."))
            left = currency.round(left - take)
            pairs.append(aml)
            commands.append(
                Command.create(self._athera_line_vals(aml.account_id, aml.partner_id, aml.name, -take * sign))
            )
        for writeoff in writeoffs:
            amount = currency.round(writeoff["amount"])
            if currency.compare_amounts(amount, 0) <= 0 or currency.compare_amounts(amount, left) > 0:
                raise UserError(_("Jumlah write-off harus lebih dari 0 dan tidak melebihi sisa mutasi."))
            left = currency.round(left - amount)
            account = self.env["account.account"].browse(writeoff["account_id"])
            commands.append(Command.create(self._athera_line_vals(account, partner, writeoff["name"], -amount * sign)))
        if not currency.is_zero(left):
            commands.append(
                Command.create(self._athera_line_vals(suspense.account_id, partner, suspense.name, -left * sign))
            )

        old_lines = self.move_id.line_ids
        self.move_id.with_context(force_delete=True, skip_readonly_check=True).write({"line_ids": commands})
        new_lines = (self.move_id.line_ids - old_lines).sorted("id")
        for counterpart, aml in zip(new_lines, pairs, strict=False):
            (counterpart + aml).reconcile()
        return True

    def _athera_line_vals(self, account, partner, name, balance):
        return {
            "account_id": account.id,
            "partner_id": partner.id,
            "name": name or self.payment_ref,
            "currency_id": self.company_id.currency_id.id,
            "amount_currency": balance,
            "debit": balance if balance > 0 else 0.0,
            "credit": -balance if balance < 0 else 0.0,
        }

    def action_athera_auto_match(self):
        matched = 0
        for st_line in self.filtered(lambda line: not line.is_reconciled):
            aml = st_line._athera_auto_candidate()
            if aml:
                st_line._athera_reconcile(aml)
                matched += 1
        left = len(self) - matched
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Cocokkan otomatis"),
                "message": _(
                    "%(matched)s mutasi dicocokkan, %(left)s perlu dicocokkan manual.", matched=matched, left=left
                ),
                "type": "success" if matched else "warning",
                "next": {"type": "ir.actions.act_window_close"},
            },
        }

    def _athera_auto_candidate(self):
        self.ensure_one()
        try:
            candidates = self._athera_candidates(limit=None)
        except UserError:
            return self.env["account.move.line"]
        strong = [aml for aml, score in candidates if score >= SCORE_REFERENCE + SCORE_AMOUNT]
        if len(strong) == 1:
            return strong[0]
        if strong or any(score >= SCORE_REFERENCE for _aml, score in candidates) or not self.partner_id:
            return self.env["account.move.line"]
        exact = [aml for aml, score in candidates if score == SCORE_AMOUNT + SCORE_PARTNER]
        return exact[0] if len(exact) == 1 else self.env["account.move.line"]

    def action_athera_open_match(self):
        self.ensure_one()
        wizard = self.env["athera.bank.reconcile.wizard"]._create_for(self)
        return {
            "type": "ir.actions.act_window",
            "name": _("Cocokkan Mutasi"),
            "res_model": "athera.bank.reconcile.wizard",
            "res_id": wizard.id,
            "view_mode": "form",
            "target": "new",
        }

    def action_athera_undo(self):
        self._athera_check_access()
        self.action_undo_reconciliation()
        return True
