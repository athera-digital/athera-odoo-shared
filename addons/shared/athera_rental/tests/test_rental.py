from datetime import datetime, timedelta

from freezegun import freeze_time

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import HttpCase, TransactionCase, new_test_user, tagged

D1 = datetime(2026, 12, 1, 3, 0)  # 10:00 WIB


class RentalCase(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.warehouse = cls.env["stock.warehouse"].search([("company_id", "=", cls.company.id)], limit=1)
        cls.stock = cls.warehouse.lot_stock_id
        cls.deposit_account = cls.env["account.account"].create(
            {"code": "219950", "name": "Rental deposits", "account_type": "liability_current"}
        )
        cls.company.write({"athera_rental_deposit_account_id": cls.deposit_account.id, "athera_rental_grace_hours": 1})
        cls.user = new_test_user(cls.env, "rent_user", groups="athera_rental.group_user,account.group_account_invoice")
        cls.manager = new_test_user(
            cls.env, "rent_manager", groups="athera_rental.group_manager,account.group_account_invoice"
        )
        cls.customer = cls.env["res.partner"].create({"name": "PT Penyewa", "phone": "0812 3456 7890"})
        Product = cls.env["product.template"]
        cls.camera = Product.create(
            {
                "name": "Camera",
                "type": "consu",
                "is_storable": True,
                "tracking": "serial",
                "athera_rent_ok": True,
                "athera_preparation_hours": 12,
                "athera_deposit": 1000000,
                "taxes_id": [Command.clear()],
                "athera_rental_price_ids": [
                    Command.create({"duration": 1, "unit": "day", "price": 100000}),
                    Command.create({"duration": 1, "unit": "week", "price": 500000}),
                ],
            }
        )
        cls.tripod = Product.create(
            {
                "name": "Tripod",
                "type": "consu",
                "is_storable": True,
                "athera_rent_ok": True,
                "list_price": 20000,
                "taxes_id": [Command.clear()],
            }
        )
        cls.lamp = Product.create(
            {"name": "Lamp", "type": "consu", "is_storable": True, "athera_rent_ok": True, "list_price": 10000}
        )
        Quant = cls.env["stock.quant"]
        cls.lots = cls.env["stock.lot"].create(
            [{"name": f"CAM-{i}", "product_id": cls.camera.product_variant_id.id} for i in (1, 2, 3)]
        )
        for lot in cls.lots:
            Quant._update_available_quantity(cls.camera.product_variant_id, cls.stock, 1, lot_id=lot)
        Quant._update_available_quantity(cls.tripod.product_variant_id, cls.stock, 5)
        Quant._update_available_quantity(cls.lamp.product_variant_id, cls.stock, 2)

    def _order(self, lines, start=D1, days=2, hours=0, **values):
        return self.env["sale.order"].create(
            {
                "partner_id": self.customer.id,
                "athera_is_rental": True,
                "athera_pickup_date": start,
                "athera_return_date": start + timedelta(days=days, hours=hours),
                "order_line": [
                    Command.create({"product_id": product.product_variant_id.id, "product_uom_qty": qty})
                    for product, qty in lines
                ],
                **values,
            }
        )

    def _wizard(self, order, mode, done_at=None, user=None, **values):
        order = order.with_user(user) if user else order
        action = order.action_athera_pickup() if mode == "pickup" else order.action_athera_return()
        wizard = order.env["athera.rental.wizard"].browse(action["res_id"])
        wizard.write({"done_at": done_at or order.athera_pickup_date, **values})
        return wizard


class TestRentalPrice(RentalCase):
    def test_cheapest_combination_and_grace(self):
        order = self._order([(self.camera, 1)], days=9)
        line = order.order_line
        self.assertEqual(line.price_unit, 700000, "9 days = 1 week + 2 days")
        self.assertEqual(line.athera_price_breakdown, "1 × 1 Weeks + 2 × 1 Days")
        self.assertEqual(self._order([(self.camera, 1)], days=6).order_line.price_unit, 500000, "a week is cheaper")
        self.assertEqual(self._order([(self.camera, 1)], days=0, hours=5).order_line.price_unit, 100000)
        grace = self._order([(self.camera, 1)], days=2, hours=0.5)
        self.assertEqual(grace.order_line.price_unit, 200000, "30 minutes over stays within the grace time")
        self.assertEqual(grace.athera_duration_label, "2 day(s)")
        over = self._order([(self.camera, 1)], days=2, hours=2)
        self.assertEqual(over.order_line.price_unit, 300000)
        self.assertEqual(self._order([(self.tripod, 1)], days=3).order_line.price_unit, 60000, "sales price per day")

    def test_pricelist_discount_and_period_change(self):
        pricelist = self.env["product.pricelist"].create(
            {
                "name": "Langganan 10%",
                "item_ids": [
                    Command.create({"compute_price": "discount", "price_discount": 10, "applied_on": "3_global"})
                ],
            }
        )
        order = self._order([(self.camera, 1)], days=9, pricelist_id=pricelist.id)
        order.action_athera_update_prices()
        self.assertEqual(order.order_line.price_unit, 630000)
        order.athera_return_date = D1 + timedelta(days=3)
        order.action_athera_update_prices()
        self.assertEqual(order.order_line.price_unit, 270000)


class TestRentalFlow(RentalCase):
    def test_availability_overlap_and_preparation(self):
        self._order([(self.tripod, 3)], days=2).action_confirm()
        with self.assertRaises(UserError):
            self._order([(self.tripod, 3)], start=D1 + timedelta(days=1)).with_user(self.user).action_confirm()
        short = self._order([(self.tripod, 3)], start=D1 + timedelta(days=1))
        self.assertEqual(short.order_line.athera_available_qty, 2)
        self.assertTrue(short.order_line.athera_availability_warning)
        self._order([(self.tripod, 2)], start=D1 + timedelta(days=1)).action_confirm()
        # Camera: 3 units out until D3 10:00, preparation 12 h.
        self._order([(self.camera, 3)], days=2).action_confirm()
        with self.assertRaises(UserError):
            self._order([(self.camera, 1)], start=D1 + timedelta(days=2, hours=8), days=1).action_confirm()
        self._order([(self.camera, 1)], start=D1 + timedelta(days=2, hours=13), days=1).action_confirm()

    def test_peak_overlap_not_sum(self):
        self._order([(self.lamp, 1)], start=D1, days=2).action_confirm()
        self._order([(self.lamp, 1)], start=D1 + timedelta(days=4), days=2).action_confirm()
        middle = self._order([(self.lamp, 1)], start=D1 + timedelta(days=1), days=4)
        self.assertEqual(middle.order_line.athera_available_qty, 1)
        middle.action_confirm()

    def test_overbooking_for_managers_only(self):
        self._order([(self.lamp, 2)]).action_confirm()
        self.company.athera_rental_overbooking = True
        with self.assertRaises(UserError):
            self._order([(self.lamp, 1)]).with_user(self.user).action_confirm()
        order = self._order([(self.lamp, 1)])
        order.with_user(self.manager).action_confirm()
        self.assertEqual(order.state, "sale")

    def test_serial_booked_twice_refused(self):
        first = self._order([(self.camera, 1)])
        first.order_line.athera_lot_ids = self.lots[0]
        first.action_confirm()
        second = self._order([(self.camera, 1)], start=D1 + timedelta(days=1))
        second.order_line.athera_lot_ids = self.lots[0]
        with self.assertRaises(UserError):
            second.action_confirm()

    def test_confirm_deposit_no_delivery_pickup_return(self):
        order = self._order([(self.camera, 2), (self.tripod, 1)])
        order.action_confirm()
        self.assertEqual(order.athera_rental_status, "booked")
        self.assertFalse(order.picking_ids, "rented items are never delivered")
        deposit = order.order_line.filtered(lambda line: line.athera_rental_kind == "deposit")
        self.assertEqual(deposit.price_subtotal, 2000000)
        self.assertFalse(deposit.tax_ids)
        invoice = order._create_invoices()
        invoice.action_post()
        self.assertEqual(
            invoice.invoice_line_ids.filtered(lambda aml: aml.sale_line_ids == deposit).account_id, self.deposit_account
        )
        camera = self.camera.product_variant_id
        on_hand = camera.with_context(warehouse_id=False).qty_available
        wizard = self._wizard(order, "pickup")
        wizard.line_ids.filtered(lambda line: line.product_id == camera).lot_ids = self.lots[:2]
        wizard.action_validate()
        self.assertEqual(order.athera_rental_status, "picked")
        rented, damaged = self.company._athera_rental_locations()
        quants = self.env["stock.quant"].search([("lot_id", "in", self.lots[:2].ids), ("quantity", ">", 0)])
        self.assertEqual(quants.location_id, rented)
        self.assertEqual(camera.with_context(warehouse_id=False).qty_available, on_hand, "still company stock")
        self.assertEqual(order.athera_picking_count, 1)
        self.assertEqual(order.athera_picking_ids.state, "done")
        # Return: one camera damaged.
        wizard = self._wizard(order, "return", done_at=order.athera_return_date)
        cam_line = wizard.line_ids.filtered(lambda line: line.product_id == camera)
        cam_line.write(
            {
                "lot_ids": [Command.set(self.lots[:2].ids)],
                "qty_damaged": 1,
                "damaged_lot_ids": [Command.set(self.lots[1].ids)],
                "damage_fee": 250000,
                "damage_note": "Lens scratched",
            }
        )
        wizard.action_validate()
        self.assertEqual(order.athera_rental_status, "returned")
        self.assertEqual(
            self.env["stock.quant"].search([("lot_id", "=", self.lots[1].id), ("quantity", ">", 0)]).location_id,
            damaged,
        )
        self.assertEqual(
            self.env["stock.quant"].search([("lot_id", "=", self.lots[0].id), ("quantity", ">", 0)]).location_id,
            self.stock,
        )
        fee = order.order_line.filtered(lambda line: line.athera_rental_kind == "damage")
        self.assertEqual(fee.price_unit, 250000)
        self.assertFalse(order.order_line.filtered(lambda line: line.athera_rental_kind == "late"), "on time")
        refund = order.athera_deposit_refund_id
        self.assertEqual(refund.move_type, "out_refund")
        self.assertEqual(refund.amount_total, 2000000)
        self.assertEqual(refund.state, "posted")

    def test_pickup_serial_out_refused(self):
        first = self._order([(self.camera, 1)], days=10)
        first.action_confirm()
        wizard = self._wizard(first, "pickup")
        wizard.line_ids.lot_ids = self.lots[0]
        wizard.action_validate()
        second = self._order([(self.camera, 1)], start=D1 + timedelta(days=20))
        second.action_confirm()
        wizard = self._wizard(second, "pickup")
        wizard.line_ids.lot_ids = self.lots[0]
        with self.assertRaises(UserError):
            wizard.action_validate()

    def test_late_fees_hours_days_and_waiver(self):
        order = self._order([(self.tripod, 2)])
        order.action_confirm()
        self._wizard(order, "pickup").action_validate()
        self._wizard(order, "return", done_at=order.athera_return_date + timedelta(hours=5)).action_validate()
        late = order.order_line.filtered(lambda line: line.athera_rental_kind == "late")
        # 5 h − 1 h grace = 4 h × 833.33 (20,000 / 24, rounded) × 2 units
        self.assertAlmostEqual(late.price_unit, 4 * 833.33 * 2, places=2)
        days = self._order([(self.tripod, 1)], start=D1 + timedelta(days=10))
        days.action_confirm()
        self._wizard(days, "pickup").action_validate()
        self._wizard(days, "return", done_at=days.athera_return_date + timedelta(days=1, hours=3)).action_validate()
        self.assertEqual(days.order_line.filtered(lambda line: line.athera_rental_kind == "late").price_unit, 40000)
        waived = self._order([(self.tripod, 1)], start=D1 + timedelta(days=20))
        waived.action_confirm()
        self._wizard(waived, "pickup").action_validate()
        wizard = self._wizard(
            waived, "return", done_at=waived.athera_return_date + timedelta(days=3), user=self.manager
        )
        wizard.charge_late_fee = False
        wizard.action_validate()
        self.assertFalse(waived.order_line.filtered(lambda line: line.athera_rental_kind == "late"))

    def test_cron_flags_late_and_schedule(self):
        order = self._order([(self.tripod, 1)])
        order.action_confirm()
        self._wizard(order, "pickup").action_validate()
        with freeze_time(order.athera_return_date + timedelta(hours=2)):
            self.env["sale.order"]._cron_athera_rental()
        self.assertEqual(order.athera_rental_status, "late")
        self.assertTrue(order.activity_ids)
        self.env.flush_all()
        row = self.env["athera.rental.schedule"].search([("order_id", "=", order.id)])
        self.assertEqual(row.status, "late")
        self.assertEqual(row.rented_hours, 48)
        self.assertEqual(row.date_stop, order.athera_return_date)

    def test_reports_overview_and_whatsapp(self):
        order = self._order([(self.tripod, 1)])
        order.action_confirm()
        self._wizard(order, "pickup").action_validate()
        for xmlid in ("athera_rental.action_report_rental_pickup", "athera_rental.action_report_rental_return"):
            html, _type = self.env["ir.actions.report"]._render_qweb_html(xmlid, order.ids)
            self.assertIn(order.name, html.decode())
        url = order.action_athera_whatsapp()["url"]
        self.assertTrue(url.startswith("https://wa.me/6281234567890?text="))
        self.env["athera.rental.overview"].action_open()
        [figures] = self.env["athera.rental.overview"].search([("company_id", "=", self.company.id)]).overview_figures()
        self.assertGreaterEqual(figures["active_count"], 1)
        self.assertIn("utilisation_month", figures)
        self.assertEqual(self.customer.athera_rental_count, 1)

    def test_company_isolation(self):
        other = self.env["res.company"].create({"name": "Other Rental Co"})
        product = self.env["product.template"].create(
            {"name": "Other drill", "company_id": other.id, "athera_rent_ok": True}
        )
        price = self.env["athera.rental.price"].create({"product_tmpl_id": product.id, "price": 1})
        self.assertNotIn(price, self.env["athera.rental.price"].with_user(self.manager).search([]))

    def test_views_and_menus(self):
        for model, views in (
            ("sale.order", ("list", "form", "kanban", "pivot", "graph", "search")),
            ("athera.rental.schedule", ("calendar", "list", "form", "pivot", "graph", "search")),
            ("athera.rental.overview", ("kanban",)),
            ("athera.rental.wizard", ("form",)),
            ("product.template", ("form", "search")),
            ("stock.lot", ("form",)),
            ("stock.picking", ("form",)),
            ("res.partner", ("form",)),
        ):
            for view in views:
                self.env[model].with_user(self.manager).get_view(view_type=view)
        self.env["res.config.settings"].get_view(view_type="form")
        self.env["sale.order"].with_user(self.user).search([("athera_is_rental", "=", True)])
        visible = self.env["ir.ui.menu"].with_user(self.user)._visible_menu_ids()
        self.assertIn(self.env.ref("athera_rental.menu_root").id, visible)
        self.assertNotIn(self.env.ref("athera_rental.menu_config").id, visible)


@tagged("post_install", "-at_install")
class TestRentalPortal(HttpCase):
    def test_portal_shows_period(self):
        user = new_test_user(self.env, "rent_portal", groups="base.group_portal", password="rent_portal_pw")
        product = self.env["product.template"].create({"name": "Speaker", "athera_rent_ok": True, "list_price": 5000})
        order = self.env["sale.order"].create(
            {
                "partner_id": user.partner_id.id,
                "athera_is_rental": True,
                "athera_pickup_date": D1,
                "athera_return_date": D1 + timedelta(days=1),
                "order_line": [Command.create({"product_id": product.product_variant_id.id})],
            }
        )
        order.action_confirm()
        self.authenticate("rent_portal", "rent_portal_pw")
        page = self.url_open(f"/my/orders/{order.id}")
        self.assertEqual(page.status_code, 200)
        self.assertIn("athera_rental", page.text)
