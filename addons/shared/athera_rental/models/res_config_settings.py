from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    athera_rental_grace_hours = fields.Float(related="company_id.athera_rental_grace_hours", readonly=False)
    athera_rental_overbooking = fields.Boolean(related="company_id.athera_rental_overbooking", readonly=False)
    athera_rental_deposit_account_id = fields.Many2one(
        related="company_id.athera_rental_deposit_account_id", readonly=False
    )
    athera_rental_reminder = fields.Boolean(related="company_id.athera_rental_reminder", readonly=False)
