from datetime import date, datetime, timedelta

from freezegun import freeze_time

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, new_test_user

START = date(2026, 12, 1)


class ContractCase(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.tz = "Asia/Jakarta"
        cls.company = cls.env.company
        warehouse = cls.env["stock.warehouse"].search([("company_id", "=", cls.company.id)], limit=1)
        cls.stock = warehouse.lot_stock_id
        cls.deposit_account = cls.env["account.account"].create(
            {"code": "219960", "name": "Rental deposits", "account_type": "liability_current"}
        )
        cls.company.athera_rental_deposit_account_id = cls.deposit_account
        cls.manager = new_test_user(
            cls.env,
            "contract_manager",
            groups="athera_rental.group_manager,athera_sale_recurring.group_manager,account.group_account_invoice",
            tz="Asia/Jakarta",
        )
        cls.customer = cls.env["res.partner"].create({"name": "PT Korporat"})
        Plan = cls.env["athera.recurring.plan"]
        cls.year = Plan.create(
            {
                "name": "Kontrak 12 bulan",
                "interval": 1,
                "unit": "month",
                "min_periods": 12,
                "invoice_mode": "post",
                "renewal": "manual",
            }
        )
        cls.auto = Plan.create(
            {
                "name": "Kontrak 3 bulan otomatis",
                "interval": 1,
                "unit": "month",
                "min_periods": 3,
                "invoice_mode": "post",
                "renewal": "auto",
            }
        )
        cls.open = Plan.create({"name": "Bulanan terbuka", "interval": 1, "unit": "month", "invoice_mode": "post"})
        cls.car = cls.env["product.template"].create(
            {
                "name": "Innova",
                "type": "consu",
                "is_storable": True,
                "tracking": "serial",
                "athera_rent_ok": True,
                "athera_recurring": True,
                "athera_deposit": 5000000,
                "taxes_id": [Command.clear()],
                "athera_rental_price_ids": [Command.create({"duration": 1, "unit": "day", "price": 600000})],
                "athera_recurring_price_ids": [
                    Command.create({"plan_id": plan.id, "price": 9000000}) for plan in (cls.year, cls.auto, cls.open)
                ],
            }
        )
        cls.lots = cls.env["stock.lot"].create(
            [{"name": f"B 200{i} KR", "product_id": cls.car.product_variant_id.id} for i in (1, 2)]
        )
        for lot in cls.lots:
            cls.env["stock.quant"]._update_available_quantity(cls.car.product_variant_id, cls.stock, 1, lot_id=lot)

    def _contract(self, plan=None, lots=None, start=START, **values):
        return self.env["sale.order"].create(
            {
                "partner_id": self.customer.id,
                "athera_is_rental": True,
                "athera_plan_id": (plan or self.year).id,
                "athera_start_date": start,
                "order_line": [
                    Command.create(
                        {
                            "product_id": self.car.product_variant_id.id,
                            "athera_lot_ids": [Command.set((lots or self.lots[:1]).ids)],
                        }
                    )
                ],
                **values,
            }
        )

    def _rental(self, start, days=2, lots=None):
        return self.env["sale.order"].create(
            {
                "partner_id": self.customer.id,
                "athera_is_rental": True,
                "athera_pickup_date": start,
                "athera_return_date": start + timedelta(days=days),
                "order_line": [
                    Command.create(
                        {
                            "product_id": self.car.product_variant_id.id,
                            "athera_lot_ids": [Command.set((lots or self.lots[:1]).ids)],
                        }
                    )
                ],
            }
        )

    def _pickup(self, order, lots=None):
        action = order.action_athera_pickup()
        wizard = self.env["athera.rental.wizard"].browse(action["res_id"])
        wizard.done_at = order.athera_pickup_date
        if lots is not None:
            wizard.line_ids.lot_ids = lots
        wizard.action_validate()


class TestContract(ContractCase):
    @freeze_time("2026-12-01 02:00:00")
    def test_confirm_blocks_term_and_invoices_first_period_with_deposit(self):
        order = self._contract()
        self.assertTrue(order.athera_rental_contract)
        order.action_confirm()
        self.assertEqual(order.athera_pickup_date, datetime(2026, 12, 1, 1, 0), "08:00 WIB")
        self.assertEqual(order.athera_end_date, date(2027, 11, 30))
        self.assertEqual(order.athera_return_date, datetime(2027, 11, 30, 10, 0), "17:00 WIB")
        self.assertEqual(order.athera_duration_label, "Contract until 30/11/2027")
        line = order.order_line.filtered("athera_is_rental")
        self.assertEqual(line.price_unit, 9000000, "plan price, not the daily rental price")
        self.assertFalse(line.athera_price_breakdown)
        self.assertFalse(order.picking_ids, "no delivery")
        [invoice] = order.invoice_ids
        self.assertEqual(invoice.state, "posted")
        self.assertEqual(invoice.amount_total, 9000000 + 5000000, "first period + deposit")
        deposit = invoice.invoice_line_ids.filtered(lambda aml: aml.account_id == self.deposit_account)
        self.assertEqual(deposit.price_subtotal, 5000000)
        # The serial is blocked for the whole term, free after it.
        with self.assertRaises(UserError):
            self._rental(datetime(2027, 6, 1, 1, 0)).action_confirm()
        after = self._rental(datetime(2027, 12, 5, 1, 0))
        after.action_confirm()
        self.assertEqual(after.state, "sale")
        self.assertEqual(self._rental(datetime(2027, 6, 1), lots=self.lots[1]).order_line.athera_available_qty, 1)

    def test_non_recurring_rental_product_refused(self):
        self.car.athera_recurring = False
        with self.assertRaises(UserError):
            self._contract().action_confirm()

    def test_next_period_by_cron_and_deposit_once(self):
        with freeze_time("2026-12-01 02:00:00"):
            order = self._contract()
            order.action_confirm()
        with freeze_time("2027-01-01 02:00:00"):
            self.env["sale.order"]._cron_athera_recurring()
        self.assertEqual(len(order.invoice_ids), 2)
        second = order.invoice_ids.sorted("id")[-1]
        self.assertEqual(second.amount_total, 9000000, "no second deposit")

    def test_auto_renewal_extends_return(self):
        with freeze_time("2026-12-01 02:00:00"):
            order = self._contract(plan=self.auto)
            order.action_confirm()
        self.assertEqual(order.athera_end_date, date(2027, 2, 28))
        with freeze_time("2027-03-01 02:00:00"):
            self.env["sale.order"]._cron_athera_recurring()
        self.assertEqual(order.athera_end_date, date(2027, 5, 31))
        self.assertEqual(order.athera_return_date, datetime(2027, 5, 31, 10, 0))

    def test_manual_renewal_invoices_only_and_extends_origin(self):
        with freeze_time("2026-12-01 02:00:00"):
            order = self._contract()
            order.action_confirm()
            self._pickup(order)
        with freeze_time("2027-11-20 02:00:00"):
            renewal = self.env["sale.order"].browse(order.action_athera_renew()["res_id"])
            self.assertFalse(renewal.athera_is_rental)
            self.assertEqual(renewal.order_line.price_unit, 9000000)
            renewal.action_confirm()
        self.assertFalse(renewal.picking_ids, "the unit stays out on the original order")
        self.assertEqual(order.athera_return_date, datetime(2028, 11, 30, 10, 0))
        self.assertEqual(order.athera_rental_status, "picked")
        with self.assertRaises(UserError):
            self._rental(datetime(2028, 3, 1, 1, 0)).action_confirm()

    def test_early_close_frees_unit_and_open_ended(self):
        with freeze_time("2026-12-01 02:00:00"):
            order = self._contract(plan=self.open)
            order.action_confirm()
            self.assertEqual(order.athera_return_date.date(), date(2099, 12, 31))
            self.assertEqual(order.athera_duration_label, "Open-ended contract")
            reason = self.env.ref("athera_sale_recurring.close_reason_ended")
            order.with_user(self.manager)._athera_close(date(2027, 2, 15), reason)
        self.assertEqual(order.athera_return_date, datetime(2027, 2, 15, 10, 0))
        self.assertEqual(self._rental(datetime(2027, 3, 1, 1, 0)).order_line.athera_available_qty, 2)

    @freeze_time("2026-12-01 02:00:00")
    def test_swap_unit_and_final_return(self):
        order = self._contract()
        order.action_confirm()
        self._pickup(order)
        action = order.action_athera_swap_unit()
        wizard = (
            self.env["athera.rental.swap.wizard"]
            .with_context(action["context"])
            .create({"old_lot_id": self.lots[0].id, "new_lot_id": self.lots[0].id})
        )
        with self.assertRaises(UserError):
            wizard.action_swap()
        wizard.new_lot_id = self.lots[1]
        wizard.reason = "Servis berkala"
        wizard.action_swap()
        line = order.order_line.filtered("athera_is_rental")
        self.assertEqual(line.athera_picked_lot_ids, self.lots[1])
        rented, _damaged = self.company._athera_rental_locations()
        quant = self.env["stock.quant"].search([("lot_id", "=", self.lots[0].id), ("quantity", ">", 0)])
        self.assertEqual(quant.location_id, self.stock)
        self.assertEqual(order.athera_rental_status, "picked")
        with self.assertRaises(UserError, msg="the replacement is out now"):
            self._rental(datetime(2027, 3, 1, 1, 0), lots=self.lots[1]).action_confirm()
        self._rental(datetime(2027, 3, 1, 1, 0), lots=self.lots[0]).action_confirm()
        # Final return refunds the deposit.
        action = order.action_athera_return()
        wizard = self.env["athera.rental.wizard"].browse(action["res_id"])
        wizard.done_at = order.athera_return_date
        wizard.action_validate()
        self.assertEqual(order.athera_rental_status, "returned")
        self.assertEqual(order.athera_deposit_refund_id.amount_total, 5000000)

    def test_views(self):
        for model, views in (("sale.order", ("form", "search")), ("athera.rental.swap.wizard", ("form",))):
            for view in views:
                self.env[model].with_user(self.manager).get_view(view_type=view)
