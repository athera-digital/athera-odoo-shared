from datetime import datetime, timedelta
from urllib.parse import unquote

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import TransactionCase, new_test_user, tagged

from odoo.addons.athera_laundry.models.laundry_order import wa_phone


def utc(local_string):
    """Asia/Jakarta (UTC+7, no DST) wall time → naive UTC."""
    return datetime.fromisoformat(local_string) - timedelta(hours=7)


@tagged("post_install", "-at_install")
class TestLaundry(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.tz = "Asia/Jakarta"
        cls.env.user.group_ids |= cls.env.ref("sales_team.group_sale_manager") | cls.env.ref(
            "stock.group_stock_manager"
        )
        cls.company = cls.env.company
        cls.company.write({"athera_laundry_open_hour": 7.0, "athera_laundry_close_hour": 21.0})
        cls.regular = cls.env.ref("athera_laundry.level_regular")
        cls.express = cls.env.ref("athera_laundry.level_express")
        cls.kilat = cls.env.ref("athera_laundry.level_kilat")
        cls.kg = cls.env.ref("uom.product_uom_kgm")
        cls.units = cls.env.ref("uom.product_uom_unit")
        service = {"type": "service", "taxes_id": [Command.clear()]}
        cls.kiloan = cls.env["product.product"].create(
            {
                "name": "Cuci Kiloan Uji",
                "uom_id": cls.kg.id,
                "list_price": 8_000,
                "athera_laundry_item": True,
                **service,
            }
        )
        cls.shirt = cls.env["product.product"].create(
            {"name": "Kemeja Satuan Uji", "list_price": 15_000, "athera_laundry_item": True, **service}
        )
        cls.delivery = cls.env["product.product"].create({"name": "Antar Jemput Uji", "list_price": 10_000, **service})
        cls.customer = cls.env["res.partner"].create({"name": "Bu Sari & Anak", "phone": "0812-3456-7890"})

    def _sale(self, level=None, kg=3.5, shirts=2, partner=None):
        lines = [Command.create({"product_id": self.kiloan.id, "product_uom_qty": kg})]
        if shirts:
            lines.append(Command.create({"product_id": self.shirt.id, "product_uom_qty": shirts}))
        lines.append(Command.create({"product_id": self.delivery.id, "product_uom_qty": 1}))
        order = self.env["sale.order"].create(
            {
                "partner_id": (partner or self.customer).id,
                "athera_laundry_level_id": (level or self.regular).id,
                "order_line": lines,
            }
        )
        order.action_confirm()
        return order

    # ------------------------------------------------------------------ promised date
    def test_promised_date_per_service_level(self):
        cases = [
            (self.regular, "2026-12-01 10:00", "2026-12-04 21:00"),
            (self.express, "2026-12-01 10:00", "2026-12-02 21:00"),
            (self.express, "2026-12-01 22:30", "2026-12-03 21:00"),  # after closing: counts from the next day
            (self.kilat, "2026-12-01 10:00", "2026-12-01 16:00"),
            (self.kilat, "2026-12-01 18:00", "2026-12-02 10:00"),  # 3 h today, 3 h after opening tomorrow
            (self.kilat, "2026-12-01 05:00", "2026-12-01 13:00"),  # before opening: starts at 07:00
            (self.kilat, "2026-12-01 22:00", "2026-12-02 13:00"),  # after closing
            (self.kilat, "2026-12-31 20:00", "2027-01-01 12:00"),  # across the year end
        ]
        for level, received, expected in cases:
            with self.subTest(level=level.name, received=received):
                self.assertEqual(level.promised_date(utc(received), self.company), utc(expected))

    def test_promised_date_follows_company_hours(self):
        self.company.athera_laundry_close_hour = 17.0
        self.assertEqual(self.kilat.promised_date(utc("2026-12-01 14:00"), self.company), utc("2026-12-02 10:00"))
        with self.assertRaises(ValidationError):
            self.company.athera_laundry_open_hour = 18.0

    # ------------------------------------------------------------------ sale order → laundry order
    def test_confirm_creates_laundry_order(self):
        sale = self._sale(kg=3.5, shirts=2)
        laundry = sale.athera_laundry_order_ids
        self.assertEqual(len(laundry), 1)
        self.assertTrue(laundry.name.startswith("LDR/"))
        self.assertEqual(laundry.weight_kg, 3.5)
        self.assertEqual(laundry.item_count, 2)  # delivery fee is not a laundry item
        self.assertEqual(laundry.state, "received")
        self.assertEqual(laundry.amount_due, sale.amount_unpaid)
        self.assertGreater(laundry.amount_due, 0)
        self.assertEqual(laundry.date_promised, self.regular.promised_date(laundry.date_received, self.company))
        # grams count as kg
        sale.order_line[0].write({"product_uom_qty": 500, "product_uom_id": self.env.ref("uom.product_uom_gram").id})
        self.assertEqual(laundry.weight_kg, 0.5)

    def test_sale_without_level_has_no_laundry_order(self):
        sale = self.env["sale.order"].create(
            {"partner_id": self.customer.id, "order_line": [Command.create({"product_id": self.shirt.id})]}
        )
        sale.action_confirm()
        self.assertFalse(sale.athera_laundry_order_ids)

    # ------------------------------------------------------------------ stages
    def test_stage_flow(self):
        laundry = self._sale().athera_laundry_order_ids
        with self.assertRaises(UserError):
            laundry.action_done()  # not ready yet
        laundry.action_next_stage()
        self.assertEqual(laundry.state, "washing")
        laundry.action_next_stage()
        self.assertEqual(laundry.state, "ironing")
        laundry.action_ready()
        self.assertEqual(laundry.state, "ready")
        self.assertTrue(laundry.date_ready)
        laundry.state = "washing"  # rewash: back is allowed before pick-up
        self.assertFalse(laundry.date_ready)
        laundry.action_ready()
        laundry.action_done()
        self.assertEqual(laundry.state, "done")
        self.assertTrue(laundry.date_done)
        for state in ("ready", "washing", "cancel"):
            with self.subTest(state=state), self.assertRaises(UserError):
                laundry.state = state
        with self.assertRaises(UserError):
            laundry.unlink()

    def test_cancel_is_final_and_unlinkable(self):
        laundry = self._sale().athera_laundry_order_ids
        laundry.action_cancel()
        with self.assertRaises(UserError):
            laundry.action_ready()
        laundry.unlink()

    # ------------------------------------------------------------------ label
    def test_label_renders_one_page_per_bag(self):
        laundry = self._sale().athera_laundry_order_ids
        laundry.bag_count = 2
        html = self.env["ir.actions.report"]._render_qweb_html("athera_laundry.report_label", laundry.ids)[0]
        html = html.decode()
        self.assertIn(laundry.name, html)
        self.assertIn("Bu Sari &amp; Anak", html)
        self.assertIn("3.50", html)
        self.assertIn("Kantong 1/2", html)
        self.assertIn("Kantong 2/2", html)

    # ------------------------------------------------------------------ WhatsApp
    def test_wa_phone_normalisation(self):
        for raw, expected in [
            ("0812-3456-7890", "6281234567890"),
            ("+62 812 3456 7890", "6281234567890"),
            ("812 3456 7890", "6281234567890"),
            ("(021) 555-1234", "62215551234"),
            ("123", ""),
            (False, ""),
        ]:
            with self.subTest(raw=raw):
                self.assertEqual(wa_phone(raw), expected)

    def test_whatsapp_link_escapes_text(self):
        laundry = self._sale().athera_laundry_order_ids
        laundry.action_next_stage()
        action = laundry.action_ready()  # opens the click-to-chat link
        url = action["url"]
        self.assertEqual(action["type"], "ir.actions.act_url")
        self.assertTrue(url.startswith("https://wa.me/6281234567890?text="))
        query = url.split("?text=", 1)[1]
        for char in " &\n#?+":
            self.assertNotIn(char, query)
        text = unquote(query)
        self.assertIn("Halo Bu Sari & Anak,", text)
        self.assertIn(laundry.name, text)
        self.assertIn("Sisa tagihan", text)

    def test_ready_without_phone_just_moves_on(self):
        nobody = self.env["res.partner"].create({"name": "Tanpa Telepon"})
        laundry = self._sale(partner=nobody).athera_laundry_order_ids
        self.assertIs(laundry.action_ready(), True)
        with self.assertRaises(UserError):
            laundry.action_whatsapp()

    # ------------------------------------------------------------------ unclaimed
    def test_unclaimed_list(self):
        self.company.athera_laundry_unclaimed_days = 14
        old, recent, done = (self._sale().athera_laundry_order_ids for _ in range(3))
        (old | recent | done).action_ready()
        done.action_done()
        old.date_ready = fields.Datetime.now() - timedelta(days=20)
        done.date_ready = fields.Datetime.now() - timedelta(days=30)
        recent.date_ready = fields.Datetime.now() - timedelta(days=3)
        rows = self.env["athera.laundry.order"].unclaimed()
        self.assertEqual([row["ticket"] for row in rows], [old.name])
        self.assertEqual(rows[0]["days_waiting"], 20)
        self.assertEqual(rows[0]["amount_due"], old.amount_due)
        action = self.env["athera.laundry.order"].action_open_unclaimed()
        self.assertEqual(action["domain"], [("id", "in", [old.id])])

    # ------------------------------------------------------------------ cost per kg
    def test_consumable_cost_per_kg(self):
        warehouse = self.env["stock.warehouse"].search([("company_id", "=", self.company.id)], limit=1)
        stock = warehouse.lot_stock_id
        usage = self.env["stock.location"].create(
            {"name": "Pemakaian Laundry Uji", "usage": "inventory", "company_id": self.company.id}
        )
        detergent = self.env["product.product"].create(
            {"name": "Deterjen Uji", "is_storable": True, "standard_price": 20_000, "uom_id": self.kg.id}
        )
        self.env["stock.quant"]._update_available_quantity(detergent, stock, 10)

        def move(src, dest, qty):
            record = self.env["stock.move"].create(
                {
                    "product_id": detergent.id,
                    "product_uom_qty": qty,
                    "location_id": src.id,
                    "location_dest_id": dest.id,
                    "company_id": self.company.id,
                }
            )
            record._action_confirm()
            record._action_assign()
            record.quantity = qty
            record.picked = True
            record._action_done()
            return record

        with self.assertRaises(UserError):
            self.env["athera.laundry.report"].consumable_cost("2026-01-01", "2099-12-31")
        self.company.athera_laundry_usage_location_id = usage
        move(stock, usage, 2.0)
        move(usage, stock, 0.5)  # returned to the shelf
        self._sale(kg=6)
        self._sale(kg=4).athera_laundry_order_ids.action_cancel()  # cancelled kg do not count
        today = fields.Date.context_today(self.env.user)
        values = self.env["athera.laundry.report"].consumable_cost(today, today)
        self.assertEqual(len(values["rows"]), 1)
        self.assertEqual(values["rows"][0]["qty"], 1.5)
        self.assertEqual(values["total_cost"], 30_000)
        self.assertEqual(values["kg"], 6)
        self.assertEqual(values["cost_per_kg"], 5_000)
        wizard = self.env["athera.laundry.cost.wizard"].create({"date_from": today, "date_to": today})
        self.assertEqual(wizard.action_xlsx()["type"], "ir.actions.act_url")
        self.assertTrue(bytes(wizard.file_data).startswith(b"PK"))
        html = self.env["ir.actions.report"]._render_qweb_html(
            "athera_laundry.report_cost", wizard.ids, data=wizard._data()
        )[0]
        self.assertIn(b"5,000", html)

    # ------------------------------------------------------------------ multi-company
    def test_multi_company_isolation(self):
        laundry = self._sale().athera_laundry_order_ids
        other = self.env["res.company"].create({"name": "Laundry Lain Uji"})
        user = new_test_user(
            self.env,
            "laundry_other",
            groups="sales_team.group_sale_salesman,stock.group_stock_user",
            company_id=other.id,
            company_ids=[Command.set(other.ids)],
        )
        Order = self.env["athera.laundry.order"].with_user(user)
        self.assertFalse(Order.search([("id", "=", laundry.id)]))
        with self.assertRaises(AccessError):
            laundry.with_user(user).read(["name"])
        with self.assertRaises(AccessError):
            Order.unclaimed(company_id=self.company.id)
        with self.assertRaises(AccessError):
            self.env["athera.laundry.report"].with_user(user).consumable_cost(
                "2026-01-01", "2026-01-31", self.company.id
            )
        own_level = self.env["athera.laundry.service.level"].create(
            {"name": "Khusus A", "duration": 2, "unit": "day", "company_id": self.company.id}
        )
        levels = self.env["athera.laundry.service.level"].with_user(user).search([])
        self.assertNotIn(own_level, levels)
        self.assertIn(self.regular, levels)  # shared defaults
