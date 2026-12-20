from odoo import fields, models


class ResPartner(models.Model):
    _inherit = "res.partner"

    athera_stay_count = fields.Integer(string="Stays", compute="_compute_athera_stay_count")

    def _compute_athera_stay_count(self):
        groups = dict(
            self.env["athera.hotel.stay"]._read_group(
                [("guest_id", "in", self.ids), ("state", "!=", "cancel")], ["guest_id"], ["__count"]
            )
        )
        for partner in self:
            partner.athera_stay_count = groups.get(partner, 0)

    def action_athera_view_stays(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Stays"),
            "res_model": "athera.hotel.stay",
            "view_mode": "list,form",
            "domain": [("guest_id", "=", self.id)],
        }
