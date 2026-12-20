from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    athera_hotel_date = fields.Date(related="company_id.athera_hotel_date", readonly=False)
    athera_hotel_checkin_hour = fields.Float(related="company_id.athera_hotel_checkin_hour", readonly=False)
    athera_hotel_checkout_hour = fields.Float(related="company_id.athera_hotel_checkout_hour", readonly=False)
    athera_hotel_no_show_fee = fields.Boolean(related="company_id.athera_hotel_no_show_fee", readonly=False)
    athera_pbjt_rate = fields.Float(related="company_id.athera_pbjt_rate", readonly=False)
    athera_pbjt_tax_id = fields.Many2one(related="company_id.athera_pbjt_tax_id")

    def action_athera_create_pbjt_tax(self):
        return self.company_id.action_athera_create_pbjt_tax()
