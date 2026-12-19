from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    athera_retained_earnings_account_id = fields.Many2one(
        related="company_id.athera_retained_earnings_account_id", readonly=False
    )
