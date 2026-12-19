from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_compare


class AtheraFinanceTransferWizard(models.TransientModel):
    _name = "athera.finance.transfer.wizard"
    _description = "Internal Transfer"

    company_id = fields.Many2one("res.company", required=True, readonly=True, default=lambda self: self.env.company)
    journal_from_id = fields.Many2one(
        "account.journal",
        string="From",
        required=True,
        check_company=True,
        domain="[('type', 'in', ('bank', 'cash')), ('company_id', 'parent_of', company_id)]",
    )
    journal_to_id = fields.Many2one(
        "account.journal",
        string="To",
        required=True,
        check_company=True,
        domain="[('type', 'in', ('bank', 'cash')), ('company_id', 'parent_of', company_id),"
        " ('id', '!=', journal_from_id)]",
    )
    currency_id = fields.Many2one("res.currency", compute="_compute_currency_id")
    amount = fields.Monetary(required=True)
    date = fields.Date(required=True, default=fields.Date.context_today)
    memo = fields.Char()

    @api.depends("journal_from_id", "company_id")
    def _compute_currency_id(self):
        for wizard in self:
            wizard.currency_id = wizard.journal_from_id.currency_id or wizard.company_id.currency_id

    @api.model
    def action_open(self):
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Internal Transfer"),
            "res_model": self._name,
            "view_mode": "form",
            "target": "new",
        }

    def _check(self):
        self.ensure_one()
        if self.journal_from_id == self.journal_to_id:
            raise UserError(self.env._("Choose two different bank or cash journals."))
        if float_compare(self.amount, 0.0, precision_rounding=self.currency_id.rounding) <= 0:
            raise UserError(self.env._("The amount must be positive."))
        to_currency = self.journal_to_id.currency_id or self.company_id.currency_id
        if to_currency != self.currency_id:
            raise UserError(self.env._("Both journals must use the same currency."))
        if not self.company_id.transfer_account_id:
            raise UserError(
                self.env._("Set the Internal Transfer account first (Settings → Invoicing → Default Accounts).")
            )

    def action_transfer(self):
        self._check()
        transfer_account = self.company_id.transfer_account_id
        memo = self.memo or self.env._(
            "Transfer %(from)s → %(to)s", **{"from": self.journal_from_id.name, "to": self.journal_to_id.name}
        )
        common = {
            "amount": self.amount,
            "date": self.date,
            "memo": memo,
            "currency_id": self.currency_id.id,
            "destination_account_id": transfer_account.id,
            "company_id": self.company_id.id,
        }
        payments = self.env["account.payment"].create(
            [
                {
                    **common,
                    "payment_type": "outbound",
                    "partner_type": "supplier",
                    "journal_id": self.journal_from_id.id,
                },
                {**common, "payment_type": "inbound", "partner_type": "customer", "journal_id": self.journal_to_id.id},
            ]
        )
        outbound, inbound = payments
        outbound.paired_internal_transfer_payment_id = inbound
        inbound.paired_internal_transfer_payment_id = outbound
        payments.action_post()
        payments.move_id.line_ids.filtered(lambda line: line.account_id == transfer_account).reconcile()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Internal Transfer"),
            "res_model": "account.payment",
            "view_mode": "list,form",
            "domain": [("id", "in", payments.ids)],
            "context": {"create": False},
        }
