from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError


class AtheraConsolidationAdjustment(models.Model):
    """Manual worksheet entry of a group: never posted to any company's ledger."""

    _name = "athera.consolidation.adjustment"
    _description = "Consolidation Adjustment"
    _inherit = ["mail.thread"]
    _order = "date desc, id desc"

    name = fields.Char(string="Description", required=True, tracking=True)
    group_id = fields.Many2one("athera.consolidation.group", required=True, ondelete="cascade", index=True)
    parent_company_id = fields.Many2one(related="group_id.company_id", string="Parent Company")
    currency_id = fields.Many2one(related="group_id.currency_id")
    date = fields.Date(required=True, default=fields.Date.context_today, tracking=True)
    state = fields.Selection(
        [("draft", "Draft"), ("confirmed", "Confirmed")], default="draft", required=True, tracking=True
    )
    line_ids = fields.One2many("athera.consolidation.adjustment.line", "adjustment_id", string="Lines", copy=True)
    total_debit = fields.Monetary(compute="_compute_totals")
    total_credit = fields.Monetary(compute="_compute_totals")
    note = fields.Text()

    @api.depends("line_ids.debit", "line_ids.credit")
    def _compute_totals(self):
        for adjustment in self:
            adjustment.total_debit = sum(adjustment.line_ids.mapped("debit"))
            adjustment.total_credit = sum(adjustment.line_ids.mapped("credit"))

    def action_confirm(self):
        for adjustment in self:
            if not adjustment.line_ids:
                raise UserError(self.env._("Add lines to %s first.", adjustment.name))
            if adjustment.currency_id.compare_amounts(adjustment.total_debit, adjustment.total_credit):
                raise UserError(self.env._("%s does not balance: debit and credit must be equal.", adjustment.name))
        self.state = "confirmed"

    def action_draft(self):
        self.state = "draft"

    def action_copy_next_period(self):
        """Copy to the same day of the next month, as a draft (recurring items such as goodwill)."""
        self.ensure_one()
        copy = self.copy({"date": self.date + relativedelta(months=1), "state": "draft"})
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": copy.id,
            "view_mode": "form",
        }

    def write(self, vals):
        if set(vals) - {"state", "note"} and self.filtered(lambda a: a.state == "confirmed"):
            raise UserError(self.env._("Set the adjustment back to draft before changing it."))
        return super().write(vals)


class AtheraConsolidationAdjustmentLine(models.Model):
    _name = "athera.consolidation.adjustment.line"
    _description = "Consolidation Adjustment Line"

    adjustment_id = fields.Many2one("athera.consolidation.adjustment", required=True, ondelete="cascade", index=True)
    currency_id = fields.Many2one(related="adjustment_id.currency_id")
    account_id = fields.Many2one(
        "account.account",
        required=True,
        help="Account of the parent's chart; the line goes to the consolidated line with the same code.",
    )
    name = fields.Char(string="Label")
    company_id = fields.Many2one("res.company", string="Member", help="Optional: the member the line is about.")
    debit = fields.Monetary()
    credit = fields.Monetary()

    @api.constrains("account_id", "debit", "credit", "company_id")
    def _check_line(self):
        for line in self:
            group = line.adjustment_id.group_id
            if group.company_id.root_id not in line.account_id.company_ids:
                raise ValidationError(self.env._("Use an account of the parent company %s.", group.company_id.name))
            if line.debit < 0 or line.credit < 0 or (line.debit and line.credit):
                raise ValidationError(self.env._("A line has either a positive debit or a positive credit."))
            if line.company_id and line.company_id not in group.member_ids.company_id:
                raise ValidationError(self.env._("%s is not a member of the group.", line.company_id.name))

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        if lines.adjustment_id.filtered(lambda a: a.state == "confirmed"):
            raise UserError(self.env._("Set the adjustment back to draft before changing it."))
        return lines

    def write(self, vals):
        if self.adjustment_id.filtered(lambda a: a.state == "confirmed"):
            raise UserError(self.env._("Set the adjustment back to draft before changing it."))
        return super().write(vals)

    def unlink(self):
        if self.adjustment_id.filtered(lambda a: a.state == "confirmed"):
            raise UserError(self.env._("Set the adjustment back to draft before changing it."))
        return super().unlink()
