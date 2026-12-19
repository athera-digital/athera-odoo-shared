from odoo import api, fields, models
from odoo.exceptions import UserError

APPROVAL_STATES = [
    ("none", "Not needed"),
    ("to_request", "To request"),
    ("pending", "Waiting"),
    ("approved", "Approved"),
    ("refused", "Refused"),
]


class AccountPayment(models.Model):
    _inherit = "account.payment"

    athera_approval_ids = fields.One2many("athera.approval.request", "payment_id", string="Approvals")
    athera_approval_count = fields.Integer(string="Approval Requests", compute="_compute_athera_approval")
    athera_approval_state = fields.Selection(APPROVAL_STATES, string="Approval", compute="_compute_athera_approval")

    def _athera_valid_request(self):
        """Latest request for this payment whose amount still matches it."""
        self.ensure_one()
        requests = self.sudo().athera_approval_ids.filtered(
            lambda r: (
                r.state != "cancel"
                and r.currency_id == self.currency_id
                and r.currency_id.compare_amounts(r.amount, self.amount) == 0
            )
        )
        return requests.sorted("id")[-1:]

    @api.depends("amount", "currency_id", "payment_type", "journal_id", "date", "athera_approval_ids.state")
    def _compute_athera_approval(self):
        categories = self.env["athera.approval.category"]
        for payment in self:
            payment.athera_approval_count = len(payment.sudo().athera_approval_ids)
            if not payment.amount or not categories._payment_category(payment):
                payment.athera_approval_state = "none"
                continue
            request = payment._athera_valid_request()
            payment.athera_approval_state = {
                "pending": "pending",
                "approved": "approved",
                "refused": "refused",
            }.get(request.state, "to_request")

    def action_post(self):
        for payment in self:
            if payment.athera_approval_state in ("to_request", "pending", "refused"):
                raise UserError(
                    self.env._(
                        "Payment %(name)s of %(amount)s needs an approved request first: save it as a draft and use "
                        "Request Approval.",
                        name=payment.display_name,
                        amount=payment.currency_id.format(payment.amount),
                    )
                )
        return super().action_post()

    def action_athera_request_approval(self):
        self.ensure_one()
        category = self.env["athera.approval.category"]._payment_category(self)
        if self.state != "draft" or not category or self.athera_approval_state not in ("to_request", "refused"):
            raise UserError(self.env._("This payment does not need a new approval request."))
        request = (
            self.env["athera.approval.request"]
            .sudo()
            .create(
                {
                    "subject": self.env._("Payment to %(partner)s", partner=self.partner_id.display_name or "-"),
                    "category_id": category.id,
                    "company_id": self.company_id.id,
                    "request_owner_id": self.env.uid,
                    "partner_id": self.partner_id.id,
                    "amount": self.amount,
                    "currency_id": self.currency_id.id,
                    "date": fields.Datetime.now(),
                    "reference": self.memo or self.display_name,
                    "payment_id": self.id,
                }
            )
        )
        request.action_submit()
        self.message_post(body=self.env._("Waiting for approval %(name)s.", name=request.name))
        return True

    def action_open_athera_approvals(self):
        self.ensure_one()
        requests = self.sudo().athera_approval_ids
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
