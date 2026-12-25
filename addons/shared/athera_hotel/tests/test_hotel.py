import io
import zipfile
from datetime import date, timedelta

from odoo import Command
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import TransactionCase, new_test_user, tagged

D1 = date(2026, 12, 1)


def day(n):
    return D1 + timedelta(days=n)


@tagged("post_install", "-at_install")
class HotelCase(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.company.country_id = cls.env.ref("base.id")
        cls.company.write({"athera_hotel_date": D1, "athera_pbjt_rate": 10.0, "athera_hotel_no_show_fee": True})
        cls.company.action_athera_create_pbjt_tax()
        cls.pbjt = cls.company.athera_pbjt_tax_id
        cls.receptionist = new_test_user(cls.env, "hotel_fo", groups="athera_hotel.group_receptionist")
        cls.manager = new_test_user(cls.env, "hotel_mgr", groups="athera_hotel.group_manager")
        cls.housekeeper = new_test_user(cls.env, "hotel_hk", groups="athera_hotel.group_housekeeping")
        Product = cls.env["product.template"]
        cls.deluxe = Product.create(
            {"name": "Deluxe", "athera_is_room_type": True, "list_price": 500000, "athera_extra_bed_price": 100000}
        )
        cls.suite = Product.create({"name": "Suite", "athera_is_room_type": True, "list_price": 900000})
        Room = cls.env["athera.hotel.room"]
        cls.d101, cls.d102 = Room.create(
            [
                {"name": "101", "floor": "1", "room_type_id": cls.deluxe.id},
                {"name": "102", "floor": "1", "room_type_id": cls.deluxe.id},
            ]
        )
        cls.s201 = Room.create({"name": "201", "floor": "2", "room_type_id": cls.suite.id})
        cls.minibar = cls.env["product.product"].create(
            {"name": "Minibar", "type": "service", "list_price": 50000, "taxes_id": [Command.clear()]}
        )
        cls.guest = cls.env["res.partner"].create(
            {"name": "Budi Santoso", "phone": "0812 1111 2222", "country_id": cls.env.ref("base.id").id}
        )
        cls.corporate = cls.env["res.partner"].create({"name": "PT Korporat", "is_company": True})
        cls.cash = cls.env["account.journal"].search(
            [("type", "in", ("cash", "bank")), ("company_id", "=", cls.company.id)], order="type", limit=1
        )

    def _reservation(self, rooms, start=D1, nights=2, partner=None, **values):
        return self.env["sale.order"].create(
            {
                "partner_id": (partner or self.guest).id,
                "athera_is_hotel": True,
                "athera_arrival": start,
                "athera_departure": start + timedelta(days=nights),
                "athera_stay_ids": [
                    Command.create({"room_type_id": tmpl.product_variant_id.id, "room_id": room.id if room else False})
                    for tmpl, room in rooms
                ],
                **values,
            }
        )

    def _checkin(self, stay, room=None, user=None, **values):
        stay = stay.with_user(user) if user else stay
        action = stay.action_checkin()
        wizard = stay.env["athera.hotel.checkin.wizard"].browse(action["res_id"])
        wizard.write({"id_number": "3171000000000001", **({"room_id": room.id} if room else {}), **values})
        return wizard.action_confirm()

    def _audit(self, user=None, **values):
        wizard = self.env["athera.hotel.audit.wizard"].with_user(user or self.manager).create(values)
        wizard.action_run()
        return self.env["athera.hotel.audit"].search([], order="id desc", limit=1)

    def _checkout(self, order, journal=None, user=None, stays=None):
        order = order.with_user(user) if user else order
        action = order.with_context(athera_stay_ids=stays.ids if stays else []).action_athera_checkout()
        wizard = order.env["athera.hotel.checkout.wizard"].browse(action["res_id"])
        if journal:
            wizard.journal_id = journal
        return wizard, wizard.action_confirm


class TestRoomsAndAvailability(HotelCase):
    def test_room_type_forces_delivery_and_pbjt(self):
        self.assertEqual(self.deluxe.type, "service")
        self.assertEqual(self.deluxe.invoice_policy, "delivery")
        self.assertEqual(self.deluxe.taxes_id, self.pbjt, "PBJT replaces the default sales tax")
        with self.assertRaises(ValidationError):
            self.deluxe.invoice_policy = "order"
        self.assertEqual(self.deluxe.athera_room_count, 2)

    def test_availability_blocks_and_back_to_back(self):
        tmpl = self.deluxe
        self.assertEqual(tmpl._athera_free_rooms(D1, day(3)), 2)
        self._reservation([(self.deluxe, self.d101)], nights=3).action_confirm()
        self.assertEqual(tmpl._athera_free_rooms(D1, day(3)), 1)
        self.env["athera.hotel.room.block"].create(
            {"room_id": self.d102.id, "date_from": day(1), "date_to": day(2), "reason": "AC broken"}
        )
        free = tmpl._athera_free_by_night(D1, day(3))
        self.assertEqual([free[D1], free[day(1)], free[day(2)]], [1, 0, 1])
        self.assertEqual(tmpl._athera_free_rooms(day(3), day(5)), 2, "departure day is free again")
        # Back-to-back on the same room: departure day = next arrival.
        nxt = self._reservation([(self.deluxe, self.d101)], start=day(3))
        nxt.action_confirm()
        self.assertEqual(nxt.state, "sale")

    def test_confirm_short_refused_manager_overbooks_type_never_a_room(self):
        self._reservation([(self.suite, self.s201)]).action_confirm()
        short = self._reservation([(self.suite, False)], start=day(1))
        self.assertTrue(short.athera_availability_warning)
        with self.assertRaises(UserError):
            short.with_user(self.receptionist).action_confirm()
        short.with_user(self.manager).action_confirm()
        self.assertEqual(short.athera_hotel_status, "confirmed", "overbooking per room type by a manager")
        double = self._reservation([(self.suite, self.s201)], start=day(1))
        with self.assertRaises(ValidationError):
            double.with_user(self.manager).action_confirm()
        with self.assertRaises(ValidationError):
            short.athera_stay_ids.room_id = self.s201

    def test_block_refused_over_guests(self):
        self._reservation([(self.deluxe, self.d101)]).action_confirm()
        with self.assertRaises(ValidationError):
            self.env["athera.hotel.room.block"].create(
                {"room_id": self.d101.id, "date_from": D1, "date_to": day(1), "reason": "Paint"}
            )

    def test_folio_line_and_reprice_on_date_change(self):
        pricelist = self.env["product.pricelist"].create(
            {
                "name": "High season",
                "item_ids": [
                    Command.create(
                        {
                            "applied_on": "1_product",
                            "product_tmpl_id": self.deluxe.id,
                            "compute_price": "fixed",
                            "fixed_price": 650000,
                            "date_start": "2026-12-20 00:00:00",
                            "date_end": "2026-12-31 23:59:59",
                        }
                    )
                ],
            }
        )
        order = self._reservation([(self.deluxe, False)], nights=3, pricelist_id=pricelist.id)
        line = order.athera_stay_ids.sale_line_id
        self.assertEqual((line.product_uom_qty, line.price_unit), (3, 500000))
        self.assertIn(self.pbjt, line.tax_ids)
        order.write({"athera_arrival": day(24), "athera_departure": day(26)})
        self.assertEqual((line.product_uom_qty, line.price_unit), (2, 650000), "re-priced from the arrival date rule")
        order.athera_stay_ids.extra_bed = True
        self.assertEqual(line.price_unit, 750000)
        self.assertFalse(order.athera_long_stay)
        order.write({"athera_departure": day(24 + 31)})
        self.assertTrue(order.athera_long_stay, "more than 30 nights warns about PBJT")


class TestFrontOffice(HotelCase):
    def test_stay_status_only_through_actions(self):
        """Security audit 2026-12-26: no check-in without registration, no check-out with an open folio."""
        order = self._reservation([(self.deluxe, self.d101)])
        order.action_confirm()
        stay = order.athera_stay_ids.with_user(self.receptionist)
        for state in ("checked_in", "checked_out", "cancel"):
            with self.assertRaises(AccessError):
                stay.write({"state": state})
        self._checkin(order.athera_stay_ids, user=self.receptionist)
        self.assertEqual(stay.state, "checked_in")

    def test_checkin_rules(self):
        order = self._reservation([(self.deluxe, False)])
        order.action_confirm()
        stay = order.athera_stay_ids
        self.assertEqual(stay.state, "confirmed")
        other = self._reservation([(self.deluxe, self.d101)])
        other.action_confirm()
        with self.assertRaises(UserError):
            self._checkin(stay, room=self.d101, user=self.receptionist)
        self.d102.hk_status = "dirty"
        with self.assertRaises(UserError):
            self._checkin(stay, room=self.d102, user=self.receptionist)
        foreigner = self.env.ref("base.au")
        with self.assertRaises(UserError):
            self._checkin(stay, room=self.d102, confirm_dirty=True, nationality_id=foreigner.id, id_type="ktp")
        self.company.athera_hotel_date = day(-1)
        with self.assertRaises(UserError):
            self._checkin(stay, room=self.d102, confirm_dirty=True)
        self.company.athera_hotel_date = D1
        action = self._checkin(
            stay,
            room=self.d102,
            user=self.receptionist,
            confirm_dirty=True,
            deposit_amount=300000,
            journal_id=self.cash.id,
        )
        self.assertEqual(action["report_name"], "athera_hotel.report_registration")
        self.assertEqual((stay.state, stay.room_id, stay.guest_id), ("checked_in", self.d102, self.guest))
        self.assertEqual(order.athera_hotel_status, "checked_in")
        self.assertEqual(self.d102.board_status, "occupied")
        deposit = order.invoice_ids
        self.assertEqual(len(deposit), 1)
        self.assertIn(deposit.payment_state, ("paid", "in_payment"))
        self.assertEqual(order.athera_payment_count, 1)
        html, _type = self.env["ir.actions.report"]._render_qweb_html(
            "athera_hotel.action_report_registration", stay.ids
        )
        self.assertIn("3171000000000001", html.decode())

    def test_night_audit_posts_once_and_no_show_fee(self):
        stay_in = self._reservation([(self.deluxe, self.d101)], nights=2)
        no_show = self._reservation([(self.suite, False)], nights=2)
        (stay_in | no_show).action_confirm()
        self._checkin(stay_in.athera_stay_ids)
        audit = self._audit()
        line = stay_in.athera_stay_ids.sale_line_id
        self.assertEqual((audit.date, audit.nights_posted, audit.no_show_count), (D1, 1, 1))
        self.assertEqual(audit.room_revenue, 500000)
        self.assertAlmostEqual(audit.occupancy, 100 / 3, places=2)
        self.assertEqual(line.qty_delivered, 1)
        self.assertEqual(self.company.athera_hotel_date, day(1))
        ns = no_show.athera_stay_ids
        self.assertEqual((ns.state, no_show.athera_hotel_status), ("no_show", "no_show"))
        self.assertEqual((ns.sale_line_id.product_uom_qty, ns.sale_line_id.qty_delivered), (1, 1), "first night fee")
        with self.assertRaises(UserError):
            self.company.athera_hotel_date = D1
            self._audit()
        self.company.athera_hotel_date = day(1)
        self._audit()
        self.assertEqual(line.qty_delivered, 2)
        self.assertEqual(stay_in.athera_stay_ids.nights_posted, 2)
        # Departure day: nothing posted, warning listed.
        audit = self._audit()
        self.assertEqual(audit.nights_posted, 0)
        self.assertIn("101", audit.warnings)
        self.assertEqual(line.qty_delivered, 2)
        self.company.athera_hotel_date = date(2099, 1, 1)
        with self.assertRaises(UserError):
            self._audit()

    def test_no_show_waiver_only_for_managers(self):
        order = self._reservation([(self.suite, False)])
        order.action_confirm()
        with self.assertRaises(AccessError):
            self._audit(user=self.receptionist, charge_no_show_fee=False)
        self._audit(charge_no_show_fee=False)
        line = order.athera_stay_ids.sale_line_id
        self.assertEqual((line.product_uom_qty, line.qty_delivered), (0, 0))

    def test_checkout_invoice_deposit_and_balance(self):
        order = self._reservation([(self.deluxe, self.d101)], nights=2)
        order.action_confirm()
        stay = order.athera_stay_ids
        self._checkin(stay, deposit_amount=300000, journal_id=self.cash.id)
        stay.action_add_charge()
        charge = self.env["sale.order.line"].create(
            {"order_id": order.id, "athera_stay_id": stay.id, "product_id": self.minibar.id, "product_uom_qty": 1}
        )
        self.assertIn("101", charge.name)
        self._audit()
        self._audit()
        self.assertEqual(stay.sale_line_id.qty_delivered, 2)
        wizard, confirm = self._checkout(order)
        self.assertTrue(wizard.is_last)
        self.assertEqual(wizard.room_amount, 1100000)
        self.assertEqual(wizard.extras_amount, 50000)
        self.assertGreater(wizard.amount_due, 0)
        with self.assertRaises(UserError):
            confirm()
        wizard, confirm = self._checkout(order, journal=self.cash, user=self.receptionist)
        self.assertEqual(wizard.folio_balance + wizard.deposit_amount, 1150000)
        confirm()
        invoices = order.invoice_ids.filtered(lambda m: m.state == "posted")
        self.assertEqual(
            sum(invoices.mapped("amount_total_signed")), 1150000, "2 nights + PBJT + minibar, deposit deducted"
        )
        self.assertTrue(all(m.payment_state in ("paid", "in_payment") for m in invoices))
        self.assertEqual(order.athera_balance, 0)
        self.assertEqual((stay.state, order.athera_hotel_status), ("checked_out", "checked_out"))
        self.assertEqual(self.d101.hk_status, "dirty")
        self.assertTrue(self.d101.activity_ids)
        # PBJT on room nights reaches the PBJT recap.
        recap = self.env["athera.fnb.report"].pbjt_monthly(2026, self.company.id)
        december = next(m for m in recap["months"] if m["month"] == 12)
        self.assertGreaterEqual(december["base"], 1000000)
        self.assertGreaterEqual(december["tax"], 100000)
        # Housekeeping cleans, only a manager inspects.
        self.d101.with_user(self.housekeeper).action_set_clean()
        self.assertEqual(self.d101.hk_status, "clean")
        self.assertFalse(self.d101.activity_ids)
        with self.assertRaises(AccessError):
            self.d101.with_user(self.housekeeper).action_set_inspected()
        self.d101.with_user(self.manager).action_set_inspected()

    def test_checkout_city_ledger_and_partial(self):
        order = self._reservation(
            [(self.deluxe, self.d101), (self.deluxe, self.d102)], partner=self.corporate, athera_source="corporate"
        )
        order.action_confirm()
        first, second = order.athera_stay_ids
        self._checkin(first, guest_id=self.guest.id)
        self._checkin(second, guest_id=self.guest.id)
        self._audit()
        wizard, confirm = self._checkout(order, stays=first)
        self.assertFalse(wizard.is_last)
        confirm()
        self.assertFalse(order.invoice_ids, "invoiced when the last room leaves")
        wizard, confirm = self._checkout(order)
        self.assertTrue(wizard.city_ledger)
        self.assertEqual(wizard.amount_due, 0)
        confirm()
        invoice = order.invoice_ids
        self.assertEqual((invoice.partner_id, invoice.payment_state), (self.corporate, "not_paid"))
        self.assertEqual(invoice.amount_total, 2 * 550000)
        self.env["athera.hotel.overview"].action_open()
        [figures] = self.env["athera.hotel.overview"].search([("company_id", "=", self.company.id)]).overview_figures()
        self.assertEqual(figures["city_ledger_open"], 1100000)


class TestReports(HotelCase):
    def test_occupancy_adr_revpar(self):
        # 3 rooms; night 1: 101 (500k) + 201 (900k); night 2: 101 only; 102 out of order night 2.
        self._reservation([(self.deluxe, self.d101)], nights=2).action_confirm()
        self._reservation([(self.suite, self.s201)], nights=1).action_confirm()
        self.env["athera.hotel.room.block"].create(
            {"room_id": self.d102.id, "date_from": day(1), "date_to": day(2), "reason": "Repair"}
        )
        stats = self.env["athera.hotel.overview"].stats(self.company, D1, day(2))
        self.assertEqual((stats["rooms_available"], stats["rooms_sold"]), (5, 3))
        self.assertEqual(stats["revenue"], 1900000)
        self.assertAlmostEqual(stats["occupancy"], 60.0)
        self.assertAlmostEqual(stats["adr"], 1900000 / 3, places=2)
        self.assertAlmostEqual(stats["revpar"], 380000)
        nights = self.env["athera.hotel.night"].search([("company_id", "=", self.company.id)])
        self.assertEqual(len(nights), 3)

    def test_foreign_guest_list_and_xlsx(self):
        order = self._reservation([(self.deluxe, self.d101)])
        order.action_confirm()
        stay = order.athera_stay_ids
        self._checkin(
            stay,
            nationality_id=self.env.ref("base.au").id,
            id_type="passport",
            id_number="PA1234567",
            birth_date="1990-05-01",
        )
        self.assertTrue(stay.is_foreign)
        pending = self.env["athera.hotel.stay"].search(
            [
                ("is_foreign", "=", True),
                ("apoa_reported_date", "=", False),
                ("state", "in", ("checked_in", "checked_out")),
            ]
        )
        self.assertIn(stay, pending)
        action = stay.with_user(self.receptionist).action_apoa_export()
        attachment = self.env["ir.attachment"].browse(int(action["url"].split("/")[3].split("?")[0]))
        with zipfile.ZipFile(io.BytesIO(attachment.raw)) as book:
            strings = book.read("xl/sharedStrings.xml").decode()
        self.assertIn("PA1234567", strings)
        stay.with_user(self.receptionist).action_apoa_mark_reported()
        self.assertTrue(stay.apoa_reported_date)

    def test_confirmation_whatsapp_and_overview(self):
        order = self._reservation([(self.deluxe, self.d101)])
        order.action_confirm()
        html, _type = self.env["ir.actions.report"]._render_qweb_html(
            "athera_hotel.action_report_confirmation", order.ids
        )
        self.assertIn("Deluxe", html.decode())
        self.assertEqual(order.action_athera_send_confirmation()["res_model"], "mail.compose.message")
        self.assertTrue(order.action_athera_whatsapp()["url"].startswith("https://wa.me/6281211112222?text="))
        self.env["athera.hotel.overview"].action_open()
        overview = self.env["athera.hotel.overview"].search([("company_id", "=", self.company.id)])
        self.assertEqual(overview.arrivals_today, 1)
        self.assertIn("Deluxe: 1", overview.free_tonight)
        self.assertIn("revpar_month", overview.overview_figures()[0])
        self.assertEqual(self.guest.athera_stay_count, 0)
        self._checkin(order.athera_stay_ids)
        self.guest.invalidate_recordset(["athera_stay_count"])
        self.assertEqual(self.guest.athera_stay_count, 1)


class TestAccess(HotelCase):
    def test_housekeeping_sees_no_amounts_or_ids(self):
        order = self._reservation([(self.deluxe, self.d101)])
        order.action_confirm()
        self._checkin(order.athera_stay_ids)
        stay = order.athera_stay_ids.with_user(self.housekeeper)
        self.assertEqual(stay.room_id, self.d101)
        with self.assertRaises(AccessError):
            stay.read(["id_number"])
        with self.assertRaises(AccessError):
            stay.read(["price_night"])
        with self.assertRaises(AccessError):
            order.with_user(self.housekeeper).read(["amount_total"])
        self.assertEqual(self.d101.with_user(self.housekeeper).board_status, "occupied")

    def test_company_isolation(self):
        other = self.env["res.company"].create({"name": "Hotel Lain"})
        room_type = self.env["product.template"].create(
            {"name": "Standard", "athera_is_room_type": True, "company_id": other.id}
        )
        room = self.env["athera.hotel.room"].create({"name": "1", "room_type_id": room_type.id, "company_id": other.id})
        self.assertNotIn(room, self.env["athera.hotel.room"].with_user(self.manager).search([]))

    def test_views_and_menus(self):
        for model, views in (
            ("sale.order", ("list", "form", "kanban", "calendar", "search")),
            ("athera.hotel.stay", ("calendar", "list", "form", "pivot", "graph", "search")),
            ("athera.hotel.room", ("kanban", "list", "form", "search")),
            ("athera.hotel.audit", ("list", "form")),
            ("athera.hotel.night", ("pivot", "graph", "list", "search")),
            ("athera.hotel.daily", ("list", "pivot", "graph", "search")),
            ("athera.hotel.overview", ("kanban",)),
            ("athera.hotel.checkin.wizard", ("form",)),
            ("athera.hotel.checkout.wizard", ("form",)),
            ("athera.hotel.audit.wizard", ("form",)),
            ("product.template", ("form", "search")),
            ("res.partner", ("form",)),
        ):
            for view in views:
                self.env[model].with_user(self.manager).get_view(view_type=view)
        self.env["res.config.settings"].get_view(view_type="form")
        self.env["athera.hotel.night"].with_user(self.manager).search([])
        self.env["athera.hotel.daily"].with_user(self.manager).search([])
        self.env["sale.order"].with_user(self.receptionist).search([("athera_is_hotel", "=", True)])
        visible = self.env["ir.ui.menu"].with_user(self.receptionist)._visible_menu_ids()
        self.assertIn(self.env.ref("athera_hotel.menu_reservations").id, visible)
        self.assertNotIn(self.env.ref("athera_hotel.menu_config").id, visible)
        visible = self.env["ir.ui.menu"].with_user(self.housekeeper)._visible_menu_ids()
        self.assertIn(self.env.ref("athera_hotel.menu_housekeeping").id, visible)
        self.assertNotIn(self.env.ref("athera_hotel.menu_front").id, visible)
        self.env["athera.hotel.room"].with_user(self.housekeeper).search([])
        html, _type = self.env["ir.actions.report"]._render_qweb_html(
            "athera_hotel.action_report_housekeeping", (self.d101 | self.d102).ids
        )
        self.assertIn("Rooms to Clean", html.decode())
