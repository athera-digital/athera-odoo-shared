from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError


class PosPaymentMethod(models.Model):
    _inherit = "pos.payment.method"

    athera_hotel_room_charge = fields.Boolean(
        string="Charge to Room",
        help="Customer Account method for hotel guests: only in-house guests, collected at check-out.",
    )

    @api.constrains("athera_hotel_room_charge", "type")
    def _check_athera_room_charge(self):
        for method in self.filtered("athera_hotel_room_charge"):
            if method.type != "pay_later":
                raise ValidationError(self.env._("Charge to Room must be a Customer Account payment method."))

    def _create_pay_later_payment_line(
        self, session, amount, account=None, message=None, partner=None, *args, **kwargs
    ):
        lines = super()._create_pay_later_payment_line(session, amount, account, message, partner, *args, **kwargs)
        if self.athera_hotel_room_charge and lines:
            # Guest already checked out and paid: settle the new receivable with the check-out payment.
            receivable = (
                lines.move_id.line_ids.filtered(
                    lambda line: line.partner_id == partner and line.account_id.account_type == "asset_receivable"
                )
                - lines
            )
            orders = session.order_ids.filtered(
                lambda o: o.partner_id == partner and o.athera_hotel_payment_id and o.athera_hotel_stay_id
            )
            credits = orders.athera_hotel_payment_id.move_id.line_ids.filtered(
                lambda line: line.account_id == receivable.account_id and not line.reconciled
            )
            if receivable and credits:
                (receivable | credits).reconcile()
        return lines


class PosOrder(models.Model):
    _inherit = "pos.order"

    athera_hotel_stay_id = fields.Many2one(
        "athera.hotel.stay", string="Room Stay", readonly=True, index="btree_not_null", copy=False
    )
    athera_hotel_charge = fields.Monetary(
        string="Charged to Room", compute="_compute_athera_hotel_charge", store=True, currency_field="currency_id"
    )
    athera_hotel_payment_id = fields.Many2one("account.payment", string="Paid at Check-out", readonly=True, copy=False)

    @api.depends("payment_ids.amount", "payment_ids.payment_method_id.athera_hotel_room_charge")
    def _compute_athera_hotel_charge(self):
        for order in self:
            order.athera_hotel_charge = sum(
                order.payment_ids.filtered("payment_method_id.athera_hotel_room_charge").mapped("amount")
            )

    def action_pos_order_paid(self):
        result = super().action_pos_order_paid()
        for order in self.filtered(lambda o: o.payment_ids.payment_method_id.filtered("athera_hotel_room_charge")):
            order._athera_link_stay()
        return result

    def _athera_link_stay(self):
        self.ensure_one()
        stay = (
            self.env["athera.hotel.stay"]
            .sudo()
            .search(
                [
                    ("guest_id", "=", self.partner_id.id),
                    ("company_id", "=", self.company_id.id),
                    ("state", "=", "checked_in"),
                ],
                limit=1,
            )
            if self.partner_id
            else False
        )
        if not stay:
            raise UserError(
                self.env._(
                    "Charge to Room is only for guests in house: choose the guest as customer (%s is not checked in).",
                    self.partner_id.name or "-",
                )
            )
        self.athera_hotel_stay_id = stay

    def _athera_receivable_lines(self):
        """Open receivables of the guest left by closed POS sessions for these orders."""
        lines = self.env["account.move.line"]
        for session in self.session_id.filtered(lambda s: s.state == "closed"):
            lines |= self.env["account.move.line"].search(
                [
                    ("partner_id", "in", self.partner_id.ids),
                    ("account_id.account_type", "=", "asset_receivable"),
                    ("reconciled", "=", False),
                    ("balance", ">", 0),
                    ("move_id.journal_id", "=", session.config_id.closing_journal_id.id),
                    ("move_id.ref", "ilike", session.name),
                    ("parent_state", "=", "posted"),
                ]
            )
        return lines
