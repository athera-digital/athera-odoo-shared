from odoo import api, fields, models
from odoo.exceptions import UserError


class AtheraAssetLine(models.Model):
    _name = "athera.asset.line"
    _description = "Asset Depreciation Line"
    _order = "date, id"

    asset_id = fields.Many2one("athera.asset", required=True, ondelete="cascade", index=True)
    company_id = fields.Many2one(related="asset_id.company_id", store=True)
    currency_id = fields.Many2one(related="asset_id.currency_id")
    category_id = fields.Many2one(related="asset_id.category_id", store=True)
    date = fields.Date(required=True)
    amount = fields.Monetary(string="Depreciation", required=True)
    cumulative = fields.Monetary(string="Accumulated", compute="_compute_cumulative")
    book_value_after = fields.Monetary(string="Book Value", compute="_compute_cumulative")
    move_id = fields.Many2one("account.move", string="Journal Entry", readonly=True, copy=False)
    posted = fields.Boolean(compute="_compute_posted", store=True)

    @api.depends("move_id")
    def _compute_posted(self):
        for line in self:
            line.posted = bool(line.move_id)

    @api.depends("asset_id.line_ids.amount", "asset_id.opening_depreciation", "asset_id.value")
    def _compute_cumulative(self):
        for asset in self.asset_id:
            impaired = sum(asset.change_ids.filtered(lambda c: c.change_type == "impair").mapped("amount"))
            total = asset.opening_depreciation + impaired
            for line in asset.line_ids.sorted(lambda r: (r.date, r.id)):
                total += line.amount
                if line in self:
                    line.cumulative = total
                    line.book_value_after = asset.value - total

    @api.ondelete(at_uninstall=False)
    def _unlink_unposted(self):
        if any(line.move_id for line in self):
            raise UserError(self.env._("A posted depreciation line cannot be deleted."))

    def _post(self, close=True):
        for line in self.sorted(lambda r: (r.date, r.id)):
            asset = line.asset_id
            category = asset.category_id
            label = self.env._(
                "Depreciation %(asset)s %(month)s", asset=asset.display_name, month=line.date.strftime("%m/%Y")
            )
            line.move_id = asset._create_move(
                line.date,
                label,
                [
                    (category.account_expense_id, line.amount, label),
                    (category.account_depreciation_id, -line.amount, label),
                ],
            )
        if close:
            self.asset_id._close_if_done()
