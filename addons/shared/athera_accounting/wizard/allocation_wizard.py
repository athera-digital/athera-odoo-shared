from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_compare, float_is_zero


class AtheraAccountingAllocationWizard(models.TransientModel):
    _name = "athera.accounting.allocation.wizard"
    _description = "Year-end Earnings Allocation"

    company_id = fields.Many2one("res.company", required=True, readonly=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(related="company_id.currency_id")
    date_from = fields.Date(string="Fiscal Year Start", required=True)
    date_to = fields.Date(string="Fiscal Year End", required=True)
    journal_id = fields.Many2one(
        "account.journal",
        required=True,
        check_company=True,
        domain="[('type', '=', 'general'), ('company_id', 'parent_of', company_id)]",
    )
    result = fields.Monetary(string="Result of the Year", compute="_compute_amounts")
    allocated = fields.Monetary(string="Already Allocated", compute="_compute_amounts")
    to_allocate = fields.Monetary(compute="_compute_amounts")
    existing_move_id = fields.Many2one("account.move", compute="_compute_amounts")
    line_ids = fields.One2many("athera.accounting.allocation.wizard.line", "wizard_id", string="Destinations")
    line_total = fields.Monetary(compute="_compute_line_total")

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        company = self.env["res.company"].browse(values.get("company_id")) or self.env.company
        date_from, date_to = company._athera_fiscal_year(-1)
        values.setdefault("date_from", date_from)
        values.setdefault("date_to", date_to)
        if "journal_id" in fields_list and not values.get("journal_id"):
            values["journal_id"] = (
                self.env["account.journal"]
                .search(
                    [("type", "=", "general"), *self.env["account.journal"]._check_company_domain(company)], limit=1
                )
                .id
            )
        return values

    @api.depends("company_id", "date_from", "date_to")
    def _compute_amounts(self):
        for wizard in self:
            if not (wizard.date_from and wizard.date_to):
                wizard.result = wizard.allocated = wizard.to_allocate = 0.0
                wizard.existing_move_id = False
                continue
            wizard.result, wizard.allocated = wizard.company_id._athera_period_result(wizard.date_from, wizard.date_to)
            wizard.to_allocate = wizard.result - wizard.allocated
            wizard.existing_move_id = wizard._existing_moves()[:1]

    @api.depends("line_ids.amount")
    def _compute_line_total(self):
        for wizard in self:
            wizard.line_total = sum(wizard.line_ids.mapped("amount"))

    @api.onchange("date_to", "company_id")
    def _onchange_default_line(self):
        account = self.company_id.athera_retained_earnings_account_id
        if account and not self.line_ids:
            self.line_ids = [fields.Command.create({"account_id": account.id, "amount": abs(self.to_allocate)})]

    def _existing_moves(self):
        return self.env["account.move"].search(
            [
                ("company_id", "=", self.company_id.id),
                ("athera_allocation_date_to", "=", self.date_to),
                ("state", "!=", "cancel"),
            ]
        )

    @api.model
    def action_open(self):
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Year-end Earnings Allocation"),
            "res_model": self._name,
            "view_mode": "form",
            "target": "new",
        }

    def action_open_existing(self):
        self.ensure_one()
        return self._open_move(self.existing_move_id)

    def _open_move(self, move):
        return {
            "type": "ir.actions.act_window",
            "res_model": "account.move",
            "res_id": move.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_create_entry(self):
        self.ensure_one()
        currency = self.currency_id
        if self.date_from > self.date_to:
            raise UserError(self.env._("The fiscal year start must be before its end."))
        if self._existing_moves():
            raise UserError(
                self.env._(
                    "An allocation entry for this fiscal year already exists. Cancel it first to create a new one."
                )
            )
        if float_is_zero(self.to_allocate, precision_rounding=currency.rounding):
            raise UserError(self.env._("Nothing to allocate for this fiscal year."))
        if not self.line_ids:
            raise UserError(self.env._("Add at least one destination account."))
        if any(float_compare(line.amount, 0.0, precision_rounding=currency.rounding) <= 0 for line in self.line_ids):
            raise UserError(self.env._("Destination amounts must be positive."))
        if float_compare(self.line_total, abs(self.to_allocate), precision_rounding=currency.rounding):
            raise UserError(
                self.env._(
                    "The destinations total %(total)s but %(amount)s must be allocated.",
                    total=currency.format(self.line_total),
                    amount=currency.format(abs(self.to_allocate)),
                )
            )
        sign = 1 if self.to_allocate > 0 else -1
        label = self.env._("Allocation of the %(year)s result", year=self.date_to.year)
        unaffected = self.company_id.get_unaffected_earnings_account()
        move = self.env["account.move"].create(
            {
                "move_type": "entry",
                "company_id": self.company_id.id,
                "journal_id": self.journal_id.id,
                "date": self.date_to,
                "ref": label,
                "athera_allocation_date_to": self.date_to,
                "line_ids": [
                    fields.Command.create(
                        {"account_id": unaffected.id, "name": label, "balance": sign * abs(self.to_allocate)}
                    ),
                    *(
                        fields.Command.create(
                            {
                                "account_id": line.account_id.id,
                                "name": line.name or label,
                                "balance": -sign * line.amount,
                            }
                        )
                        for line in self.line_ids
                    ),
                ],
            }
        )
        return self._open_move(move)


class AtheraAccountingAllocationWizardLine(models.TransientModel):
    _name = "athera.accounting.allocation.wizard.line"
    _description = "Year-end Earnings Allocation Destination"

    wizard_id = fields.Many2one("athera.accounting.allocation.wizard", required=True, ondelete="cascade")
    company_id = fields.Many2one(related="wizard_id.company_id")
    currency_id = fields.Many2one(related="wizard_id.currency_id")
    account_id = fields.Many2one(
        "account.account",
        required=True,
        check_company=True,
        domain="[('account_type', 'in', ('equity', 'equity_retained', 'liability_current'))]",
    )
    name = fields.Char(string="Label")
    amount = fields.Monetary(required=True)
