from odoo import fields, models
from odoo.exceptions import UserError

from ..models.asset_change import CHANGE_TYPES
from ..models.depreciation import month_index


class AtheraAssetModify(models.TransientModel):
    _name = "athera.asset.modify"
    _description = "Change Asset Value"

    asset_id = fields.Many2one("athera.asset", required=True, readonly=True)
    company_id = fields.Many2one(related="asset_id.company_id")
    currency_id = fields.Many2one(related="asset_id.currency_id")
    date = fields.Date(required=True, default=fields.Date.context_today)
    change_type = fields.Selection(CHANGE_TYPES, string="Type", required=True, default="capitalize")
    amount = fields.Monetary()
    account_id = fields.Many2one(
        "account.account",
        string="Counterpart Account",
        help="Capitalised addition: e.g. payable clearing; revaluation: revaluation surplus; "
        "impairment: impairment expense.",
    )
    remaining_months = fields.Integer(
        string="Remaining Useful Life (months)", help="Empty keeps the current end of life."
    )
    reason = fields.Char()
    book_value = fields.Monetary(related="asset_id.book_value", string="Current Book Value")

    def action_apply(self):
        self.ensure_one()
        asset = self.asset_id
        asset._check_group()
        if asset.state != "running":
            raise UserError(self.env._("Only running assets can be changed."))
        if self.change_type != "life" and (self.amount <= 0 or not self.account_id):
            raise UserError(self.env._("Enter a positive amount and the counterpart account."))
        if self.change_type == "life" and self.remaining_months <= 0:
            raise UserError(self.env._("Enter the remaining useful life."))
        if self.change_type == "impair" and self.amount > asset.book_value - asset.salvage_value:
            raise UserError(self.env._("The impairment cannot exceed the book value."))
        if self.date > fields.Date.context_today(self):
            raise UserError(self.env._("The date cannot be in the future."))
        month = month_index(self.date)
        posted = asset.line_ids.filtered("move_id").mapped("date")
        if posted and month <= max(month_index(d) for d in posted):
            raise UserError(self.env._("Depreciation of that month is already posted; pick a later date."))
        asset._post_before(month)
        category = asset.category_id
        label = self.env._("%(type)s %(asset)s", type=dict(CHANGE_TYPES)[self.change_type], asset=asset.display_name)
        move = self.env["account.move"]
        if self.change_type in ("capitalize", "revalue"):
            move = asset._create_move(
                self.date,
                label,
                [(category.account_asset_id, self.amount, label), (self.account_id, -self.amount, label)],
            )
        elif self.change_type == "impair":
            move = asset._create_move(
                self.date,
                label,
                [(self.account_id, self.amount, label), (category.account_depreciation_id, -self.amount, label)],
            )
        months = asset.months
        if self.remaining_months:
            months = month - month_index(asset.depreciation_start) + self.remaining_months
        self.env["athera.asset.change"].sudo().create(
            {
                "asset_id": asset.id,
                "date": self.date,
                "change_type": self.change_type,
                "amount": self.amount if self.change_type != "life" else 0.0,
                "months": months,
                "account_id": self.account_id.id,
                "move_id": move.id,
                "reason": self.reason,
            }
        )
        asset.sudo().months = months
        asset._rebuild()
        asset.message_post(body=label)
        return {"type": "ir.actions.act_window_close"}
