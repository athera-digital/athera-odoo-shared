from odoo import fields, models


class ResPartner(models.Model):
    _inherit = "res.partner"

    athera_ticket_count = fields.Integer(string="Tickets", compute="_compute_athera_ticket_count")

    def _compute_athera_ticket_count(self):
        Ticket = self.env["athera.helpdesk.ticket"]
        if not Ticket.has_access("read"):
            self.athera_ticket_count = 0
            return
        for partner in self:
            partner.athera_ticket_count = Ticket.search_count(
                [("commercial_partner_id", "=", partner.commercial_partner_id.id)]
            )

    def action_open_athera_tickets(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Tickets"),
            "res_model": "athera.helpdesk.ticket",
            "view_mode": "list,kanban,form",
            "domain": [("commercial_partner_id", "=", self.commercial_partner_id.id)],
            "context": {"default_partner_id": self.id},
        }
