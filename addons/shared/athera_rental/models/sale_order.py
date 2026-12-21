import math
import re
from datetime import timedelta
from urllib.parse import quote

from odoo import Command, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import format_datetime

STATUSES = [
    ("draft", "Quotation"),
    ("booked", "Booked"),
    ("picked", "Picked Up"),
    ("late", "Late"),
    ("returned", "Returned"),
    ("cancel", "Cancelled"),
]


def wa_phone(phone):
    """Digits for wa.me: 08… / +62 8… / 8… → 628…; empty when it cannot be a phone number."""
    digits = re.sub(r"\D", "", phone or "")
    if digits.startswith("0"):
        digits = "62" + digits[1:]
    elif digits.startswith("8"):
        digits = "62" + digits
    return digits if 10 <= len(digits) <= 15 else ""


class SaleOrder(models.Model):
    _inherit = "sale.order"

    athera_is_rental = fields.Boolean(string="Rental", index=True, copy=True)
    athera_pickup_date = fields.Datetime(string="Pick-up", tracking=True)
    athera_return_date = fields.Datetime(string="Return", tracking=True)
    athera_duration_label = fields.Char(string="Duration", compute="_compute_athera_duration_label")
    athera_late = fields.Boolean(string="Late Return", copy=False, readonly=True, index=True)
    athera_reminder_sent = fields.Boolean(string="Return Reminder Sent", copy=False, readonly=True)
    athera_rental_status = fields.Selection(
        STATUSES,
        string="Rental Status",
        compute="_compute_athera_rental_status",
        store=True,
        index=True,
        tracking=True,
    )
    athera_picking_ids = fields.One2many("stock.picking", "athera_rental_order_id", string="Rental Transfers")
    athera_picking_count = fields.Integer(compute="_compute_athera_picking_count")
    athera_deposit_amount = fields.Monetary(
        string="Deposit", compute="_compute_athera_deposit_amount", store=True, currency_field="currency_id"
    )
    athera_deposit_refund_id = fields.Many2one("account.move", string="Deposit Refund", copy=False, readonly=True)
    athera_has_pickup = fields.Boolean(compute="_compute_athera_todo")
    athera_has_return = fields.Boolean(compute="_compute_athera_todo")

    # ------------------------------------------------------------------ computes

    def _athera_rental_hours(self):
        """Rental duration in hours, after the company's grace time (never below 1 hour)."""
        self.ensure_one()
        if not self.athera_pickup_date or not self.athera_return_date:
            return 0
        hours = (self.athera_return_date - self.athera_pickup_date).total_seconds() / 3600
        grace = (self.company_id or self.env.company).athera_rental_grace_hours
        whole_days = math.floor(hours / 24)
        if hours - whole_days * 24 <= grace and whole_days:
            hours = whole_days * 24
        return max(1, math.ceil(hours - 1e-9))

    @api.depends("athera_pickup_date", "athera_return_date")
    def _compute_athera_duration_label(self):
        for order in self:
            hours = order._athera_rental_hours() if order.athera_is_rental else 0
            if not hours:
                order.athera_duration_label = False
            elif hours % 24:
                order.athera_duration_label = self.env._(
                    "%(days)s day(s) %(hours)s hour(s)", days=hours // 24, hours=hours % 24
                )
            else:
                order.athera_duration_label = self.env._("%s day(s)", hours // 24)

    @api.depends(
        "athera_is_rental", "state", "athera_late", "order_line.athera_qty_picked", "order_line.athera_qty_returned"
    )
    def _compute_athera_rental_status(self):
        for order in self:
            lines = order.order_line.filtered("athera_is_rental")
            if not order.athera_is_rental:
                order.athera_rental_status = False
            elif order.state == "cancel":
                order.athera_rental_status = "cancel"
            elif order.state != "sale":
                order.athera_rental_status = "draft"
            elif lines and all(line.athera_qty_returned >= line.product_uom_qty for line in lines):
                order.athera_rental_status = "returned"
            elif order.athera_late:
                order.athera_rental_status = "late"
            elif any(line.athera_qty_picked for line in lines):
                order.athera_rental_status = "picked"
            else:
                order.athera_rental_status = "booked"

    @api.depends("order_line.product_uom_qty", "order_line.athera_is_rental", "order_line.product_id")
    def _compute_athera_deposit_amount(self):
        for order in self:
            order.athera_deposit_amount = sum(
                line.product_id.athera_deposit * line.product_uom_qty
                for line in order.order_line.filtered("athera_is_rental")
            )

    def _compute_athera_picking_count(self):
        for order in self:
            order.athera_picking_count = len(order.athera_picking_ids)

    @api.depends("order_line.athera_qty_picked", "order_line.athera_qty_returned", "state")
    def _compute_athera_todo(self):
        for order in self:
            lines = order.order_line.filtered("athera_is_rental")
            order.athera_has_pickup = order.state == "sale" and any(
                line.athera_qty_picked < line.product_uom_qty for line in lines
            )
            order.athera_has_return = order.state == "sale" and any(
                line.athera_qty_returned < line.athera_qty_picked for line in lines
            )

    # ------------------------------------------------------------------ checks

    @api.constrains("athera_is_rental", "athera_pickup_date", "athera_return_date")
    def _check_athera_period(self):
        for order in self.filtered("athera_is_rental"):
            if (
                order.athera_pickup_date
                and order.athera_return_date
                and order.athera_return_date <= order.athera_pickup_date
            ):
                raise ValidationError(self.env._("The return must be after the pick-up (%s).", order.display_name))

    @api.onchange("athera_pickup_date", "athera_return_date")
    def _onchange_athera_period(self):
        if self.state in ("draft", "sent"):
            self.order_line.filtered("athera_is_rental")._compute_price_unit()

    def action_athera_update_prices(self):
        """Re-price the rental lines after a change of period (quotations only)."""
        for order in self.filtered(lambda o: o.state in ("draft", "sent")):
            order.order_line.filtered("athera_is_rental").with_context(
                force_price_recomputation=True
            )._compute_price_unit()

    # ------------------------------------------------------------------ confirm

    def _athera_check_availability(self):
        is_manager = self.env.user.has_group("athera_rental.group_manager")
        for order in self.filtered("athera_is_rental"):
            if not order.athera_pickup_date or not order.athera_return_date:
                raise UserError(self.env._("Set the pick-up and return of %s.", order.display_name))
            if order.company_id.athera_rental_overbooking and is_manager:
                continue
            for line in order.order_line.filtered("athera_is_rental"):
                if line.product_id.is_storable:
                    free = line._athera_free_units(order.athera_pickup_date, order.athera_return_date)
                    if free < line.product_uom_qty:
                        raise UserError(
                            self.env._(
                                "%(product)s: only %(free)s unit(s) free from %(start)s to %(end)s.",
                                product=line.product_id.display_name,
                                free=max(free, 0),
                                start=format_datetime(self.env, order.athera_pickup_date),
                                end=format_datetime(self.env, order.athera_return_date),
                            )
                        )
                busy = line.athera_lot_ids & line._athera_busy_lots()
                if busy:
                    raise UserError(
                        self.env._("Serials already booked for this period: %s", ", ".join(busy.mapped("name")))
                    )

    def action_confirm(self):
        self._athera_check_availability()
        rentals = self.filtered("athera_is_rental")
        for order in rentals.filtered("athera_deposit_amount"):
            if not order.company_id.athera_rental_deposit_account_id:
                raise UserError(
                    self.env._("Set the deposit account in Rental settings before confirming %s.", order.display_name)
                )
            order._athera_add_line("deposit", order.athera_deposit_amount, self.env._("Security deposit"))
        return super().action_confirm()

    def _athera_add_line(self, kind, amount, name, quantity=1):
        self.ensure_one()
        product = self._athera_line_product(kind)
        return self.env["sale.order.line"].create(
            {
                "order_id": self.id,
                "product_id": product.product_variant_id.id,
                "name": name,
                "product_uom_qty": quantity,
                "price_unit": amount,
                "technical_price_unit": amount,
                "tax_ids": [Command.set(product.taxes_id._filter_taxes_by_company(self.company_id).ids)],
                "athera_rental_kind": kind,
            }
        )

    def _athera_line_product(self, kind):
        """Service product of an added rental line (deposit / late / damage); glue modules add kinds."""
        return self.env.ref(f"athera_rental.product_{kind}")

    # ------------------------------------------------------------------ pick-up / return

    def _athera_open_wizard(self, mode):
        self.ensure_one()
        wizard = self.env["athera.rental.wizard"].create({"order_id": self.id, "mode": mode})
        wizard._fill_lines()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Pick-up") if mode == "pickup" else self.env._("Return"),
            "res_model": "athera.rental.wizard",
            "res_id": wizard.id,
            "view_mode": "form",
            "target": "new",
        }

    def action_athera_pickup(self):
        return self._athera_open_wizard("pickup")

    def action_athera_return(self):
        return self._athera_open_wizard("return")

    def _athera_transfer(self, kind, moves, dest=None):
        """Validated internal picking for (line, qty, lots) tuples: pick-up (stock → rented) or return."""
        self.ensure_one()
        warehouse = self.warehouse_id or self.env["stock.warehouse"].search(
            [("company_id", "=", self.company_id.id)], limit=1
        )
        out_type, in_type = warehouse._athera_rental_types()
        picking_type = out_type if kind == "pickup" else in_type
        source = picking_type.default_location_src_id
        dest = dest or picking_type.default_location_dest_id
        Picking = self.env["stock.picking"].sudo()
        picking = Picking.create(
            {
                "picking_type_id": picking_type.id,
                "location_id": source.id,
                "location_dest_id": dest.id,
                "partner_id": self.partner_id.id,
                "origin": self.name,
                "athera_rental_order_id": self.id,
                "move_ids": [
                    Command.create(
                        {
                            "product_id": line.product_id.id,
                            "product_uom_qty": qty,
                            "uom_id": line.product_id.uom_id.id,
                            "location_id": source.id,
                            "location_dest_id": dest.id,
                            "description_picking": line.name,
                        }
                    )
                    for line, qty, _lots in moves
                ],
            }
        )
        picking.action_confirm()
        for move, (line, qty, lots) in zip(picking.move_ids, moves, strict=True):
            move.move_line_ids.unlink()
            if lots:
                move.move_line_ids = [
                    Command.create(
                        {
                            "product_id": line.product_id.id,
                            "lot_id": lot.id,
                            "quantity": 1,
                            "location_id": source.id,
                            "location_dest_id": dest.id,
                            "picking_id": picking.id,
                        }
                    )
                    for lot in lots
                ]
            else:
                move.move_line_ids = [
                    Command.create(
                        {
                            "product_id": line.product_id.id,
                            "quantity": qty,
                            "location_id": source.id,
                            "location_dest_id": dest.id,
                            "picking_id": picking.id,
                        }
                    )
                ]
            move.picked = True
        picking.with_context(skip_backorder=True, cancel_backorder=True, skip_sms=True)._action_done()
        return picking

    def _athera_late_fee(self, line, returned_at, qty):
        """(fee, label) for `qty` units of `line` returned at `returned_at`; fee 0 when on time."""
        grace = timedelta(hours=self.company_id.athera_rental_grace_hours)
        late = returned_at - self.athera_return_date - grace
        if late <= timedelta(0):
            return 0.0, False
        hours = math.ceil(late.total_seconds() / 3600)
        product = line.product_id.product_tmpl_id
        today = fields.Date.context_today(self)
        if hours < 24:
            unit_fee, count, unit = (
                product._athera_unit_fee("hour", self.currency_id, self.company_id, today),
                hours,
                "hour",
            )
        else:
            unit_fee, count, unit = (
                product._athera_unit_fee("day", self.currency_id, self.company_id, today),
                math.ceil(hours / 24),
                "day",
            )
        label = self.env._(
            "Late return %(product)s: %(count)s %(unit)s × %(qty)s unit(s)",
            product=line.product_id.display_name,
            count=count,
            unit=self.env._("hour(s)") if unit == "hour" else self.env._("day(s)"),
            qty=qty,
        )
        return self.currency_id.round(unit_fee * count * qty), label

    def _athera_refund_deposit(self):
        """Credit note for the invoiced deposit; an uninvoiced deposit line is set to zero instead."""
        self.ensure_one()
        deposit_lines = self.order_line.filtered(lambda line: line.athera_rental_kind == "deposit")
        if not deposit_lines or self.athera_deposit_refund_id:
            return False
        invoiced = deposit_lines.invoice_lines.filtered(lambda aml: aml.parent_state == "posted")
        if not invoiced:
            deposit_lines.with_context(sale_write_from_compute=True).product_uom_qty = 0
            return False
        source = invoiced[0]
        refund = (
            self.env["account.move"]
            .sudo()
            .create(
                {
                    "move_type": "out_refund",
                    "partner_id": source.move_id.partner_id.id,
                    "invoice_origin": self.name,
                    "ref": self.env._("Deposit refund %s", self.name),
                    "reversed_entry_id": source.move_id.id,
                    "currency_id": source.currency_id.id,
                    "invoice_line_ids": [
                        Command.create(
                            {
                                "product_id": line.product_id.id,
                                "name": line.name,
                                "quantity": line.quantity,
                                "price_unit": line.price_unit,
                                "account_id": line.account_id.id,
                                "tax_ids": [Command.set(line.tax_ids.ids)],
                            }
                        )
                        for line in invoiced
                    ],
                }
            )
        )
        refund.action_post()
        self.athera_deposit_refund_id = refund
        self.message_post(body=self.env._("Deposit refunded: %s", refund._get_html_link()))
        return refund

    # ------------------------------------------------------------------ buttons

    def action_athera_view_pickings(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id("stock.action_picking_tree_all")
        action["domain"] = [("athera_rental_order_id", "=", self.id)]
        action["context"] = {"create": False}
        return action

    def action_athera_whatsapp(self):
        self.ensure_one()
        phone = wa_phone(self.partner_id.phone)
        if not phone:
            raise UserError(self.env._("%s has no usable phone number.", self.partner_id.display_name))
        text = self.env._(
            "Hello %(name)s, a reminder from %(company)s: rental %(order)s is due back on %(date)s. Thank you.",
            name=self.partner_id.name,
            company=self.company_id.name,
            order=self.name,
            date=format_datetime(self.env, self.athera_return_date, tz=self.env.user.tz or "Asia/Jakarta"),
        )
        return {
            "type": "ir.actions.act_url",
            "url": f"https://wa.me/{phone}?text={quote(text, safe='')}",
            "target": "new",
        }

    # ------------------------------------------------------------------ cron

    @api.model
    def _cron_athera_rental(self):
        now = fields.Datetime.now()
        grace = {}
        orders = self.search(
            [
                ("athera_is_rental", "=", True),
                ("state", "=", "sale"),
                ("athera_rental_status", "in", ("booked", "picked")),
            ]
        )
        late = self.browse()
        for order in orders:
            hours = grace.setdefault(order.company_id, order.company_id.athera_rental_grace_hours)
            if order.athera_return_date + timedelta(hours=hours) < now and order.athera_has_return:
                late |= order
        for order in late:
            order.athera_late = True
            order.activity_schedule(
                "mail.mail_activity_data_todo",
                summary=self.env._("Late rental return"),
                user_id=order.user_id.id or self.env.uid,
            )
        tomorrow = [now + timedelta(hours=12), now + timedelta(hours=36)]
        template = self.env.ref("athera_rental.mail_template_return_reminder", raise_if_not_found=False)
        due = orders.filtered(
            lambda o: (
                o.company_id.athera_rental_reminder
                and o.athera_has_return
                and tomorrow[0] <= o.athera_return_date < tomorrow[1]
                and not o.athera_late
                and not o.athera_reminder_sent
            )
        )
        for order in due:
            if template:
                order.message_post_with_source(template, subtype_xmlid="mail.mt_comment")
            order.athera_reminder_sent = True
        return late
