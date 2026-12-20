from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    athera_rental_grace_hours = fields.Float(string="Rental Grace Time (hours)", default=1.0)
    athera_rental_overbooking = fields.Boolean(string="Allow Overbooking")
    athera_rental_deposit_account_id = fields.Many2one(
        "account.account", string="Deposit Account", help="Liability account for security deposits received."
    )
    athera_rental_location_id = fields.Many2one("stock.location", string="Rented Location", readonly=True)
    athera_damaged_location_id = fields.Many2one("stock.location", string="Damaged Location", readonly=True)
    athera_rental_reminder = fields.Boolean(string="E-mail Return Reminder")

    def _athera_rental_locations(self):
        """Internal locations *Disewa* and *Rusak* under the main warehouse, created on first use."""
        self.ensure_one()
        if self.athera_rental_location_id and self.athera_damaged_location_id:
            return self.athera_rental_location_id, self.athera_damaged_location_id
        warehouse = self.env["stock.warehouse"].sudo().search([("company_id", "=", self.id)], limit=1)
        parent = warehouse.view_location_id
        Location = self.env["stock.location"].sudo()
        values = {"usage": "internal", "location_id": parent.id, "company_id": self.id}
        rented = self.athera_rental_location_id or Location.create({**values, "name": self.env._("Rented")})
        damaged = self.athera_damaged_location_id or Location.create({**values, "name": self.env._("Damaged")})
        self.sudo().write({"athera_rental_location_id": rented.id, "athera_damaged_location_id": damaged.id})
        return rented, damaged
