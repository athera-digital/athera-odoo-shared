from odoo import fields, models

CHANGE_TYPES = [
    ("capitalize", "Capitalised Addition"),
    ("revalue", "Revaluation Increase"),
    ("impair", "Impairment"),
    ("life", "Useful Life Only"),
]


class AtheraAssetChange(models.Model):
    _name = "athera.asset.change"
    _description = "Asset Value Change"
    _order = "date desc, id desc"

    asset_id = fields.Many2one("athera.asset", required=True, ondelete="cascade", index=True, readonly=True)
    company_id = fields.Many2one(related="asset_id.company_id", store=True)
    currency_id = fields.Many2one(related="asset_id.currency_id")
    date = fields.Date(required=True, readonly=True)
    change_type = fields.Selection(CHANGE_TYPES, string="Type", required=True, readonly=True)
    amount = fields.Monetary(readonly=True)
    months = fields.Integer(string="New Useful Life (months)", readonly=True)
    account_id = fields.Many2one("account.account", string="Counterpart Account", readonly=True)
    move_id = fields.Many2one("account.move", string="Journal Entry", readonly=True)
    reason = fields.Char(readonly=True)
