from odoo import fields, models


class SaleOrder(models.Model):
    _inherit = "sale.order"

    athera_pos_order_ids = fields.One2many("pos.order", compute="_compute_athera_pos", string="Room Charges (POS)")
    athera_pos_order_count = fields.Integer(compute="_compute_athera_pos")
    athera_pos_charge_open = fields.Monetary(string="Room Charges to Collect", compute="_compute_athera_pos")

    def _compute_athera_pos(self):
        for order in self:
            pos_orders = (
                self.env["pos.order"].sudo().search([("athera_hotel_stay_id", "in", order.athera_stay_ids.ids)])
            )
            order.athera_pos_order_ids = pos_orders
            order.athera_pos_order_count = len(pos_orders)
            order.athera_pos_charge_open = sum(
                pos_orders.filtered(lambda o: not o.athera_hotel_payment_id).mapped("athera_hotel_charge")
            )

    def action_athera_view_pos_orders(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Room Charges (POS)"),
            "res_model": "pos.order",
            "view_mode": "list,form",
            "domain": [("id", "in", self.athera_pos_order_ids.ids)],
        }
