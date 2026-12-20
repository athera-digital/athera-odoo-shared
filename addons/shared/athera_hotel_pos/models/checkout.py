from odoo import api, fields, models


class AtheraHotelCheckoutWizard(models.TransientModel):
    _inherit = "athera.hotel.checkout.wizard"

    pos_charge_amount = fields.Monetary(string="Room Charges (POS)", compute="_compute_summary")

    def _pos_orders(self):
        return (
            self.env["pos.order"]
            .sudo()
            .search([("athera_hotel_stay_id", "in", self.stay_ids.ids), ("athera_hotel_payment_id", "=", False)])
        )

    @api.depends("stay_ids", "order_id")
    def _compute_summary(self):
        for wizard in self:
            wizard.pos_charge_amount = sum(wizard._pos_orders().mapped("athera_hotel_charge"))
        super()._compute_summary()

    def _extra_due(self):
        return self.pos_charge_amount

    def _settle_extra(self):
        """Collect POS room charges from the guest: pay the receivables of closed sessions, prepay open ones."""
        result = super()._settle_extra()
        orders = self._pos_orders()
        if not orders:
            return result
        folio = self.order_id
        for guest in orders.partner_id:
            guest_orders = orders.filtered(lambda o, g=guest: o.partner_id == g)
            posted = guest_orders.filtered(lambda o: o.session_id.state == "closed")
            unposted = guest_orders - posted
            if posted:
                lines = posted._athera_receivable_lines().with_env(self.env)
                payment = folio._athera_register_payment(lines, self.journal_id)
                posted.athera_hotel_payment_id = payment[:1]
            if unposted:
                # Session still open: the guest pays now, the credit settles the receivable when the session closes.
                advance = (
                    self.env["account.payment"]
                    .sudo()
                    .create(
                        {
                            "payment_type": "inbound",
                            "partner_type": "customer",
                            "partner_id": guest.id,
                            "amount": sum(unposted.mapped("athera_hotel_charge")),
                            "journal_id": self.journal_id.id,
                            "date": fields.Date.context_today(self),
                            "memo": self.env._("Room charges %s", folio.name),
                            "athera_hotel_order_id": folio.id,
                        }
                    )
                )
                advance.action_post()
                unposted.athera_hotel_payment_id = advance
        return result
