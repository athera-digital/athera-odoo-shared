from datetime import date, datetime, timedelta

import psycopg2

from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests import TransactionCase, new_test_user
from odoo.tools import mute_logger

D1 = datetime(2026, 12, 1, 1, 0)  # 08:00 WIB


class FleetRentalCase(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.warehouse = cls.env["stock.warehouse"].search([("company_id", "=", cls.company.id)], limit=1)
        cls.stock = cls.warehouse.lot_stock_id
        cls.company.write({"athera_rental_grace_hours": 1, "athera_driver_hours": 12})
        cls.user = new_test_user(cls.env, "fleet_rent_user", groups="athera_rental.group_user")
        cls.manager = new_test_user(cls.env, "fleet_rent_manager", groups="athera_rental.group_manager")
        cls.customer = cls.env["res.partner"].create({"name": "Budi Penyewa"})
        cls.car = cls.env["product.template"].create(
            {
                "name": "Avanza",
                "type": "consu",
                "is_storable": True,
                "tracking": "serial",
                "athera_rent_ok": True,
                "taxes_id": [Command.clear()],
                "athera_km_per_day": 200,
                "athera_extra_km_price": 2000,
                "athera_fuel_fee": 50000,
                "athera_rental_price_ids": [Command.create({"duration": 1, "unit": "day", "price": 400000})],
            }
        )
        brand = cls.env["fleet.vehicle.model.brand"].create({"name": "Toyota"})
        model = cls.env["fleet.vehicle.model"].create({"name": "Avanza", "brand_id": brand.id})
        cls.vehicles = cls.env["fleet.vehicle"].create(
            [{"model_id": model.id, "license_plate": f"B 100{i} AT"} for i in (1, 2)]
        )
        wizard = cls.env["athera.rental.fleet.unit.wizard"].with_context(default_vehicle_id=cls.vehicles[0].id)
        wizard.create({"product_id": cls.car.product_variant_id.id}).action_create()
        wizard = cls.env["athera.rental.fleet.unit.wizard"].with_context(default_vehicle_id=cls.vehicles[1].id)
        wizard.create({"product_id": cls.car.product_variant_id.id}).action_create()
        cls.lots = cls.vehicles.athera_lot_id
        cls.env["fleet.vehicle.odometer"].create([{"vehicle_id": v.id, "value": 10000} for v in cls.vehicles])
        cls.stnk = cls.env.ref("athera_rental_fleet.service_type_stnk")
        cls.insurance = cls.env.ref("athera_rental_fleet.service_type_insurance")
        cls.repair = cls.env["fleet.service.type"].create({"name": "Repair", "category": "service"})
        tag = cls.env.ref("athera_rental_fleet.employee_category_driver")
        cls.drivers = cls.env["hr.employee"].create(
            [{"name": name, "category_ids": [Command.set(tag.ids)]} for name in ("Joko", "Slamet")]
        )

    def _order(self, qty=1, start=D1, days=1, hours=0, lots=None, **values):
        return self.env["sale.order"].create(
            {
                "partner_id": self.customer.id,
                "athera_is_rental": True,
                "athera_pickup_date": start,
                "athera_return_date": start + timedelta(days=days, hours=hours),
                "order_line": [
                    Command.create(
                        {
                            "product_id": self.car.product_variant_id.id,
                            "product_uom_qty": qty,
                            "athera_lot_ids": [Command.set(lots.ids)] if lots else [],
                        }
                    )
                ],
                **values,
            }
        )

    def _wizard(self, order, mode, done_at=None, user=None, lots=None):
        order = order.with_user(user) if user else order
        action = order.action_athera_pickup() if mode == "pickup" else order.action_athera_return()
        wizard = order.env["athera.rental.wizard"].browse(action["res_id"])
        wizard.done_at = done_at or order.athera_pickup_date
        if lots is not None:
            wizard.line_ids.lot_ids = lots
        return wizard


class TestVehicleLink(FleetRentalCase):
    def test_unit_wizard_and_unique_link(self):
        self.assertEqual(self.lots.mapped("name"), ["B 1001 AT", "B 1002 AT"])
        self.assertEqual(self.lots[0].athera_vehicle_id, self.vehicles[0])
        quant = self.env["stock.quant"].search([("lot_id", "=", self.lots[0].id), ("quantity", ">", 0)])
        self.assertEqual(quant.location_id, self.stock)
        self.assertEqual(self.vehicles[0].athera_rental_status, "available")
        with self.assertRaises(UserError):
            self.env["athera.rental.fleet.unit.wizard"].with_context(default_vehicle_id=self.vehicles[0].id).create(
                {"product_id": self.car.product_variant_id.id}
            ).action_create()
        with self.assertRaises(psycopg2.IntegrityError), self.cr.savepoint(), mute_logger("odoo.sql_db"):
            self.vehicles[1].athera_lot_id = self.lots[0]
            self.env.flush_all()
        tripod = self.env["product.template"].create({"name": "Tripod", "type": "consu", "tracking": "serial"})
        lot = self.env["stock.lot"].create({"name": "T1", "product_id": tripod.product_variant_id.id})
        with self.assertRaises(ValidationError):
            self.vehicles[1].athera_lot_id = lot
        other = self.env["res.company"].create({"name": "Other Rent Co"})
        with self.assertRaises(ValidationError):
            self.vehicles[1].company_id = other

    def test_service_documents_and_write_off_block(self):
        line = self._order(qty=2).order_line
        self.assertEqual(line.athera_available_qty, 2)
        service = self.env["fleet.vehicle.log.services"].create(
            {"vehicle_id": self.vehicles[0].id, "state": "running", "service_type_id": self.repair.id}
        )
        line = self._order(qty=2).order_line
        self.assertEqual(line.athera_available_qty, 1)
        self.assertIn("in service", line.athera_fleet_warning)
        self.assertEqual(self.vehicles[0].athera_rental_status, "service")
        with self.assertRaises(UserError):
            self._order(qty=2).action_confirm()
        with self.assertRaises(UserError):
            self._order(lots=self.lots[0]).action_confirm()
        service.state = "done"
        self.assertEqual(self._order(qty=2).order_line.athera_available_qty, 2)
        # STNK expiring before the return blocks; a renewed one frees the vehicle.
        self.env["fleet.vehicle.log.contract"].create(
            {
                "vehicle_id": self.vehicles[1].id,
                "cost_subtype_id": self.stnk.id,
                "expiration_date": date(2026, 12, 1),
                "start_date": date(2025, 12, 1),
            }
        )
        long = self._order(qty=2, days=3).order_line
        self.assertEqual(long.athera_available_qty, 1)
        self.assertIn("STNK", long.athera_fleet_warning)
        self.env["fleet.vehicle.log.contract"].create(
            {
                "vehicle_id": self.vehicles[1].id,
                "cost_subtype_id": self.stnk.id,
                "expiration_date": date(2027, 12, 1),
                "start_date": date(2026, 12, 1),
            }
        )
        self.assertEqual(self._order(qty=2, days=3).order_line.athera_available_qty, 2)
        # Insurance only warns.
        insured = self._order(lots=self.lots[0])
        self.assertIn("no insurance", insured.order_line.athera_fleet_warning)
        insured.action_confirm()
        later = D1 + timedelta(days=5)
        self.assertEqual(self._order(qty=2, start=later).order_line.athera_available_qty, 2)
        self.vehicles[1].write_off_date = date(2026, 12, 2)
        self.assertEqual(self._order(qty=2, start=later).order_line.athera_available_qty, 1, "written off")

    def test_pickup_refused_when_vehicle_blocked(self):
        order = self._order(lots=self.lots[0])
        order.action_confirm()
        self.env["fleet.vehicle.log.services"].create(
            {"vehicle_id": self.vehicles[0].id, "state": "running", "service_type_id": self.repair.id}
        )
        wizard = self._wizard(order, "pickup")
        wizard.vehicle_line_ids.odometer = 10050
        with self.assertRaises(UserError):
            wizard.action_validate()


class TestOdometerFuel(FleetRentalCase):
    def test_pickup_return_logs_and_fees(self):
        order = self._order(days=2)
        order.action_confirm()
        wizard = self._wizard(order, "pickup", lots=self.lots[0])
        self.assertEqual(len(wizard.vehicle_line_ids), 1)
        vline = wizard.vehicle_line_ids
        self.assertEqual(vline.odometer, 10000)
        vline.odometer = 9000
        with self.assertRaises(UserError):
            wizard.action_validate()
        vline.write({"odometer": 10100, "fuel": "8"})
        wizard.action_validate()
        self.assertEqual(self.vehicles[0].odometer, 10100)
        self.assertEqual(self.vehicles[0].athera_rental_status, "rented")
        logs = order._athera_vehicle_logs("pickup")
        self.assertEqual((logs.value, logs.athera_fuel), (10100, "8"))
        html, _type = self.env["ir.actions.report"]._render_qweb_html(
            "athera_rental.action_report_rental_pickup", order.ids
        )
        self.assertIn("B 1001 AT", html.decode())
        wizard = self._wizard(order, "return", done_at=order.athera_return_date)
        vline = wizard.vehicle_line_ids
        self.assertEqual((vline.pickup_odometer, vline.pickup_fuel, vline.fuel), (10100, "8", "8"))
        vline.write({"odometer": 10650, "fuel": "6"})  # 550 km, 400 included
        self.assertEqual(vline.km_driven, 550)
        wizard.action_validate()
        km = order.order_line.filtered(lambda line: line.athera_rental_kind == "km")
        self.assertEqual((km.product_uom_qty, km.price_unit, km.price_subtotal), (150, 2000, 300000))
        self.assertEqual(km.athera_vehicle_id, self.vehicles[0])
        fuel = order.order_line.filtered(lambda line: line.athera_rental_kind == "fuel")
        self.assertEqual(fuel.price_subtotal, 100000)
        ret = order._athera_vehicle_logs("return")
        self.assertEqual((ret.value, ret.athera_km_driven), (10650, 550))
        self.assertEqual(self.vehicles[0].athera_rental_count, 1)
        self.assertEqual(self.vehicles[0].athera_rental_status, "available")

    def test_fees_waived_by_manager_only(self):
        order = self._order(days=1, user_id=self.user.id)
        order.action_confirm()
        wizard = self._wizard(order, "pickup", lots=self.lots[1])
        wizard.vehicle_line_ids.odometer = 10000
        wizard.action_validate()
        wizard = self._wizard(order, "return", done_at=order.athera_return_date, user=self.user)
        wizard.vehicle_line_ids.write({"odometer": 10500, "fuel": "4"})
        wizard.charge_fleet_fees = False
        wizard.action_validate()
        self.assertTrue(
            order.order_line.filtered(lambda line: line.athera_rental_kind in ("km", "fuel")), "user cannot waive"
        )
        order2 = self._order(days=1, start=D1 + timedelta(days=5))
        order2.action_confirm()
        wizard = self._wizard(order2, "pickup", lots=self.lots[1])
        wizard.vehicle_line_ids.odometer = 10500
        wizard.action_validate()
        wizard = self._wizard(order2, "return", done_at=order2.athera_return_date, user=self.manager)
        wizard.vehicle_line_ids.write({"odometer": 11000, "fuel": "4"})
        wizard.charge_fleet_fees = False
        wizard.action_validate()
        self.assertFalse(order2.order_line.filtered(lambda line: line.athera_rental_kind in ("km", "fuel")))
        self.assertIn("waived", order2.message_ids[:3].mapped("body")[0] + "".join(order2.message_ids.mapped("body")))


class TestDriver(FleetRentalCase):
    def test_driver_line_double_booking_and_overtime(self):
        order = self._order(days=2, athera_with_driver=True)
        with self.assertRaises(UserError):
            order.action_confirm()
        order.athera_driver_ids = self.drivers[0]
        order.action_confirm()
        driver = order.order_line.filtered(lambda line: line.athera_rental_kind == "driver")
        self.assertEqual((driver.product_uom_qty, driver.price_unit), (2, 250000))
        self.assertEqual(self.drivers[0].athera_rental_count, 1)
        clash = self._order(
            start=D1 + timedelta(days=1), athera_with_driver=True, athera_driver_ids=[Command.set(self.drivers[0].ids)]
        )
        with self.assertRaises(UserError):
            clash.action_confirm()
        self.company.athera_rental_overbooking = True
        clash.with_user(self.manager).action_confirm()
        self.assertEqual(clash.state, "sale")
        # Overtime: booked 2 days from 08:00, back on day 2 at 22:00 → 38 h − 24 h − 12 h = 2 h.
        wizard = self._wizard(order, "pickup", lots=self.lots[0])
        wizard.vehicle_line_ids.odometer = 10000
        wizard.action_validate()
        wizard = self._wizard(order, "return", done_at=D1 + timedelta(days=1, hours=14))
        wizard.vehicle_line_ids.odometer = 10300
        wizard.action_validate()
        overtime = order.order_line.filtered(lambda line: line.athera_rental_kind == "overtime")
        self.assertEqual((overtime.product_uom_qty, overtime.price_unit), (2, 30000))
        self.assertFalse(order.order_line.filtered(lambda line: line.athera_rental_kind == "km"), "400 km included")

    def test_returned_driver_is_free_again(self):
        first = self._order(days=3, athera_with_driver=True, athera_driver_ids=[Command.set(self.drivers[1].ids)])
        first.action_confirm()
        wizard = self._wizard(first, "pickup", lots=self.lots[0])
        wizard.vehicle_line_ids.odometer = 10000
        wizard.action_validate()
        wizard = self._wizard(first, "return", done_at=D1 + timedelta(hours=10))
        wizard.vehicle_line_ids.odometer = 10100
        wizard.action_validate()
        second = self._order(
            start=D1 + timedelta(days=1), athera_with_driver=True, athera_driver_ids=[Command.set(self.drivers[1].ids)]
        )
        second.action_confirm()
        self.assertEqual(second.state, "sale")


class TestFleetMisc(FleetRentalCase):
    def test_overview_company_isolation_views(self):
        self.env["fleet.vehicle.log.contract"].create(
            {
                "vehicle_id": self.vehicles[0].id,
                "cost_subtype_id": self.stnk.id,
                "expiration_date": date.today() + timedelta(days=10),
            }
        )
        self.env["athera.rental.overview"].action_open()
        [figures] = self.env["athera.rental.overview"].search([("company_id", "=", self.company.id)]).overview_figures()
        self.assertEqual(figures["vehicles_available"], 2)
        self.assertEqual(figures["documents_expiring"], 1)
        other = self.env["res.company"].create({"name": "Other Fleet Co"})
        foreign = self.env["fleet.vehicle"].create({"model_id": self.vehicles[0].model_id.id, "company_id": other.id})
        self.assertNotIn(foreign, self.env["fleet.vehicle"].with_user(self.user).search([]))
        for model, views in (
            ("fleet.vehicle", ("form", "list", "kanban", "search")),
            ("fleet.vehicle.odometer", ("pivot", "list")),
            ("sale.order", ("form", "calendar", "search")),
            ("athera.rental.wizard", ("form",)),
            ("athera.rental.fleet.unit.wizard", ("form",)),
            ("athera.rental.overview", ("kanban",)),
            ("hr.employee", ("form",)),
            ("product.template", ("form",)),
        ):
            for view in views:
                self.env[model].with_user(self.manager).get_view(view_type=view)
        self.env["res.config.settings"].get_view(view_type="form")
        self.assertIn(self.vehicles[0], self.env["fleet.vehicle"].search([("athera_rental_status", "=", "available")]))
        visible = self.env["ir.ui.menu"].with_user(self.user)._visible_menu_ids()
        self.assertIn(self.env.ref("athera_rental_fleet.menu_vehicles").id, visible)
        self.assertIn(self.env.ref("athera_rental_fleet.menu_driver_schedule").id, visible)
        self.assertNotIn(self.env.ref("athera_rental_fleet.menu_vehicle_usage").id, visible)
