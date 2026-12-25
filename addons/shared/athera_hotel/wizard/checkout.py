from odoo import api, fields, models
from odoo.exceptions import UserError


class AtheraHotelCheckoutWizard(models.TransientModel):
    _name = "athera.hotel.checkout.wizard"
    _description = "Check-out"

    order_id = fields.Many2one("sale.order", required=True, ondelete="cascade")
    company_id = fields.Many2one(related="order_id.company_id")
    currency_id = fields.Many2one(related="order_id.currency_id")
    stay_ids = fields.Many2many(
        "athera.hotel.stay",
        string="Rooms Checking Out",
        domain="[('order_id', '=', order_id), ('state', '=', 'checked_in')]",
    )
    is_last = fields.Boolean(string="Last Rooms", compute="_compute_summary")
    city_ledger = fields.Boolean(related="order_id.athera_city_ledger")
    invoice_partner_id = fields.Many2one(related="order_id.partner_invoice_id", string="Invoice To")
    nights_posted = fields.Integer(compute="_compute_summary")
    room_amount = fields.Monetary(string="Room Nights", compute="_compute_summary")
    extras_amount = fields.Monetary(string="Extras", compute="_compute_summary")
    deposit_amount = fields.Monetary(string="Deposits Paid", compute="_compute_summary")
    folio_balance = fields.Monetary(string="Folio Balance", compute="_compute_summary")
    amount_due = fields.Monetary(string="To Pay Now", compute="_compute_summary")
    journal_id = fields.Many2one(
        "account.journal",
        string="Paid With",
        domain="[('type', 'in', ('cash', 'bank')), ('company_id', '=', company_id)]",
    )

    @api.model_create_multi
    def create(self, vals_list):
        wizards = super().create(vals_list)
        for wizard in wizards.filtered(lambda w: not w.stay_ids):
            wizard.stay_ids = wizard.order_id.athera_stay_ids.filtered(lambda s: s.state == "checked_in")
        return wizards

    def _action_open(self):
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Check-out"),
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }

    def _extra_due(self):
        """Hook: other charges collected at check-out (POS charge to room in ``athera_hotel_pos``)."""
        return 0.0

    @api.depends("stay_ids", "order_id")
    def _compute_summary(self):
        for wizard in self:
            order = wizard.order_id
            in_house = order.athera_stay_ids.filtered(lambda s: s.state == "checked_in")
            wizard.is_last = not (in_house - wizard.stay_ids)
            room_lines = order.athera_stay_ids.sale_line_id
            wizard.nights_posted = sum(order.athera_stay_ids.mapped("nights_posted"))
            wizard.room_amount = sum(
                line.price_total * line.qty_delivered / line.product_uom_qty
                for line in room_lines
                if line.product_uom_qty
            )
            extras = order.order_line - room_lines
            wizard.extras_amount = sum(
                extras.filtered(lambda line: not line.display_type and not line.is_downpayment).mapped("price_total")
            )
            wizard.deposit_amount = sum(
                line.tax_ids.compute_all(line.price_unit, line.currency_id, 1.0)["total_included"] * line.qty_invoiced
                for line in order.order_line.filtered("is_downpayment")
            )
            wizard.folio_balance = order._athera_folio_due() if wizard.is_last else 0.0
            wizard.amount_due = (0.0 if wizard.city_ledger else wizard.folio_balance) + wizard._extra_due()

    def action_confirm(self):
        self.ensure_one()
        order = self.order_id
        if not self.stay_ids or any(stay.state != "checked_in" for stay in self.stay_ids):
            raise UserError(self.env._("Choose rooms that are checked in."))
        if self.amount_due > 0 and not self.journal_id:
            raise UserError(self.env._("Choose how the guest pays %s.", self.currency_id.format(self.amount_due)))
        self._settle_extra()
        if self.is_last:
            order._athera_final_invoice()
            if not self.city_ledger and order._athera_open_lines():
                order._athera_register_payment(order._athera_open_lines(), self.journal_id)
            order.invalidate_recordset()
            if not self.city_ledger and order.currency_id.compare_amounts(order.athera_balance, 0) > 0:
                raise UserError(self.env._("The folio still has a balance: it cannot be checked out."))
        self.stay_ids.sudo().write({"state": "checked_out", "checkout_date": fields.Datetime.now()})
        rooms = self.stay_ids.room_id.sudo()
        rooms.write({"hk_status": "dirty"})
        for room in rooms:
            room.activity_schedule(
                "athera_hotel.activity_clean_room",
                summary=self.env._("Clean room %s after check-out", room.name),
                user_id=self.env.uid,
            )
        return {"type": "ir.actions.act_window_close"}

    def _settle_extra(self):
        """Hook: settle the charges of ``_extra_due``."""
        return True
