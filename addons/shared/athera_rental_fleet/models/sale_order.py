import math

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import format_datetime

FLEET_KINDS = ("km", "fuel", "driver", "overtime")


class SaleOrder(models.Model):
    _inherit = "sale.order"

    athera_with_driver = fields.Boolean(string="With Driver", copy=True, tracking=True)
    athera_driver_ids = fields.Many2many(
        "hr.employee",
        "athera_rental_order_driver_rel",
        "order_id",
        "employee_id",
        string="Drivers",
        domain="[('athera_is_driver', '=', True), ('company_id', 'in', [company_id, False])]",
        copy=False,
    )
    athera_vehicle_ids = fields.Many2many("fleet.vehicle", string="Vehicles", compute="_compute_athera_vehicle_ids")
    athera_vehicle_count = fields.Integer(compute="_compute_athera_vehicle_ids")

    def _compute_athera_vehicle_ids(self):
        for order in self:
            lines = order.order_line.filtered("athera_is_rental")
            lots = lines.athera_lot_ids | lines.athera_picked_lot_ids
            order.athera_vehicle_ids = lots.with_context(active_test=False).athera_vehicle_ids
            order.athera_vehicle_count = len(order.athera_vehicle_ids)

    def action_athera_view_vehicles(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Vehicles"),
            "res_model": "fleet.vehicle",
            "view_mode": "list,form",
            "domain": [("id", "in", self.athera_vehicle_ids.ids)],
            "context": {"create": False, "active_test": False},
        }

    def _athera_line_product(self, kind):
        if kind in FLEET_KINDS:
            return self.company_id._athera_fleet_product(kind)
        return super()._athera_line_product(kind)

    def _athera_rental_days(self):
        """Rented days for km allowance and driver fee: started days after the grace time, at least one."""
        self.ensure_one()
        return max(1, math.ceil(self._athera_rental_hours() / 24))

    def _athera_busy_drivers(self):
        """Drivers of this order already on another confirmed, not returned rental overlapping its period."""
        self.ensure_one()
        drivers = self.sudo().athera_driver_ids
        if not drivers or not self.athera_pickup_date or not self.athera_return_date:
            return self.env["hr.employee"]
        others = self.sudo().search(
            [
                ("id", "!=", self.id),
                ("athera_is_rental", "=", True),
                ("athera_with_driver", "=", True),
                ("state", "=", "sale"),
                ("athera_rental_status", "not in", ("returned", "cancel")),
                ("athera_driver_ids", "in", drivers.ids),
                ("athera_pickup_date", "<", self.athera_return_date),
                ("athera_return_date", ">", self.athera_pickup_date),
            ]
        )
        return others.athera_driver_ids & drivers

    def _athera_check_fleet(self):
        is_manager = self.env.user.has_group("athera_rental.group_manager")
        for order in self.filtered(lambda o: o.athera_is_rental and o.athera_pickup_date and o.athera_return_date):
            overbooking = order.company_id.athera_rental_overbooking and is_manager
            for line in order.order_line.filtered("athera_is_rental"):
                for lot in line.athera_lot_ids:
                    vehicle = lot.athera_vehicle_id
                    reason = vehicle and vehicle._athera_block_reason(
                        order.athera_pickup_date, order.athera_return_date
                    )
                    if reason:
                        raise UserError(self.env._("Vehicle not available: %s", reason))
            if not order.athera_with_driver:
                continue
            if not order.sudo().athera_driver_ids:
                raise UserError(self.env._("Choose the driver(s) of %s.", order.display_name))
            busy = order._athera_busy_drivers()
            if busy and not overbooking:
                raise UserError(
                    self.env._(
                        "Driver already booked from %(start)s to %(end)s: %(names)s",
                        start=format_datetime(self.env, order.athera_pickup_date),
                        end=format_datetime(self.env, order.athera_return_date),
                        names=", ".join(busy.mapped("name")),
                    )
                )

    def action_confirm(self):
        self._athera_check_fleet()
        for order in self.filtered(lambda o: o.athera_is_rental and o.athera_with_driver):
            if order.order_line.filtered(lambda line: line.athera_rental_kind == "driver"):
                continue
            product = order.company_id._athera_fleet_product("driver")
            days = order._athera_rental_days()
            drivers = order.sudo().athera_driver_ids
            order._athera_add_line(
                "driver",
                product.list_price,
                self.env._(
                    "Driver: %(days)s day(s) × %(count)s driver(s) (%(names)s)",
                    days=days,
                    count=len(drivers),
                    names=", ".join(drivers.mapped("name")),
                ),
                quantity=days * len(drivers),
            )
        return super().action_confirm()

    def _athera_add_fleet_fees(self, vehicle_lines, done_at, charge):
        """Extra km and fuel fees per returned vehicle, driver overtime when the order is back."""
        self.ensure_one()
        days = self._athera_rental_days()
        fees = []
        for vline in vehicle_lines:
            product = vline.sale_line_id.product_id.product_tmpl_id
            km = vline.km_driven
            if product.athera_km_per_day and product.athera_extra_km_price:
                extra = km - product.athera_km_per_day * days
                if extra > 0:
                    fees.append(
                        (
                            "km",
                            product.athera_extra_km_price,
                            extra,
                            self.env._(
                                "Extra km %(vehicle)s: %(km)s km driven, %(free)s included",
                                vehicle=vline.vehicle_id.display_name,
                                km=int(km),
                                free=product.athera_km_per_day * days,
                            ),
                            vline,
                        )
                    )
            short = int(vline.pickup_fuel or 8) - int(vline.fuel or 0)
            if short > 0 and product.athera_fuel_fee:
                fees.append(
                    (
                        "fuel",
                        product.athera_fuel_fee,
                        short,
                        self.env._(
                            "Fuel short %(vehicle)s: %(short)s/8", vehicle=vline.vehicle_id.display_name, short=short
                        ),
                        vline,
                    )
                )
        drivers = self.sudo().athera_driver_ids
        if self.athera_with_driver and drivers and self.athera_rental_status == "returned":
            worked = (done_at - self.athera_pickup_date).total_seconds() / 3600
            overtime = math.ceil(worked - (days - 1) * 24 - self.company_id.athera_driver_hours - 1e-9)
            product = self.company_id._athera_fleet_product("overtime")
            if overtime > 0 and product.list_price:
                fees.append(
                    (
                        "overtime",
                        product.list_price,
                        overtime * len(drivers),
                        self.env._(
                            "Driver overtime: %(hours)s hour(s) × %(count)s driver(s)",
                            hours=overtime,
                            count=len(drivers),
                        ),
                        False,
                    )
                )
        if not charge:
            if fees:
                self.message_post(
                    body=self.env._(
                        "Fees waived by %(user)s: %(fees)s", user=self.env.user.name, fees="; ".join(f[3] for f in fees)
                    )
                )
            return
        for kind, price, qty, label, vline in fees:
            line = self._athera_add_line(kind, price, label, quantity=qty)
            if vline:
                line.write(
                    {"tax_ids": [(6, 0, vline.sale_line_id.tax_ids.ids)], "athera_vehicle_id": vline.vehicle_id.id}
                )

    @api.model
    def _athera_vehicle_logs(self, mode):
        return (
            self.env["fleet.vehicle.odometer"]
            .sudo()
            .search([("athera_order_id", "in", self.ids), ("athera_event", "=", mode)], order="id")
        )
