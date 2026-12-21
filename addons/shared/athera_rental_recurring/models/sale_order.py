from datetime import date, datetime, time, timedelta

import pytz

from odoo import api, fields, models
from odoo.exceptions import UserError

OPEN_END = date(2099, 12, 31)
START_HOUR, END_HOUR = 8, 17


class SaleOrder(models.Model):
    _inherit = "sale.order"

    athera_rental_contract = fields.Boolean(
        string="Rental Contract",
        compute="_compute_athera_rental_contract",
        store=True,
        index=True,
        help="A rental order with a subscription plan: invoiced per period, unit blocked for the whole term.",
    )

    @api.depends("athera_is_rental", "athera_plan_id", "athera_change_type")
    def _compute_athera_rental_contract(self):
        for order in self:
            order.athera_rental_contract = bool(
                order.athera_is_rental and order.athera_plan_id and order.athera_change_type != "change"
            )

    # ------------------------------------------------------------------ period

    def _athera_local(self, day, hour):
        """`day` at `hour` local time (user tz, default Asia/Jakarta) as a naive UTC datetime."""
        zone = pytz.timezone(self.env.user.tz or "Asia/Jakarta")
        return zone.localize(datetime.combine(day, time(hour))).astimezone(pytz.utc).replace(tzinfo=None)

    def _athera_contract_end(self):
        self.ensure_one()
        if self.athera_close_date:
            return self.athera_close_date
        if self.athera_end_date:
            return self.athera_end_date
        plan = self.athera_plan_id
        start = self.athera_start_date or fields.Date.context_today(self)
        if plan.min_periods:
            return plan._period_start(start, plan.min_periods) - timedelta(days=1)
        return OPEN_END

    def _athera_sync_contract_dates(self, pickup=True):
        for order in self.filtered("athera_rental_contract"):
            values = {"athera_return_date": order._athera_local(order._athera_contract_end(), END_HOUR)}
            if pickup:
                start = order.athera_start_date or fields.Date.context_today(order)
                values.update(
                    {"athera_start_date": start, "athera_pickup_date": order._athera_local(start, START_HOUR)}
                )
            order.write(values)

    @api.onchange("athera_plan_id", "athera_start_date", "athera_is_rental")
    def _onchange_athera_contract(self):
        if self.athera_rental_contract and self.state in ("draft", "sent"):
            start = self.athera_start_date or fields.Date.context_today(self)
            self.athera_pickup_date = self._athera_local(start, START_HOUR)
            self.athera_return_date = self._athera_local(self._athera_contract_end(), END_HOUR)

    @api.depends(
        "athera_pickup_date", "athera_return_date", "athera_rental_contract", "athera_end_date", "athera_close_date"
    )
    def _compute_athera_duration_label(self):
        super()._compute_athera_duration_label()
        for order in self.filtered("athera_rental_contract"):
            end = order._athera_contract_end()
            if end == OPEN_END:
                order.athera_duration_label = self.env._("Open-ended contract")
            else:
                order.athera_duration_label = self.env._("Contract until %s", end.strftime("%d/%m/%Y"))

    # ------------------------------------------------------------------ confirm / changes

    def action_confirm(self):
        contracts = self.filtered("athera_rental_contract")
        for order in contracts:
            missing = order.order_line.filtered(lambda line: line.athera_is_rental and not line.athera_is_recurring)
            if missing:
                raise UserError(
                    self.env._(
                        "%(order)s: mark %(products)s as recurring with a price for plan %(plan)s.",
                        order=order.display_name,
                        products=", ".join(missing.product_id.mapped("display_name")),
                        plan=order.athera_plan_id.name,
                    )
                )
        contracts._athera_sync_contract_dates()
        return super().action_confirm()

    def _action_confirm(self):
        res = super()._action_confirm()
        for renewal in self.filtered(
            lambda o: o.athera_change_type == "renewal" and o.athera_origin_id.athera_rental_contract
        ):
            origin = renewal.athera_origin_id
            end = renewal._athera_contract_end()
            new_return = origin._athera_local(end, END_HOUR)
            if new_return > origin.athera_return_date:
                origin.with_context(athera_contract_return=new_return)._athera_extend_contract()
                origin.message_post(body=self.env._("Rental extended to %s by the renewal.", end.strftime("%d/%m/%Y")))
        return res

    def _athera_extend_contract(self, strict=True):
        """Move the return date of a running contract (renewal). When the units are booked after the old end:
        refused (`strict`) or kept with a warning in the chatter (automatic renewal by the daily job)."""
        self.ensure_one()
        new_return = self.env.context["athera_contract_return"]
        old_return = self.athera_return_date
        self.athera_return_date = new_return
        for line in self.order_line.filtered("athera_is_rental"):
            if line.product_id.is_storable and line._athera_free_units(old_return, new_return) < line.product_uom_qty:
                message = self.env._(
                    "%s is booked by another rental after the contract end: the contract cannot be extended.",
                    line.product_id.display_name,
                )
                if strict:
                    raise UserError(message)
                self.message_post(body=message)

    def write(self, vals):
        res = super().write(vals)
        if {"athera_end_date", "athera_close_date"} & set(vals) and not self.env.context.get("athera_contract_sync"):
            running = self.filtered(lambda o: o.athera_rental_contract and o.state == "sale")
            for order in running:
                new_return = order._athera_local(order._athera_contract_end(), END_HOUR)
                if new_return > order.athera_return_date:
                    order.with_context(
                        athera_contract_sync=True, athera_contract_return=new_return
                    )._athera_extend_contract(strict=False)
                elif new_return < order.athera_return_date:
                    order.with_context(athera_contract_sync=True).athera_return_date = new_return
        return res

    def _athera_make_change_order(self, kind):
        change = super()._athera_make_change_order(kind)
        if kind == "renewal" and self.athera_rental_contract:
            # The renewal only invoices the next term: the units stay out on this order, whose return date moves.
            prices = [(line, line.price_unit) for line in change.order_line]
            change.athera_is_rental = False
            for line, price in prices:
                line.price_unit = price
        return change

    def action_athera_swap_unit(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Swap Unit"),
            "res_model": "athera.rental.swap.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_order_id": self.id},
        }
