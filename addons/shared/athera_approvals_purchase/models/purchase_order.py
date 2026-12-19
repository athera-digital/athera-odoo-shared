from odoo import fields, models


class PurchaseOrder(models.Model):
    _inherit = "purchase.order"

    athera_request_id = fields.Many2one(
        "athera.approval.request", string="Purchase Request", readonly=True, copy=False, index="btree_not_null"
    )
    athera_approval_ids = fields.One2many("athera.approval.request", "purchase_order_id", string="Approvals")
    athera_approved_request_id = fields.Many2one(
        "athera.approval.request", string="Approved Request", readonly=True, copy=False
    )
    athera_approval_count = fields.Integer(string="Approval Requests", compute="_compute_athera_approval_count")

    def _compute_athera_approval_count(self):
        for order in self:
            order.athera_approval_count = len(order.sudo().athera_approval_ids | order.sudo().athera_request_id)

    def _approval_allowed(self):
        """An approval type for this order replaces CE's rule: only its approved request lets the order through."""
        self.ensure_one()
        if self.env["athera.approval.category"]._po_category(self):
            return bool(self.athera_approved_request_id)
        return super()._approval_allowed()

    def button_confirm(self):
        res = super().button_confirm()
        for order in self.filtered(lambda o: o.state == "to approve"):
            category = self.env["athera.approval.category"]._po_category(order)
            if not category or order.sudo().athera_approval_ids.filtered(lambda r: r.state == "pending"):
                continue
            request = (
                self.env["athera.approval.request"]
                .sudo()
                .create(
                    {
                        "subject": self.env._("Purchase order %(name)s", name=order.name),
                        "category_id": category.id,
                        "company_id": order.company_id.id,
                        "request_owner_id": self.env.uid,
                        "partner_id": order.partner_id.id,
                        "amount": order.amount_total,
                        "currency_id": order.currency_id.id,
                        "reference": order.name,
                        "purchase_order_id": order.id,
                    }
                )
            )
            request.with_user(self.env.uid).sudo().action_submit()
            order.message_post(body=self.env._("Waiting for approval %(name)s.", name=request.name))
        return res

    def button_draft(self):
        """A changed order needs a new approval."""
        pending = self.sudo().athera_approval_ids.filtered(lambda r: r.state in ("new", "pending"))
        pending.write({"state": "cancel"})
        for request in pending:
            request._sync_activities()
        self.athera_approved_request_id = False
        return super().button_draft()

    def action_open_athera_approvals(self):
        self.ensure_one()
        requests = self.sudo().athera_approval_ids | self.sudo().athera_request_id
        action = {
            "type": "ir.actions.act_window",
            "name": self.env._("Approval Requests"),
            "res_model": "athera.approval.request",
            "view_mode": "list,form",
            "domain": [("id", "in", requests.ids)],
            "context": {"create": False},
        }
        if len(requests) == 1:
            action.update(view_mode="form", res_id=requests.id)
        return action
