from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    athera_driver_hours = fields.Float(string="Driver Hours per Day", default=12.0)

    def _athera_fleet_product(self, kind):
        return self.env.ref(f"athera_rental_fleet.product_{kind}")
