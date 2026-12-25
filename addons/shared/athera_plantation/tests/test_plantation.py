from datetime import date, datetime

from psycopg2 import IntegrityError

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, new_test_user, tagged
from odoo.tools import mute_logger

D1 = date(2026, 12, 1)


@tagged("post_install", "-at_install")
class PlantationCase(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        Account = cls.env["account.account"]
        cls.acc_material = Account.create({"code": "P51001", "name": "Field material", "account_type": "expense"})
        cls.acc_tbm = Account.create({"code": "P15001", "name": "TBM", "account_type": "asset_non_current"})
        cls.acc_contra = Account.create({"code": "P51999", "name": "TBM capitalised", "account_type": "expense"})
        cls.acc_advance = Account.create({"code": "P11501", "name": "Farmer advances", "account_type": "asset_current"})
        cls.acc_pph22 = Account.create(
            {"code": "P21302", "name": "PPh 22 payable", "account_type": "liability_current"}
        )
        cls.acc_asset = Account.create({"code": "P16001", "name": "Bearer plants", "account_type": "asset_non_current"})
        cls.acc_dep = Account.create(
            {"code": "P16901", "name": "Acc. dep. bearer", "account_type": "asset_non_current"}
        )
        cls.acc_dep_exp = Account.create({"code": "P68001", "name": "Dep. bearer", "account_type": "expense"})
        cls.company.write(
            {
                "athera_plt_material_account_id": cls.acc_material.id,
                "athera_plt_tbm_account_id": cls.acc_tbm.id,
                "athera_plt_tbm_contra_account_id": cls.acc_contra.id,
                "athera_plt_advance_account_id": cls.acc_advance.id,
                "athera_plt_pph22_account_id": cls.acc_pph22.id,
                "athera_plt_daily_rate": 120000,
            }
        )
        cls.manager = new_test_user(cls.env, "plt_mgr", groups="athera_plantation.group_manager")
        cls.mandor_user = new_test_user(cls.env, "plt_mandor", groups="athera_plantation.group_mandor")
        cls.other_mandor_user = new_test_user(cls.env, "plt_mandor2", groups="athera_plantation.group_mandor")
        cls.krani = new_test_user(cls.env, "plt_krani", groups="athera_plantation.group_weighbridge")
        Employee = cls.env["hr.employee"]
        cls.mandor = Employee.create({"name": "Mandor Joko", "user_id": cls.mandor_user.id})
        cls.mandor2 = Employee.create({"name": "Mandor Udin", "user_id": cls.other_mandor_user.id})
        cls.w1 = Employee.create({"name": "Pemanen Ali"})
        cls.w2 = Employee.create({"name": "Pemanen Bayu"})
        cls.palm = cls.env.ref("athera_plantation.crop_oil_palm")
        cls.tbs = cls.palm.product_id
        cls.tbs.standard_price = 1500
        cls.afd = cls.env["athera.plantation.afdeling"].create({"code": "AFD1", "name": "Afdeling I"})
        Block = cls.env["athera.plantation.block"]
        cls.a01 = Block.create(
            {
                "code": "A01",
                "afdeling_id": cls.afd.id,
                "crop_id": cls.palm.id,
                "area": 25.0,
                "tree_count": 3400,
                "state": "tm",
                "bunch_weight": 20.0,
            }
        )
        cls.a02 = Block.create(
            {
                "code": "A02",
                "afdeling_id": cls.afd.id,
                "crop_id": cls.palm.id,
                "area": 20.0,
                "tree_count": 2700,
                "state": "tm",
                "bunch_weight": 18.0,
            }
        )
        cls.b01 = Block.create(
            {"code": "B01", "afdeling_id": cls.afd.id, "crop_id": cls.palm.id, "area": 10.0, "tree_count": 1360}
        )
        cls.rate = cls.env["athera.plantation.rate"].create(
            {
                "crop_id": cls.palm.id,
                "work_type": "harvest",
                "unit": "kg",
                "basis": 1000,
                "daily_wage": 100000,
                "rate": 50,
                "rate2": 80,
                "penalty_unripe": 5000,
                "penalty_stalk": 1000,
            }
        )
        cls.fertiliser = cls.env["product.product"].create(
            {
                "name": "NPK 15-15-15",
                "is_storable": True,
                "standard_price": 10000,
                "uom_id": cls.env.ref("uom.product_uom_kgm").id,
            }
        )
        cls.farmer = cls.env["res.partner"].create(
            {"name": "Pak Darto", "category_id": [Command.link(cls.env.ref("athera_plantation.tag_plasma").id)]}
        )
        cls.farmer2 = cls.env["res.partner"].create({"name": "Bu Sri"})
        cls.mill = cls.env["res.partner"].create({"name": "PKS Sawit Jaya", "is_company": True})
        cls.price = cls.env["athera.plantation.price"].create(
            {"crop_id": cls.palm.id, "date_from": date(2026, 12, 1), "date_to": date(2026, 12, 15), "price": 2500}
        )
        cls.warehouse = cls.env["stock.warehouse"].search([("company_id", "=", cls.company.id)], limit=1)

    def _qty(self, product):
        return product.with_context(warehouse_id=self.warehouse.id).qty_available

    def _sheet(self, lines, mandor=None, day=D1):
        return self.env["athera.plantation.harvest"].create(
            {
                "mandor_id": (mandor or self.mandor).id,
                "date": day,
                "line_ids": [Command.create(vals) for vals in lines],
            }
        )

    def _ticket(self, partner, gross, tare, **values):
        return self.env["athera.plantation.ticket"].create(
            {
                "partner_id": partner.id,
                "crop_id": self.palm.id,
                "date": datetime(2026, 12, 3, 3, 0),
                "gross": gross,
                "tare": tare,
                **values,
            }
        )


class TestEstate(PlantationCase):
    def test_block_analytic(self):
        self.assertEqual(self.afd.area, 55.0)
        account = self.a01.analytic_account_id
        self.assertEqual(account.name, "A01")
        self.assertEqual(account.plan_id, self.env.ref("athera_plantation.analytic_plan_block"))
        self.a01.code = "A01X"
        self.assertEqual(account.name, "A01X")
        self.a01.active = False
        self.assertFalse(account.active)
        self.assertAlmostEqual(self.a01.density, 136.0)

    def test_block_code_unique(self):
        with self.assertRaises(IntegrityError), mute_logger("odoo.sql_db"):
            self.env["athera.plantation.block"].create(
                {"code": "A01", "afdeling_id": self.afd.id, "crop_id": self.palm.id, "area": 1}
            )
            self.env.flush_all()


class TestHarvest(PlantationCase):
    def test_kg_from_bunches_and_receipt(self):
        before = self._qty(self.tbs)
        sheet = self._sheet(
            [
                {"employee_id": self.w1.id, "block_id": self.a01.id, "bunches": 60, "loose_kg": 30},
                {"employee_id": self.w2.id, "block_id": self.a02.id, "bunches": 50},
            ]
        )
        self.assertEqual(sheet.line_ids[0].kg, 1200)
        self.assertEqual(sheet.line_ids[0].total_kg, 1230)
        self.assertEqual(sheet.line_ids[1].kg, 900)
        self.assertEqual(sheet.total_kg, 2130)
        self.assertEqual(sheet.total_bunches, 110)
        sheet.with_user(self.manager).action_confirm()
        self.assertEqual(sheet.state, "done")
        self.assertEqual(sheet.picking_id.state, "done")
        self.assertEqual(sorted(sheet.picking_id.move_ids.athera_block_id.mapped("code")), ["A01", "A02"])
        self.assertEqual(self._qty(self.tbs) - before, 2130)
        with self.assertRaises(UserError):
            sheet.line_ids[0].kg = 1
        sheet.with_user(self.manager).action_cancel()
        self.assertEqual(sheet.state, "cancel")
        self.assertEqual(self._qty(self.tbs), before)
        self.assertFalse(sheet.wage_ids)

    def test_one_sheet_per_mandor_day(self):
        self._sheet([{"employee_id": self.w1.id, "block_id": self.a01.id, "kg": 500}])
        with self.assertRaises(IntegrityError), mute_logger("odoo.sql_db"):
            self._sheet([{"employee_id": self.w2.id, "block_id": self.a01.id, "kg": 500}])
            self.env.flush_all()

    def test_only_mature_blocks_and_manager_confirms(self):
        sheet = self._sheet([{"employee_id": self.w1.id, "block_id": self.b01.id, "kg": 300}])
        with self.assertRaises(AccessError):  # security audit 2026-12-26: status only through the actions
            sheet.with_user(self.manager).write({"state": "done"})
        ticket = self._ticket(self.farmer, 5200, 2200)
        with self.assertRaises(AccessError):
            ticket.with_user(self.krani).write({"state": "done"})
        work = self.env["athera.plantation.work"].create(
            {"block_id": self.b01.id, "date": D1, "work_type": "fertilise"}
        )
        with self.assertRaises(AccessError):
            work.with_user(self.manager).write({"state": "done"})
        with self.assertRaises(UserError):
            sheet.with_user(self.manager).action_confirm()
        sheet = self._sheet([{"employee_id": self.w1.id, "block_id": self.a01.id, "kg": 300}], mandor=self.mandor2)
        with self.assertRaises(UserError):
            sheet.with_user(self.mandor_user).action_confirm()

    def test_piece_rate(self):
        rate = self.rate
        self.assertEqual(rate._pay(500), (50000.0, 0.0, 0.0))
        self.assertEqual(rate._pay(1000), (100000.0, 0.0, 0.0))
        self.assertEqual(rate._pay(1500), (100000.0, 25000.0, 0.0))
        self.assertEqual(rate._pay(2500, unripe=2, stalk=3), (100000.0, 1000 * 50 + 500 * 80, 13000.0))
        sheet = self._sheet(
            [
                {"employee_id": self.w1.id, "block_id": self.a01.id, "kg": 900, "unripe": 1},
                {"employee_id": self.w1.id, "block_id": self.a02.id, "kg": 600},
                {"employee_id": self.w2.id, "block_id": self.a01.id, "kg": 800},
            ]
        )
        sheet.with_user(self.manager).action_confirm()
        ali = sheet.wage_ids.filtered(lambda w: w.employee_id == self.w1)
        self.assertEqual(ali.quantity, 1500)
        self.assertEqual(ali.total, 100000 + 25000 - 5000)
        bayu = sheet.wage_ids.filtered(lambda w: w.employee_id == self.w2)
        self.assertEqual(bayu.total, 80000)
        self.assertEqual(sheet.total_pay, 200000)


class TestFieldWork(PlantationCase):
    def test_material_on_block_analytic(self):
        work = self.env["athera.plantation.work"].create(
            {
                "block_id": self.b01.id,
                "date": D1,
                "work_type": "fertilise",
                "worker_ids": [
                    Command.create({"employee_id": self.w1.id, "hk": 1}),
                    Command.create({"employee_id": self.w2.id, "hk": 0.5}),
                ],
                "material_ids": [
                    Command.create({"product_id": self.fertiliser.id, "dosage_type": "tree", "dosage": 0.5})
                ],
            }
        )
        self.assertEqual(work.material_ids.quantity, 680)
        self.assertEqual(work.total_hk, 1.5)
        self.assertEqual(work.labour_cost, 180000)
        work.action_done()
        self.assertEqual(work.picking_id.state, "done")
        lines = self.env["account.analytic.line"].search(self.b01._analytic_domain())
        self.assertAlmostEqual(sum(lines.mapped("amount")), -6_800_000)
        self.assertEqual(self.b01._cost(D1, date(2026, 12, 31))[self.b01.id], 6_800_000)
        self.assertEqual(set(lines.mapped("date")), {D1})  # dated like the work order
        with self.assertRaises(UserError):
            work.action_cancel()


class TestWeighbridge(PlantationCase):
    def test_purchase_tickets_and_bill(self):
        before = self._qty(self.tbs)
        t1 = self._ticket(self.farmer, 5200, 2200, sortasi_pct=2.0)
        self.assertEqual((t1.net, t1.sortasi_kg, t1.net_final), (3000, 60, 2940))
        t1.with_user(self.krani).action_confirm()
        self.assertEqual(t1.price, 2500)
        self.assertEqual(t1.amount, 2940 * 2500)
        t2 = self._ticket(self.farmer, 4000, 2000)
        t2.action_confirm()
        self.assertEqual(t1.purchase_id, t2.purchase_id)
        order = t1.purchase_id
        self.assertEqual(order.athera_price_id, self.price)
        self.assertEqual(order.athera_ticket_count, 2)
        self.assertEqual(self._qty(self.tbs) - before, 4940)
        t3 = self._ticket(self.farmer2, 3000, 2000)
        t3.action_confirm()
        self.assertNotEqual(t3.purchase_id, order)
        advance = self.env["athera.plantation.advance"].create(
            {
                "partner_id": self.farmer.id,
                "description": "Pupuk kredit",
                "amount": 20_000_000,
                "journal_id": self.env["account.journal"]
                .search([("company_id", "=", self.company.id), ("type", "=", "general")], limit=1)
                .id,
                "counterpart_account_id": self.acc_material.id,
            }
        )
        advance.action_post()
        self.assertEqual(advance.move_id.state, "posted")
        bill = order.action_athera_farmer_bill(open_bill=False)
        crop = 4940 * 2500
        self.assertEqual(bill._athera_crop_amount(), crop)
        deduction = bill.invoice_line_ids.filtered("athera_advance_id")
        self.assertEqual(deduction.price_subtotal, -crop)  # capped at the bill amount
        self.assertEqual(bill.amount_total, 0)
        self.assertEqual(advance.balance, 20_000_000 - crop)
        self.assertTrue(t1.billed and t2.billed)
        self.assertFalse(bill.invoice_line_ids.filtered("athera_plt_pph22"))

    def test_pph22_only_for_collectors_above_threshold(self):
        self.company.athera_plt_pph22_collector = True
        small = self._ticket(self.farmer2, 3000, 2000)
        small.action_confirm()
        bill = small.purchase_id.action_athera_farmer_bill(open_bill=False)
        self.assertFalse(bill.invoice_line_ids.filtered("athera_plt_pph22"))  # 2.5 juta, below threshold
        big = self._ticket(self.farmer, 12000, 2000)
        big.action_confirm()
        bill = big.purchase_id.action_athera_farmer_bill(open_bill=False)
        pph = bill.invoice_line_ids.filtered("athera_plt_pph22")
        self.assertEqual(pph.price_subtotal, -round(10000 * 2500 * 0.0025))
        self.assertEqual(pph.account_id, self.acc_pph22)

    def test_no_price_refused(self):
        ticket = self._ticket(self.farmer, 3000, 1000, date=datetime(2026, 12, 20, 3, 0))
        with self.assertRaises(UserError):
            ticket.action_confirm()

    def test_delivery_to_mill_invoiced_on_mill_net(self):
        self._sheet([{"employee_id": self.w1.id, "block_id": self.a01.id, "kg": 20000}]).with_user(
            self.manager
        ).action_confirm()
        order = self.env["sale.order"].create(
            {
                "partner_id": self.mill.id,
                "order_line": [
                    Command.create(
                        {
                            "product_id": self.tbs.id,
                            "product_uom_qty": 30000,
                            "price_unit": 3000,
                            "tax_ids": [Command.clear()],
                        }
                    )
                ],
            }
        )
        order.action_confirm()
        trip = self._ticket(self.mill, 18000, 8000, direction="out", sale_id=order.id)
        trip.action_confirm()
        self.assertEqual(trip.move_id.state, "done")
        self.assertEqual(trip.move_id.quantity, 10000)
        line = order.order_line
        self.assertEqual(line.qty_delivered, 0)  # waits for the mill weight
        trip.write({"mill_net": 9900, "mill_grading_pct": 1.0})
        self.assertEqual(trip.mill_net_final, 9801)
        self.assertEqual(trip.shrink_kg, 199)
        self.assertAlmostEqual(trip.shrink_pct, 1.99)
        self.assertEqual(line.qty_delivered, 9801)
        invoice = order._create_invoices()
        self.assertEqual(invoice.invoice_line_ids.quantity, 9801)
        self.assertEqual(order.athera_ticket_count, 1)
        self.assertTrue(order.picking_ids.filtered(lambda p: p.state not in ("done", "cancel")))  # rest of contract


class TestTbm(PlantationCase):
    def test_capitalise_and_mature(self):
        self.env["athera.plantation.work"].create(
            {
                "block_id": self.b01.id,
                "date": D1,
                "material_ids": [Command.create({"product_id": self.fertiliser.id, "quantity": 100})],
            }
        ).action_done()
        today = date.today()
        self.b01.action_capitalise(today)
        cap = self.b01.capitalisation_ids
        self.assertEqual(cap.amount, 1_000_000)
        self.assertEqual(self.b01.tbm_balance, 1_000_000)
        self.assertEqual(self.b01.tbm_capitalised_to, today)
        debit = cap.move_id.line_ids.filtered(lambda line: line.account_id == self.acc_tbm)
        self.assertEqual(debit.debit, 1_000_000)
        with self.assertRaises(UserError):
            self.b01.action_capitalise(today)  # same period twice
        category = self.env["athera.asset.category"].create(
            {
                "name": "Tanaman produktif",
                "athera_plantation": True,
                "fiscal_group": "g4",
                "months": 300,
                "account_asset_id": self.acc_asset.id,
                "account_depreciation_id": self.acc_dep.id,
                "account_expense_id": self.acc_dep_exp.id,
                "account_disposal_id": self.acc_dep_exp.id,
                "journal_id": cap.move_id.journal_id.id,
            }
        )
        wizard = self.env["athera.plantation.mature.wizard"].create({"block_id": self.b01.id, "date": today})
        self.assertEqual(wizard.category_id, category)
        wizard.action_apply()
        self.assertEqual(self.b01.state, "tm")
        asset = self.b01.asset_id
        self.assertEqual(asset.original_value, 1_000_000)
        self.assertEqual(asset.state, "running")
        self.assertEqual(asset.fiscal_group, "g4")
        self.assertEqual(asset.months, 25 * 12)
        self.assertEqual(self.b01.tbm_balance, 0)
        with self.assertRaises(UserError):
            self.b01.action_capitalise(today)


class TestAccess(PlantationCase):
    def test_mandor_own_sheets_no_prices(self):
        own = self._sheet([{"employee_id": self.w1.id, "block_id": self.a01.id, "kg": 1200}])
        other = self._sheet([{"employee_id": self.w2.id, "block_id": self.a01.id, "kg": 900}], mandor=self.mandor2)
        visible = self.env["athera.plantation.harvest"].with_user(self.mandor_user).search([])
        self.assertIn(own, visible)
        self.assertNotIn(other, visible)
        with self.assertRaises(AccessError):
            own.with_user(self.mandor_user).read(["total_pay"])
        with self.assertRaises(AccessError):
            self.env["athera.plantation.wage"].with_user(self.mandor_user).search([])
        with self.assertRaises(AccessError):
            self.env["athera.plantation.price"].with_user(self.mandor_user).search([])
        sheet = (
            self.env["athera.plantation.harvest"]
            .with_user(self.mandor_user)
            .create(
                {
                    "mandor_id": self.mandor.id,
                    "date": date(2026, 12, 2),
                    "line_ids": [Command.create({"employee_id": self.w1.id, "block_id": self.a01.id, "bunches": 10})],
                }
            )
        )
        self.assertEqual(sheet.total_kg, 200)

    def test_company_isolation(self):
        other = self.env["res.company"].create({"name": "Kebun Lain"})
        afd = self.env["athera.plantation.afdeling"].create({"code": "X", "name": "X", "company_id": other.id})
        block = self.env["athera.plantation.block"].create(
            {"code": "X01", "afdeling_id": afd.id, "crop_id": self.palm.id, "area": 5, "company_id": other.id}
        )
        self.assertEqual(block.analytic_account_id.company_id, other)
        self.assertNotIn(block, self.env["athera.plantation.block"].with_user(self.manager).search([]))

    def test_views_and_menus(self):
        for model, views in (
            ("athera.plantation.block", ("kanban", "list", "form", "pivot", "search")),
            ("athera.plantation.afdeling", ("list", "form")),
            ("athera.plantation.crop", ("list",)),
            ("athera.plantation.rate", ("list",)),
            ("athera.plantation.harvest", ("list", "form", "calendar", "search")),
            ("athera.plantation.harvest.line", ("list", "pivot", "graph", "search")),
            ("athera.plantation.wage", ("list", "pivot", "search")),
            ("athera.plantation.work", ("list", "form", "calendar", "search")),
            ("athera.plantation.ticket", ("list", "form", "pivot", "graph", "search")),
            ("athera.plantation.price", ("list", "form")),
            ("athera.plantation.advance", ("list", "form", "search")),
            ("athera.plantation.overview", ("kanban",)),
            ("athera.plantation.mature.wizard", ("form",)),
            ("purchase.order", ("form",)),
            ("sale.order", ("form",)),
            ("athera.asset.category", ("form",)),
        ):
            for view in views:
                self.env[model].with_user(self.manager).get_view(view_type=view)
        self.env["res.config.settings"].get_view(view_type="form")
        self.env["athera.plantation.harvest"].with_user(self.mandor_user).get_view(view_type="form")
        self.env["athera.plantation.ticket"].with_user(self.krani).get_view(view_type="form")
        Menu = self.env["ir.ui.menu"]
        visible = Menu.with_user(self.mandor_user)._visible_menu_ids()
        self.assertIn(self.env.ref("athera_plantation.menu_harvest").id, visible)
        self.assertNotIn(self.env.ref("athera_plantation.menu_ticket").id, visible)
        self.assertNotIn(self.env.ref("athera_plantation.menu_config").id, visible)
        visible = Menu.with_user(self.krani)._visible_menu_ids()
        self.assertIn(self.env.ref("athera_plantation.menu_ticket").id, visible)
        self.assertNotIn(self.env.ref("athera_plantation.menu_harvest").id, visible)

    def test_overview_figures(self):
        self._sheet([{"employee_id": self.w1.id, "block_id": self.a01.id, "kg": 1000}], day=date.today()).with_user(
            self.manager
        ).action_confirm()
        self.env["athera.plantation.overview"].with_user(self.manager).action_open()
        overview = self.env["athera.plantation.overview"].search([("company_id", "=", self.company.id)])
        figures = overview.overview_figures()[0]
        self.assertEqual(figures["kg_today"], 1000)
        self.assertEqual(figures["kg_month"], 1000)
        self.assertAlmostEqual(figures["ton_per_ha"], 1.0 / 45.0, places=2)
