from urllib.parse import quote

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import format_date

SOURCES = [
    ("walk_in", "Walk-in"),
    ("phone", "Phone / WhatsApp"),
    ("ota", "OTA"),
    ("agent", "Travel Agent"),
    ("corporate", "Corporate"),
    ("website", "Website"),
]
HOTEL_STATUSES = [
    ("draft", "Quotation"),
    ("confirmed", "Confirmed"),
    ("checked_in", "Checked In"),
    ("checked_out", "Checked Out"),
    ("no_show", "No-show"),
    ("cancel", "Cancelled"),
]
LONG_STAY_NIGHTS = 30


def wa_phone(phone):
    digits = "".join(ch for ch in phone or "" if ch.isdigit())
    if digits.startswith("0"):
        digits = "62" + digits[1:]
    return digits if len(digits) >= 8 else ""


class SaleOrder(models.Model):
    _inherit = "sale.order"

    athera_is_hotel = fields.Boolean(string="Hotel Reservation", index=True, copy=True)
    athera_arrival = fields.Date(string="Arrival")
    athera_departure = fields.Date(string="Departure")
    athera_nights = fields.Integer(string="Nights", compute="_compute_athera_nights", store=True)
    athera_source = fields.Selection(SOURCES, string="Booking Source", default="walk_in")
    athera_agent_name = fields.Char(string="OTA / Agent")
    athera_commission = fields.Float(string="Commission (%)", help="Memo only: the OTA or agent commission.")
    athera_special_request = fields.Text(string="Special Request")
    athera_stay_ids = fields.One2many("athera.hotel.stay", "order_id", string="Rooms")
    athera_room_count = fields.Integer(string="Rooms Booked", compute="_compute_athera_room_count")
    athera_hotel_status = fields.Selection(
        HOTEL_STATUSES, string="Stay Status", compute="_compute_athera_hotel_status", store=True, index=True
    )
    athera_balance = fields.Monetary(string="Balance Due", compute="_compute_athera_balance")
    athera_city_ledger = fields.Boolean(
        string="City Ledger",
        compute="_compute_athera_city_ledger",
        store=True,
        readonly=False,
        help="Invoiced to a company or travel agent and paid later: check-out does not ask for payment.",
    )
    athera_long_stay = fields.Boolean(compute="_compute_athera_nights", store=True)
    athera_availability_warning = fields.Char(string="Availability", compute="_compute_athera_availability")

    @api.depends("athera_arrival", "athera_departure")
    def _compute_athera_nights(self):
        for order in self:
            nights = (
                (order.athera_departure - order.athera_arrival).days
                if order.athera_arrival and order.athera_departure
                else 0
            )
            order.athera_nights = nights
            order.athera_long_stay = nights > LONG_STAY_NIGHTS

    @api.depends("athera_stay_ids")
    def _compute_athera_room_count(self):
        for order in self:
            order.athera_room_count = len(order.athera_stay_ids)

    @api.depends("state", "athera_stay_ids.state")
    def _compute_athera_hotel_status(self):
        for order in self:
            states = set(order.athera_stay_ids.mapped("state")) - {"cancel"}
            if not order.athera_is_hotel:
                order.athera_hotel_status = False
            elif order.state == "cancel":
                order.athera_hotel_status = "cancel"
            elif order.state in ("draft", "sent") or not states:
                order.athera_hotel_status = "draft"
            elif "checked_in" in states:
                order.athera_hotel_status = "checked_in"
            elif states == {"no_show"}:
                order.athera_hotel_status = "no_show"
            elif "confirmed" in states:
                order.athera_hotel_status = "confirmed"
            else:
                order.athera_hotel_status = "checked_out"

    @api.depends("invoice_ids.amount_residual", "invoice_ids.state", "amount_total", "order_line.qty_invoiced")
    def _compute_athera_balance(self):
        for order in self:
            invoices = order.invoice_ids.filtered(lambda move: move.state == "posted")
            open_amount = sum(move.amount_residual_signed for move in invoices)
            order.athera_balance = open_amount + order._athera_uninvoiced_amount()

    def _athera_uninvoiced_amount(self):
        """Delivered but not yet invoiced, tax included, less deposits not yet deducted on a final invoice."""
        self.ensure_one()
        total = 0.0
        for line in self.order_line.filtered(lambda line: not line.display_type):
            if line.is_downpayment:
                taxes = line.tax_ids.compute_all(line.price_unit, line.currency_id, 1.0)
                total -= taxes["total_included"] * line.qty_invoiced
            elif line.qty_to_invoice > 0 and line.product_uom_qty:
                total += line.price_total * line.qty_to_invoice / line.product_uom_qty
        return total

    @api.depends("partner_invoice_id", "athera_source")
    def _compute_athera_city_ledger(self):
        for order in self:
            order.athera_city_ledger = order.athera_source in ("agent", "corporate") or bool(
                order.partner_invoice_id.commercial_partner_id.is_company
            )

    @api.depends("athera_stay_ids.room_type_id", "athera_stay_ids.arrival", "athera_stay_ids.departure", "state")
    def _compute_athera_availability(self):
        for order in self:
            order.athera_availability_warning = order._athera_shortage() if order.state in ("draft", "sent") else ""

    def _athera_shortage(self):
        """Text listing room types and nights without enough free rooms, empty when everything fits."""
        self.ensure_one()
        problems = []
        stays = self.athera_stay_ids.filtered(lambda s: s.state != "cancel" and s.arrival and s.departure)
        for product in stays.room_type_id:
            group = stays.filtered(lambda s, p=product: s.room_type_id == p)
            start, end = min(group.mapped("arrival")), max(group.mapped("departure"))
            free = product.product_tmpl_id._athera_free_by_night(start, end, exclude_stays=group)
            for night, count in sorted(free.items()):
                needed = len(group.filtered(lambda s, n=night: s.arrival <= n < s.departure))
                if needed > count:
                    problems.append(
                        self.env._(
                            "%(type)s on %(night)s: %(free)s free, %(needed)s needed",
                            type=product.name,
                            night=format_date(self.env, night),
                            free=max(count, 0),
                            needed=needed,
                        )
                    )
        return "; ".join(problems)

    @api.onchange("athera_arrival", "athera_departure")
    def _onchange_athera_dates(self):
        if self.state in ("draft", "sent"):
            for stay in self.athera_stay_ids:
                stay.arrival, stay.departure = self.athera_arrival, self.athera_departure

    def write(self, vals):
        result = super().write(vals)
        if {"athera_arrival", "athera_departure", "pricelist_id"} & set(vals):
            for order in self.filtered(lambda o: o.athera_is_hotel and o.state in ("draft", "sent")):
                if order.athera_arrival and order.athera_departure:
                    stays = order.athera_stay_ids
                    if {"athera_arrival", "athera_departure"} & set(vals):
                        stays.write({"arrival": order.athera_arrival, "departure": order.athera_departure})
                    else:
                        stays._athera_sync_line()
        return result

    # ------------------------------------------------------------------ confirm / cancel

    def action_confirm(self):
        hotel = self.filtered("athera_is_hotel")
        for order in hotel:
            stays = order.athera_stay_ids.filtered(lambda s: s.state == "draft")
            if not stays:
                raise UserError(self.env._("Add at least one room to reservation %s.", order.name))
            shortage = order._athera_shortage()
            if shortage and not self.env.user.has_group("athera_hotel.group_manager"):
                raise UserError(
                    self.env._("Not enough free rooms for %(order)s: %(detail)s", order=order.name, detail=shortage)
                )
        result = super().action_confirm()
        # The double-booking constraint runs here, also for managers.
        hotel.athera_stay_ids.filtered(lambda s: s.state == "draft").sudo().write({"state": "confirmed"})
        return result

    def _action_cancel(self):
        result = super()._action_cancel()
        self.athera_stay_ids.filtered(lambda s: s.state in ("draft", "confirmed")).sudo().write({"state": "cancel"})
        return result

    def action_draft(self):
        result = super().action_draft()
        self.athera_stay_ids.filtered(lambda s: s.state == "cancel").sudo().write({"state": "draft"})
        return result

    # ------------------------------------------------------------------ front office

    def action_athera_checkin(self):
        self.ensure_one()
        stay = self.athera_stay_ids.filtered(lambda s: s.state == "confirmed")[:1]
        if not stay:
            raise UserError(self.env._("No confirmed room left to check in on %s.", self.name))
        return stay.action_checkin()

    def action_athera_checkout(self):
        self.ensure_one()
        wizard = self.env["athera.hotel.checkout.wizard"].create(
            {"order_id": self.id, "stay_ids": [(6, 0, self.env.context.get("athera_stay_ids") or [])]}
        )
        return wizard._action_open()

    def action_athera_view_stays(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Rooms"),
            "res_model": "athera.hotel.stay",
            "view_mode": "list,form",
            "domain": [("order_id", "=", self.id)],
            "context": {"default_order_id": self.id},
        }

    def action_athera_send_confirmation(self):
        """Booking confirmation by e-mail (template + PDF)."""
        self.ensure_one()
        template = self.env.ref("athera_hotel.mail_template_confirmation")
        return {
            "type": "ir.actions.act_window",
            "res_model": "mail.compose.message",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_model": "sale.order",
                "default_res_ids": self.ids,
                "default_template_id": template.id,
                "default_composition_mode": "comment",
                "force_email": True,
            },
        }

    def action_athera_whatsapp(self):
        self.ensure_one()
        phone = wa_phone(self.partner_id.phone)
        if not phone:
            raise UserError(self.env._("%s has no usable phone number.", self.partner_id.display_name))
        text = self.env._(
            "Hello %(name)s, your reservation %(order)s at %(company)s is confirmed: %(rooms)s room(s), "
            "%(start)s – %(end)s. Check-in from %(checkin)s. Thank you.",
            name=self.partner_id.name,
            order=self.name,
            company=self.company_id.name,
            rooms=len(self.athera_stay_ids.filtered(lambda s: s.state != "cancel")),
            start=format_date(self.env, self.athera_arrival),
            end=format_date(self.env, self.athera_departure),
            checkin="{:02d}:{:02d}".format(*divmod(round(self.company_id.athera_hotel_checkin_hour * 60), 60)),
        )
        return {
            "type": "ir.actions.act_url",
            "url": f"https://wa.me/{phone}?text={quote(text, safe='')}",
            "target": "new",
        }


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    athera_stay_id = fields.Many2one("athera.hotel.stay", string="Room Stay", index="btree_not_null", copy=False)

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        for line in lines.filtered(lambda line: line.athera_stay_id and line.athera_stay_id.sale_line_id != line):
            room = line.athera_stay_id.room_id.name
            if room and room not in (line.name or ""):
                line.name = self.env._("%(name)s (room %(room)s)", name=line.name, room=room)
        return lines


