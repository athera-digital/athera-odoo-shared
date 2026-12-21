from odoo import Command, api, fields, models
from odoo.exceptions import UserError


class AtheraPlantationAdvance(models.Model):
    """Advance to a farmer (loan, fertiliser on credit), deducted from the farmer's crop bills."""

    _name = "athera.plantation.advance"
    _description = "Farmer Advance"
    _inherit = ["mail.thread"]
    _order = "date desc, id desc"
    _check_company_auto = True

    name = fields.Char(default="/", readonly=True, copy=False)
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company, readonly=True)
    currency_id = fields.Many2one(related="company_id.currency_id")
    partner_id = fields.Many2one("res.partner", string="Farmer", required=True, check_company=True, tracking=True)
    date = fields.Date(required=True, default=fields.Date.context_today)
    description = fields.Char(required=True)
    amount = fields.Monetary(required=True, tracking=True)
    journal_id = fields.Many2one(
        "account.journal",
        required=True,
        check_company=True,
        domain=[("type", "in", ("cash", "bank", "general"))],
        help="Cash / bank paid out; for fertiliser on credit a general journal with the counterpart account.",
    )
    counterpart_account_id = fields.Many2one(
        "account.account", check_company=True, help="Credit account; empty = the journal's default account."
    )
    account_id = fields.Many2one(
        "account.account",
        string="Advance Account",
        required=True,
        check_company=True,
        default=lambda self: self.env.company.athera_plt_advance_account_id,
    )
    state = fields.Selection(
        [("draft", "Draft"), ("posted", "Posted"), ("cancel", "Cancelled")],
        default="draft",
        readonly=True,
        tracking=True,
    )
    move_id = fields.Many2one("account.move", string="Journal Entry", readonly=True, copy=False)
    deduction_line_ids = fields.One2many("account.move.line", "athera_advance_id", string="Deductions")
    deducted = fields.Monetary(compute="_compute_balance", store=True)
    balance = fields.Monetary(compute="_compute_balance", store=True)

    @api.depends("amount", "deduction_line_ids.price_subtotal", "deduction_line_ids.parent_state")
    def _compute_balance(self):
        for rec in self:
            lines = rec.deduction_line_ids.filtered(lambda line: line.parent_state != "cancel")
            rec.deducted = -sum(lines.mapped("price_subtotal"))
            rec.balance = rec.amount - rec.deducted

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "/") == "/":
                vals["name"] = self.env["ir.sequence"].next_by_code("athera.plantation.advance") or "/"
        return super().create(vals_list)

    def action_post(self):
        for rec in self.filtered(lambda r: r.state == "draft"):
            if rec.amount <= 0:
                raise UserError(self.env._("The advance must be positive."))
            credit = rec.counterpart_account_id or rec.journal_id.default_account_id
            if not credit:
                raise UserError(self.env._("Choose the counterpart account."))
            move = self.env["account.move"].create(
                {
                    "move_type": "entry",
                    "journal_id": rec.journal_id.id,
                    "date": rec.date,
                    "ref": f"{rec.name} {rec.description}",
                    "line_ids": [
                        Command.create(
                            {
                                "name": rec.description,
                                "account_id": rec.account_id.id,
                                "partner_id": rec.partner_id.id,
                                "debit": rec.amount,
                            }
                        ),
                        Command.create(
                            {
                                "name": rec.description,
                                "account_id": credit.id,
                                "partner_id": rec.partner_id.id,
                                "credit": rec.amount,
                            }
                        ),
                    ],
                }
            )
            move.action_post()
            rec.write({"move_id": move.id, "state": "posted"})
        return True

    def action_cancel(self):
        for rec in self:
            if rec.deducted:
                raise UserError(self.env._("Advance %s was already deducted from a bill.", rec.name))
            if rec.move_id:
                rec.move_id.button_draft()
                rec.move_id.button_cancel()
        self.state = "cancel"
        return True
