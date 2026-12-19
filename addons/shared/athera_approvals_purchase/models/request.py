from odoo import fields, models
from odoo.exceptions import UserError


class AtheraApprovalRequest(models.Model):
    _inherit = "athera.approval.request"

    purchase_order_id = fields.Many2one(
        "purchase.order", string="Purchase Order", readonly=True, copy=False, index="btree_not_null"
    )
    rfq_ids = fields.One2many("purchase.order", "athera_request_id", string="RFQs")
    purchase_count = fields.Integer(string="Purchases", compute="_compute_purchase_count")

    def _compute_purchase_count(self):
        for rec in self:
            rec.purchase_count = len(rec.sudo().rfq_ids | rec.sudo().purchase_order_id)

    def _on_approved(self):
        super()._on_approved()
        for rec in self.filtered("purchase_order_id"):
            order = rec.purchase_order_id.sudo()
            if order.state == "to approve":
                order.athera_approved_request_id = rec
                order.button_approve()
                order.message_post(body=self.env._("Approved through %(name)s.", name=rec.name))

    def _on_refused(self):
        super()._on_refused()
        for rec in self.filtered("purchase_order_id"):
            rec.purchase_order_id.sudo().message_post(
                body=self.env._("Approval %(name)s refused: %(reason)s", name=rec.name, reason=rec.refuse_reason)
            )

    def action_create_rfq(self):
        """One draft RFQ per vendor (the product's first vendor, else the request's contact)."""
        self.ensure_one()
        if self.state != "approved" or self.kind != "purchase_request":
            raise UserError(self.env._("RFQs are created from approved purchase requests."))
        if self.rfq_ids:
            raise UserError(self.env._("RFQs were already created for this request."))
        by_vendor = {}
        missing = []
        for line in self.product_line_ids:
            sellers = line.product_id.seller_ids.filtered(lambda s: not s.company_id or s.company_id == self.company_id)
            vendor = sellers[:1].partner_id or self.partner_id
            if not vendor:
                missing.append(line.product_id.display_name)
                continue
            by_vendor.setdefault(vendor, []).append(line)
        if missing:
            raise UserError(
                self.env._(
                    "No vendor for: %(products)s. Add a vendor on the product or a contact on the request.",
                    products=", ".join(missing),
                )
            )
        orders = self.env["purchase.order"]
        for vendor, lines in by_vendor.items():
            orders |= self.env["purchase.order"].create(
                {
                    "partner_id": vendor.id,
                    "company_id": self.company_id.id,
                    "origin": self.name,
                    "athera_request_id": self.id,
                    "order_line": [
                        fields.Command.create(
                            {
                                "product_id": line.product_id.id,
                                "name": line.description or line.product_id.display_name,
                                "product_qty": line.quantity,
                                "uom_id": line.uom_id.id,
                            }
                        )
                        for line in lines
                    ],
                }
            )
        self.message_post(body=self.env._("%(count)s RFQ(s) created.", count=len(orders)))
        return self.action_open_purchases()

    def action_open_purchases(self):
        self.ensure_one()
        orders = self.sudo().rfq_ids | self.sudo().purchase_order_id
        action = {
            "type": "ir.actions.act_window",
            "name": self.env._("Purchases"),
            "res_model": "purchase.order",
            "view_mode": "list,form",
            "domain": [("id", "in", orders.ids)],
            "context": {"create": False},
        }
        if len(orders) == 1:
            action.update(view_mode="form", res_id=orders.id)
        return action