class SaleOrderPayment(models.Model):
    _inherit = "sale.order"

    athera_payment_ids = fields.One2many("account.payment", "athera_hotel_order_id", string="Hotel Payments")
    athera_payment_count = fields.Integer(compute="_compute_athera_payment_count")

    def _compute_athera_payment_count(self):
        for order in self:
            order.athera_payment_count = len(order.athera_payment_ids)

    def action_athera_view_payments(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Payments"),
            "res_model": "account.payment",
            "view_mode": "list,form",
            "domain": [("athera_hotel_order_id", "=", self.id)],
        }

    def _athera_register_payment(self, lines, journal, amount=None):
        """Pay open receivable ``lines`` (journal items) with ``journal``; the payment is linked to the folio."""
        self.ensure_one()
        lines = lines.filtered(lambda line: not line.reconciled and line.amount_residual)
        if not lines:
            return self.env["account.payment"]
        values = {"journal_id": journal.id, "payment_date": fields.Date.context_today(self)}
        if amount is not None:
            values["amount"] = amount
        register = (
            self.env["account.payment.register"]
            .with_context(active_model="account.move.line", active_ids=lines.ids)
            .create(values)
        )
        payments = register._create_payments()
        payments.athera_hotel_order_id = self
        return payments

    def _athera_open_lines(self):
        """Open receivable items of this folio's posted invoices."""
        self.ensure_one()
        return self.invoice_ids.filtered(lambda move: move.state == "posted").line_ids.filtered(
            lambda line: line.account_id.account_type == "asset_receivable" and not line.reconciled
        )

    def _athera_folio_due(self):
        """What the folio still asks: open invoices + delivered not invoiced − deposits not yet deducted."""
        self.ensure_one()
        lines = self.order_line.filtered(
            lambda line: (
                line.qty_delivered_method == "manual"
                and not line.is_downpayment
                and not line.display_type
                and line not in self.athera_stay_ids.sale_line_id
            )
        )
        extras = sum(
            line.price_total * (1 - line.qty_delivered / line.product_uom_qty)
            for line in lines
            if line.product_uom_qty and line.product_id.invoice_policy == "delivery"
        )
        return self.athera_balance + extras

    def _athera_final_invoice(self):
        """Extras count as delivered; invoice delivered nights + extras, deposits deducted, and post."""
        self.ensure_one()
        for line in self.order_line.filtered(
            lambda line: (
                line.qty_delivered_method == "manual"
                and not line.is_downpayment
                and not line.display_type
                and line not in self.athera_stay_ids.sale_line_id
            )
        ):
            line.qty_delivered = line.product_uom_qty
        if not self._get_invoiceable_lines(final=True).filtered(lambda line: not line.display_type):
            return self.env["account.move"]
        invoices = self._create_invoices(final=True)
        invoices.filtered(lambda move: move.state == "draft").action_post()
        return invoices
