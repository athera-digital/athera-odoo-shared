from odoo import fields, models


class ProductTemplate(models.Model):
    _inherit = "product.template"

    athera_km_per_day = fields.Integer(string="Km Included per Day", help="0 = unlimited km.")
    athera_extra_km_price = fields.Monetary(string="Price per Extra Km")
    athera_fuel_fee = fields.Monetary(
        string="Fuel Fee per 1/8 Short", help="Charged per eighth of a tank below the pick-up level."
    )
