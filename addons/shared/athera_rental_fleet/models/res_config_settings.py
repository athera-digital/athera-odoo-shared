from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    athera_driver_hours = fields.Float(related="company_id.athera_driver_hours", readonly=False)

    def action_athera_driver_products(self):
        products = self.env.ref("athera_rental_fleet.product_driver") | self.env.ref(
            "athera_rental_fleet.product_overtime"
        )
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Driver Fees"),
            "res_model": "product.template",
            "view_mode": "list,form",
            "domain": [("id", "in", products.ids)],
        }
