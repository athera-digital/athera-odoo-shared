from datetime import date

from freezegun import freeze_time

from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests import HttpCase, TransactionCase, new_test_user, tagged


class RecurringCase(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.tax = cls.env["account.tax"].create(
            {"name": "PPN 11% test", "amount": 11, "type_tax_use": "sale", "company_id": cls.company.id}
        )
        cls.user = new_test_user(
            cls.env, "rec_user", groups="athera_sale_recurring.group_user,account.group_account_invoice"
        )
        cls.manager = new_test_user(cls.env, "rec_manager", groups="athera_sale_recurring.group_manager")
        cls.customer = cls.env["res.partner"].create({"name": "PT Pelanggan", "email": "pelanggan@example.com"})
        cls.monthly = cls.env["athera.recurring.plan"].create(
            {"name": "Monthly test", "interval": 1, "unit": "month", "invoice_mode": "post"}
        )
        cls.yearly = cls.env["athera.recurring.plan"].create(
            {"name": "Yearly test", "interval": 1, "unit": "year", "invoice_mode": "post"}
        )
        cls.service = cls.env["product.template"].create(
            {
                "name": "Maintenance",
                "type": "service",
                "list_price": 200000,
                "athera_recurring": True,
                "taxes_id": [Command.set(cls.tax.ids)],
                "athera_recurring_price_ids": [
                    Command.create({"plan_id": cls.monthly.id, "price": 150000}),
                    Command.create({"plan_id": cls.yearly.id, "price": 1200000}),
                ],
            }
        )
        cls.service_nop = cls.env["product.template"].create(
            {"name": "Backup", "type": "service", "list_price": 50000, "athera_recurring": True}
        )
        cls.setup_fee = cls.env["product.template"].create(
            {"name": "Setup fee", "type": "service", "list_price": 500000}
        )

    def _order(self, plan=None, lines=None, **values):
        lines = lines or [(self.service, 1)]
        return self.env["sale.order"].create(
            {
                "partner_id": self.customer.id,
                "athera_plan_id": (plan or self.monthly).id,
                "order_line": [
                    Command.create({"product_id": product.product_variant_id.id, "product_uom_qty": qty})
                    for product, qty in lines
                ],
                **values,
            }
        )

    def _invoices(self, order):
        return self.env["account.move"].search(
            [("athera_subscription_id", "=", order.id), ("move_type", "=", "out_invoice")], order="invoice_date, id"
        )

    def _period_lines(self, order):
        return self.env["account.move.line"].search(
            [("athera_subscription_id", "=", order.id), ("athera_period_start", "!=", False)],
            order="athera_period_start",
        )


class TestRecurring(RecurringCase):
    def test_plan_period_math(self):
        plan = self.monthly
        anchor = date(2026, 1, 31)
        self.assertEqual(plan._period_start(anchor, 1), date(2026, 2, 28))
        self.assertEqual(plan._period_start(anchor, 2), date(2026, 3, 31))
        self.assertEqual(plan._period_start(date(2028, 1, 31), 1), date(2028, 2, 29))
        weekly = plan.copy({"unit": "week", "interval": 2})
        self.assertEqual(weekly._period_start(date(2026, 12, 1), 1), date(2026, 12, 15))
        self.assertEqual(self.yearly._period_start(date(2028, 2, 29), 1), date(2029, 2, 28))
        self.assertAlmostEqual(weekly._months_per_period(), 24 / 52)

    @freeze_time("2026-03-10")
    def test_confirm_prices_mrr_and_first_invoice(self):
        order = self._order(lines=[(self.service, 1), (self.setup_fee, 1)])
        self.assertEqual(order.athera_state, "draft")
        self.assertEqual(order.order_line[0].price_unit, 150000, "plan price beats the sales price")
        self.assertEqual(order.order_line[1].price_unit, 500000)
        order.action_confirm()
        self.assertEqual(order.athera_state, "in_progress")
        self.assertEqual(order.athera_start_date, date(2026, 3, 10))
        self.assertEqual(order.athera_mrr, 150000)
        self.assertEqual(order.athera_arr, 1800000)
        [invoice] = self._invoices(order)
        self.assertEqual(invoice.state, "posted")
        self.assertEqual(invoice.invoice_date, date(2026, 3, 10))
        recurring = invoice.invoice_line_ids.filtered("athera_period_start")
        self.assertEqual(recurring.athera_period_end, date(2026, 4, 9))
        self.assertTrue(recurring.name.startswith("Maintenance"), recurring.name)
        self.assertIn("10/03/2026", recurring.name)
        self.assertIn("09/04/2026", recurring.name)
        self.assertIn(
            self.setup_fee.product_variant_id, invoice.invoice_line_ids.product_id, "one-off on first invoice"
        )
        self.assertEqual(recurring.tax_ids, self.tax, "PPN from the product taxes")
        self.assertEqual(order.athera_next_invoice_date, date(2026, 4, 10))
        self.assertEqual(order.order_line.filtered("athera_is_recurring").qty_to_invoice, 0)

    @freeze_time("2026-03-10")
    def test_mrr_mixed_plans_and_discount(self):
        order = self._order(lines=[(self.service, 1), (self.service_nop, 2)])
        order.order_line.filtered(lambda line: line.product_id == self.service_nop.product_variant_id).discount = 10
        # 150,000 + 2 × 50,000 × 90 % = 240,000 per month
        self.assertEqual(order.athera_mrr, 240000)
        yearly = self._order(plan=self.yearly)
        self.assertEqual(yearly.order_line.price_unit, 1200000)
        self.assertEqual(yearly.athera_mrr, 100000)

    def test_cron_period_invoices_no_double_and_catch_up(self):
        with freeze_time("2026-01-31"):
            order = self._order()
            order.action_confirm()
        with freeze_time("2026-02-27"):
            self.env["sale.order"]._cron_athera_recurring()
            self.assertEqual(len(self._invoices(order)), 1)
        with freeze_time("2026-02-28"):
            self.env["sale.order"]._cron_athera_recurring()
            self.env["sale.order"]._cron_athera_recurring()
            self.assertEqual(len(self._invoices(order)), 2, "cron twice the same day: one invoice")
            self.assertEqual(self._period_lines(order)[-1].athera_period_end, date(2026, 3, 30))
        with freeze_time("2026-05-01"):
            self.env["sale.order"]._cron_athera_recurring()
        starts = self._period_lines(order).mapped("athera_period_start")
        self.assertEqual(starts, [date(2026, 1, 31), date(2026, 2, 28), date(2026, 3, 31), date(2026, 4, 30)])
        self.assertEqual(order.athera_next_invoice_date, date(2026, 5, 31))

    def test_postpaid_invoice_on_last_day(self):
        self.monthly.invoice_timing = "postpaid"
        with freeze_time("2026-03-01"):
            order = self._order(lines=[(self.service, 1), (self.setup_fee, 1)])
            order.action_confirm()
            self.assertFalse(self._invoices(order))
            self.assertEqual(order.athera_next_invoice_date, date(2026, 3, 31))
        with freeze_time("2026-03-31"):
            order._athera_invoice_due()
        [invoice] = self._invoices(order)
        self.assertEqual(invoice.invoice_date, date(2026, 3, 31))
        self.assertEqual(self._period_lines(order).athera_period_start, date(2026, 3, 1))

    @freeze_time("2026-03-10")
    def test_invoice_modes(self):
        self.monthly.invoice_mode = "draft"
        draft = self._order()
        draft.action_confirm()
        self.assertEqual(self._invoices(draft).state, "draft")
        self.monthly.invoice_mode = "send"
        sent = self._order()
        sent.action_confirm()
        invoice = self._invoices(sent)
        self.assertEqual(invoice.state, "posted")
        self.assertTrue(invoice.is_move_sent)

    def test_pause_resume(self):
        with freeze_time("2026-01-01"):
            order = self._order()
            order.action_confirm()
            order.action_athera_pause()
            self.assertEqual(order.athera_state, "paused")
        with freeze_time("2026-03-15"):
            self.env["sale.order"]._cron_athera_recurring()
            self.assertEqual(len(self._invoices(order)), 1, "no invoice while paused")
            order.action_athera_resume()
        self.assertEqual(order.athera_state, "in_progress")
        lines = self._period_lines(order)
        self.assertEqual(lines.mapped("athera_period_start"), [date(2026, 1, 1), date(2026, 3, 15)])
        self.assertEqual(order.athera_log_ids.filtered(lambda log: log.event == "pause").mrr_change, 0)

    def test_close_now_and_at_period_end(self):
        reason = self.env.ref("athera_sale_recurring.close_reason_price")
        with freeze_time("2026-03-10"):
            order = self._order()
            order.action_confirm()
            wizard = self.env["athera.recurring.close.wizard"].create(
                {"order_id": order.id, "reason_id": reason.id, "when": "period_end", "note": "Budget"}
            )
            self.assertEqual(wizard.close_date, date(2026, 4, 9))
            wizard.action_close()
            self.assertEqual(order.athera_state, "in_progress")
            now = self._order()
            now.action_confirm()
            self.env["athera.recurring.close.wizard"].create(
                {"order_id": now.id, "reason_id": reason.id, "when": "today"}
            ).action_close()
            self.assertEqual(now.athera_state, "closed")
            self.assertEqual(now.athera_log_ids.sorted("id")[-1].event, "churn")
            self.assertEqual(now.athera_log_ids.sorted("id")[-1].mrr_after, 0)
        with freeze_time("2026-04-10"):
            self.env["sale.order"]._cron_athera_recurring()
        self.assertEqual(order.athera_state, "closed")
        self.assertEqual(order.athera_close_reason_id, reason)
        self.assertEqual(len(self._invoices(order)), 1, "no invoice after the close date")
        self.assertEqual(len(self._invoices(now)), 1)

    @freeze_time("2026-03-10")
    def test_minimum_term_close_rights(self):
        self.monthly.min_periods = 12
        order = self._order()
        order.action_confirm()
        self.assertEqual(order.athera_end_date, date(2027, 3, 9))
        reason = self.env.ref("athera_sale_recurring.close_reason_other")
        with self.assertRaises(UserError):
            order.with_user(self.user)._athera_close(date(2026, 3, 10), reason)
        order.with_user(self.manager)._athera_close(date(2026, 3, 10), reason)
        self.assertEqual(order.athera_state, "closed")

    def test_auto_close_unpaid(self):
        self.monthly.auto_close_days = 10
        with freeze_time("2026-03-01"):
            order = self._order()
            order.action_confirm()
        with freeze_time("2026-03-11"):
            self.env["sale.order"]._cron_athera_recurring()
            self.assertEqual(order.athera_state, "in_progress")
            self.assertTrue(order.athera_has_unpaid)
            self.assertIn(order, self.env["sale.order"].search([("athera_has_unpaid", "=", True)]))
        with freeze_time("2026-03-12"):
            self.env["sale.order"]._cron_athera_recurring()
        self.assertEqual(order.athera_state, "closed")
        self.assertEqual(order.athera_close_reason_id, self.env.ref("athera_sale_recurring.close_reason_unpaid"))

    def test_automatic_renewal(self):
        self.monthly.min_periods = 3
        with freeze_time("2026-01-01"):
            order = self._order()
            order.action_confirm()
        self.assertEqual(order.athera_end_date, date(2026, 3, 31))
        with freeze_time("2026-04-01"):
            self.env["sale.order"]._cron_athera_recurring()
        self.assertEqual(order.athera_state, "in_progress")
        self.assertEqual(order.athera_end_date, date(2026, 6, 30))
        self.assertEqual(len(self._invoices(order)), 4)

    def test_manual_renewal(self):
        self.monthly.write({"min_periods": 3, "renewal": "manual", "renewal_notice_days": 14})
        with freeze_time("2026-01-01"):
            order = self._order()
            order.action_confirm()
        with freeze_time("2026-03-16"):
            self.env["sale.order"]._cron_athera_recurring()
            self.assertFalse(order.athera_change_order_ids)
        with freeze_time("2026-03-17"):
            self.env["sale.order"]._cron_athera_recurring()
            renewal = order.athera_change_order_ids
            self.assertEqual(renewal.athera_change_type, "renewal")
            self.assertEqual(renewal.athera_start_date, date(2026, 4, 1))
            self.assertEqual(renewal.athera_state, "draft")
            renewal.action_confirm()
            self.assertTrue(order.athera_renewed)
            self.assertFalse(self._invoices(renewal), "renewal starts later")
        with freeze_time("2026-04-01"):
            self.env["sale.order"]._cron_athera_recurring()
        self.assertEqual(order.athera_state, "closed")
        self.assertEqual(order.athera_close_reason_id, self.env.ref("athera_sale_recurring.close_reason_renewed"))
        self.assertEqual(self._period_lines(renewal).athera_period_start, date(2026, 4, 1))
        self.assertEqual(order.athera_log_ids.sorted("id")[-1].event, "renewal")

    def test_manual_renewal_not_confirmed_ends(self):
        self.monthly.write({"min_periods": 1, "renewal": "manual"})
        with freeze_time("2026-01-01"):
            order = self._order()
            order.action_confirm()
        with freeze_time("2026-02-01"):
            self.env["sale.order"]._cron_athera_recurring()
        self.assertEqual(order.athera_state, "closed")
        self.assertEqual(order.athera_close_reason_id, self.env.ref("athera_sale_recurring.close_reason_ended"))

    def test_upsell_prorated_and_downsell(self):
        with freeze_time("2026-04-01"):
            order = self._order()
            order.action_confirm()
        with freeze_time("2026-04-16"):
            change = self.env["sale.order"].browse(order.action_athera_change()["res_id"])
            self.assertEqual(change.athera_change_type, "change")
            self.assertFalse(change.athera_is_subscription)
            change.order_line.product_uom_qty = 3
            change.action_confirm()
        self.assertEqual(order.order_line.filtered("athera_is_recurring").product_uom_qty, 3)
        self.assertEqual(order.athera_mrr, 450000)
        self.assertEqual(order.athera_log_ids.sorted("id")[-1].event, "expansion")
        self.assertEqual(order.athera_log_ids.sorted("id")[-1].mrr_change, 300000)
        invoices = self._invoices(order)
        self.assertEqual(len(invoices), 2)
        prorated = invoices[-1].invoice_line_ids
        # 15 of 30 days left (16–30 April), 2 more units at 150,000
        self.assertEqual(prorated.quantity, 2)
        self.assertAlmostEqual(prorated.price_unit, 75000)
        self.assertFalse(self._invoices(change), "change orders are not invoiced themselves")
        with freeze_time("2026-04-20"):
            down = self.env["sale.order"].browse(order.action_athera_change()["res_id"])
            down.order_line.product_uom_qty = 1
            down.action_confirm()
        self.assertEqual(order.athera_mrr, 150000)
        self.assertEqual(order.athera_log_ids.sorted("id")[-1].event, "contraction")
        self.assertEqual(len(self._invoices(order)), 2, "no credit note on downsell")
        self.assertEqual(order.athera_change_count, 2)

    def test_mrr_month_report_and_churn(self):
        reason = self.env.ref("athera_sale_recurring.close_reason_price")
        with freeze_time("2026-01-05"):
            first = self._order()
            first.action_confirm()
            second = self._order(lines=[(self.service, 2)])
            second.action_confirm()
        with freeze_time("2026-02-10"):
            second._athera_close(date(2026, 2, 10), reason)
        self.env.flush_all()
        # The SQL views run up to the database's CURRENT_DATE, which freezegun does not move.
        self.env.cr.execute("SELECT date_trunc('month', CURRENT_DATE)::date")
        [[db_month]] = self.env.cr.fetchall()
        active_months = (db_month.year - 2026) * 12 + db_month.month
        with freeze_time("2026-03-01"):
            months = self.env["athera.recurring.month"].search(
                [("company_id", "=", self.company.id), ("month", ">=", "2026-01-01")], order="month"
            )
            jan, feb, mar = months[:3]
            self.assertEqual(jan.new_mrr, 450000)
            self.assertEqual(jan.closing_mrr, 450000)
            self.assertEqual(feb.opening_mrr, 450000)
            self.assertEqual(feb.churn_mrr, -300000)
            self.assertAlmostEqual(feb.churn_rate, 100.0 * 300000 / 450000)
            self.assertEqual(mar.closing_mrr, 150000)
            logs = self.env["athera.recurring.log"].search([("order_id", "in", (first | second).ids)])
            self.assertEqual(sum(logs.mapped("mrr_change")), mar.closing_mrr)
            cohort = self.env["athera.recurring.cohort"].search([("order_id", "in", (first | second).ids)])
            self.assertEqual(len(cohort.filtered(lambda c: c.order_id == first)), active_months)
            self.assertEqual(len(cohort.filtered(lambda c: c.order_id == second)), 2)
            self.env["athera.recurring.overview"].action_open()
            overview = self.env["athera.recurring.overview"].search([("company_id", "=", self.company.id)])
            [figures] = overview.overview_figures()
            self.assertEqual(figures["active_count"], 1)
            self.assertEqual(figures["mrr"], 150000)
            self.assertEqual(figures["arr"], 1800000)
            self.assertAlmostEqual(figures["churn_rate_last_month"], 100.0 * 300000 / 450000)

    def test_recurring_goods_need_ordered_policy(self):
        with self.assertRaises(ValidationError):
            self.env["product.template"].create(
                {"name": "Water gallon", "type": "consu", "athera_recurring": True, "invoice_policy": "delivery"}
            )

    @freeze_time("2026-03-10")
    def test_partner_button_and_renewal_filter(self):
        self.monthly.min_periods = 1
        order = self._order()
        order.action_confirm()
        self.assertEqual(self.customer.athera_subscription_count, 1)
        self.assertEqual(self.customer.athera_subscription_mrr, 150000)
        self.assertIn(order, self.env["sale.order"].search([("athera_renewal_soon", "=", True)]))

    def test_company_isolation(self):
        other = self.env["res.company"].create({"name": "Other Co"})
        plan = self.env["athera.recurring.plan"].create({"name": "Other plan", "company_id": other.id})
        user = new_test_user(self.env, "rec_user_main", groups="athera_sale_recurring.group_manager")
        self.assertNotIn(plan, self.env["athera.recurring.plan"].with_user(user).search([]))
        self.assertIn(self.monthly, self.env["athera.recurring.plan"].with_user(user).search([]))

    def test_views_and_menus_as_user(self):
        for model, views in (
            ("sale.order", ("list", "form", "kanban", "pivot", "graph", "search")),
            ("athera.recurring.plan", ("list", "form", "search")),
            ("athera.recurring.close.reason", ("list", "search")),
            ("athera.recurring.log", ("list", "pivot", "graph", "search")),
            ("athera.recurring.month", ("list", "graph", "search")),
            ("athera.recurring.cohort", ("pivot", "search")),
            ("athera.recurring.overview", ("kanban",)),
            ("athera.recurring.close.wizard", ("form",)),
            ("product.template", ("form", "search")),
            ("res.partner", ("form",)),
            ("account.move", ("form",)),
        ):
            for view in views:
                self.env[model].with_user(self.manager).get_view(view_type=view)
        self.env["sale.order"].with_user(self.user).search([("athera_is_subscription", "=", True)])
        self.env["athera.recurring.plan"].with_user(self.user).search([])
        visible = self.env["ir.ui.menu"].with_user(self.user)._visible_menu_ids()
        self.assertIn(self.env.ref("athera_sale_recurring.menu_root").id, visible)
        self.assertNotIn(self.env.ref("athera_sale_recurring.menu_config").id, visible)
        manager_visible = self.env["ir.ui.menu"].with_user(self.manager)._visible_menu_ids()
        self.assertIn(self.env.ref("athera_sale_recurring.menu_cohort").id, manager_visible)


@tagged("post_install", "-at_install")
class TestRecurringPortal(HttpCase):
    def test_portal_close(self):
        plan = self.env["athera.recurring.plan"].create(
            {"name": "Portal plan", "portal_closable": True, "invoice_mode": "draft"}
        )
        product = self.env["product.template"].create(
            {"name": "Membership", "type": "service", "list_price": 100000, "athera_recurring": True}
        )
        user = new_test_user(self.env, "rec_portal", groups="base.group_portal", password="rec_portal_pw")
        other = self.env["res.partner"].create({"name": "Someone else"})
        orders = self.env["sale.order"].create(
            [
                {
                    "partner_id": partner.id,
                    "athera_plan_id": plan.id,
                    "order_line": [Command.create({"product_id": product.product_variant_id.id})],
                }
                for partner in (user.partner_id, other)
            ]
        )
        orders.action_confirm()
        mine, theirs = orders
        self.authenticate("rec_portal", "rec_portal_pw")
        page = self.url_open(f"/my/orders/{mine.id}")
        self.assertEqual(page.status_code, 200)
        self.assertIn("athera_subscription", page.text)
        self.assertIn("Close Subscription", page.text)
        reason = self.env.ref("athera_sale_recurring.close_reason_unused")
        hidden = self.env.ref("athera_sale_recurring.close_reason_unpaid")
        self.url_open(
            f"/my/orders/{theirs.id}/athera_close", data={"reason_id": reason.id, "csrf_token": self.csrf_token()}
        )
        self.assertFalse(theirs.athera_close_date, "cannot close someone else's subscription")
        self.url_open(
            f"/my/orders/{mine.id}/athera_close", data={"reason_id": hidden.id, "csrf_token": self.csrf_token()}
        )
        self.assertFalse(mine.athera_close_date, "reasons hidden from the portal are refused")
        self.url_open(
            f"/my/orders/{mine.id}/athera_close", data={"reason_id": reason.id, "csrf_token": self.csrf_token()}
        )
        self.assertEqual(mine.athera_close_reason_id, reason)
        self.assertEqual(mine.athera_close_date, mine._athera_current_period(mine.athera_start_date)[1])
        plan.portal_closable = False
        third = orders[0].copy({"athera_plan_id": plan.id})
        third.action_confirm()
        self.url_open(
            f"/my/orders/{third.id}/athera_close", data={"reason_id": reason.id, "csrf_token": self.csrf_token()}
        )
        self.assertFalse(third.athera_close_date, "refused when the plan does not allow it")


class TestRecurringDeferred(RecurringCase):
    def test_yearly_prepaid_invoice_is_deferred_when_configured(self):
        if "athera_deferred_start_date" not in self.env["account.move.line"]._fields:
            self.skipTest("athera_account_deferred is not installed")
        account = self.env["account.account"].create(
            {"code": "281950", "name": "Deferred Revenue Recurring", "account_type": "liability_current"}
        )
        journal = self.env["account.journal"].create({"name": "Deferrals R", "code": "DEFR", "type": "general"})
        self.company.write({"athera_deferred_revenue_account_id": account.id, "athera_deferred_journal_id": journal.id})
        with freeze_time("2026-03-10"):
            order = self._order(plan=self.yearly)
            order.action_confirm()
        line = self._period_lines(order)
        self.assertEqual(line.athera_deferred_start_date, date(2026, 3, 10))
        self.assertEqual(line.athera_deferred_end_date, date(2027, 3, 9))
        self.assertEqual(line.move_id.athera_deferral_count, 1)
