from odoo import api, fields, models


class SaleOrder(models.Model):
    _inherit = "sale.order"

    athera_ticket_ids = fields.One2many("athera.plantation.ticket", "sale_id", string="Weighbridge Tickets")
    athera_ticket_count = fields.Integer(compute="_compute_athera_ticket_count")

    def _compute_athera_ticket_count(self):
        for rec in self:
            rec.athera_ticket_count = len(rec.athera_ticket_ids)

    def action_athera_open_tickets(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Weighbridge Tickets"),
            "res_model": "athera.plantation.ticket",
            "view_mode": "list,form",
            "domain": [("sale_id", "=", self.id)],
            "context": {
                "default_sale_id": self.id,
                "default_direction": "out",
                "default_partner_id": self.partner_id.id,
            },
        }


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    athera_ticket_ids = fields.One2many("athera.plantation.ticket", "sale_line_id", string="Weighbridge Tickets")

    @api.depends("athera_ticket_ids.mill_net_final", "athera_ticket_ids.state")
    def _compute_qty_delivered(self):
        return super()._compute_qty_delivered()

    def _prepare_qty_delivered(self):
        """Crop delivered by weighbridge tickets counts the mill net after grading (what the mill pays for)."""
        delivered = super()._prepare_qty_delivered()
        for line in self:
            tickets = line.athera_ticket_ids.filtered(lambda t: t.state == "done")
            if tickets:
                delivered[line] = sum(tickets.mapped("mill_net_final"))
        return delivered
