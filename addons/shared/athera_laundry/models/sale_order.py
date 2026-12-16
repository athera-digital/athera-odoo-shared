from odoo import _, fields, models
from odoo.exceptions import UserError


class SaleOrder(models.Model):
    _inherit = "sale.order"

    athera_laundry_level_id = fields.Many2one(
        "athera.laundry.service.level",
        string="Layanan laundry",
        check_company=True,
        help="Isi untuk order laundry: tiket laundry dibuat otomatis saat order dikonfirmasi.",
    )
    athera_laundry_order_ids = fields.One2many("athera.laundry.order", "sale_order_id", string="Order laundry")
    athera_laundry_order_count = fields.Integer(compute="_compute_athera_laundry_order_count")

    def _compute_athera_laundry_order_count(self):
        for order in self:
            order.athera_laundry_order_count = len(order.athera_laundry_order_ids)

    def action_confirm(self):
        result = super().action_confirm()
        for order in self.filtered(lambda o: o.athera_laundry_level_id and not o.athera_laundry_order_ids):
            order._athera_laundry_create()
        return result

    def _athera_laundry_create(self):
        self.ensure_one()
        if not self.athera_laundry_level_id:
            raise UserError(_("Pilih layanan laundry di order %s dulu.", self.name))
        return self.env["athera.laundry.order"].create(
            {"sale_order_id": self.id, "service_level_id": self.athera_laundry_level_id.id}
        )

    def action_athera_laundry_orders(self):
        self.ensure_one()
        if not self.athera_laundry_order_ids and self.state == "sale":
            self._athera_laundry_create()
        action = {
            "type": "ir.actions.act_window",
            "name": _("Order laundry"),
            "res_model": "athera.laundry.order",
            "view_mode": "list,form",
            "domain": [("sale_order_id", "=", self.id)],
            "context": {"default_sale_order_id": self.id},
        }
        if len(self.athera_laundry_order_ids) == 1:
            action.update(view_mode="form", res_id=self.athera_laundry_order_ids.id)
        return action
