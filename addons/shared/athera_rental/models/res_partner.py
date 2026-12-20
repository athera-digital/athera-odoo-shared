from odoo import fields, models


class ResPartner(models.Model):
    _inherit = "res.partner"

    athera_rental_count = fields.Integer(string="Rentals", compute="_compute_athera_rental_count")

    def _athera_rental_domain(self):
        return [("partner_id", "child_of", self.commercial_partner_id.ids), ("athera_is_rental", "=", True)]

    def _compute_athera_rental_count(self):
        for partner in self:
            partner.athera_rental_count = self.env["sale.order"].search_count(partner._athera_rental_domain())

    def action_view_athera_rentals(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id("athera_rental.action_rental_orders")
        action["domain"] = self._athera_rental_domain()
        action["context"] = {"default_partner_id": self.id, "default_athera_is_rental": True}
        return action
