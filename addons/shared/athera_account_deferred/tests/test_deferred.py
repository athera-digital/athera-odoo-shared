from datetime import date
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests import new_test_user, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.athera_account_deferred.models.deferral import schedule

VIEWS = ("list", "form", "pivot", "graph", "search")
TODAY = date(2026, 12, 19)


@tagged("post_install", "-at_install")
class TestAtheraDeferred(AccountTestInvoicingCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.env.user.write({"group_ids": [(4, cls.env.ref("athera_accounting.group_manager").id)]})
        account = cls.env["account.account"]
        cls.acc_def_revenue = account.create(
            {"code": "281900", "name": "Deferred Revenue Test", "account_type": "liability_current"}
        )
        cls.acc_def_expense = account.create(
            {"code": "112900", "name": "Prepaid Expense Test", "account_type": "asset_prepayments"}
        )
        cls.acc_revenue = cls.company_data["default_account_revenue"]
        cls.acc_expense = cls.company_data["default_account_expense"]
        cls.company.write(
            {
                "athera_deferred_revenue_account_id": cls.acc_def_revenue.id,
                "athera_deferred_expense_account_id": cls.acc_def_expense.id,
                "athera_deferred_journal_id": cls.company_data["default_journal_misc"].id,
                "athera_deferred_method": "month",
            }
        )
        cls.analytic_plan = cls.env["account.analytic.plan"].create({"name": "Deferral Plan"})
        cls.analytic = cls.env["account.analytic.account"].create({"name": "Branch A", "plan_id": cls.analytic_plan.id})
        cls.user = new_test_user(
            cls.env, "deferral_user", groups="athera_accounting.group_user", company_id=cls.company.id
        )
        cls.billing = new_test_user(
            cls.env, "deferral_billing", groups="account.group_account_invoice", company_id=cls.company.id
        )

    def setUp(self):
        super().setUp()
        patcher = patch.object(fields.Date, "context_today", lambda *a, **k: TODAY)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _invoice(
        self,
        move_type="out_invoice",
        day="2026-01-10",
        amount=1_200_000,
        start="2026-01-01",
        end="2026-12-31",
        post=True,
        **line,
    ):
        move = self.env["account.move"].create(
            {
                "move_type": move_type,
                "partner_id": self.partner_a.id,
                "invoice_date": day,
                "date": day,
                "invoice_line_ids": [
                    (
                        0,
                        0,
                        {
                            "name": "Annual subscription",
                            "quantity": 1,
                            "price_unit": amount,
                            "tax_ids": [(6, 0, [])],
                            "athera_deferred_start_date": start,
                            "athera_deferred_end_date": end,
                            **line,
                        },
                    )
                ],
            }
        )
        if post:
            move.action_post()
        return move

    def _balance(self, account, moves=None):
        domain = [("account_id", "=", account.id), ("parent_state", "=", "posted")]
        if moves is not None:
            domain.append(("move_id", "in", moves.ids))
        return sum(self.env["account.move.line"].search(domain).mapped("balance"))

    # ------------------------------------------------------------------
    def test_schedule_months(self):
        rows = schedule(date(2026, 1, 15), date(2026, 12, 14), 1_000_000, "month", round)
        self.assertEqual(len(rows), 12)
        self.assertEqual(rows[0], (date(2026, 1, 31), 83_333))
        self.assertEqual(rows[1][0], date(2026, 2, 28))
        self.assertEqual(sum(share for _d, share in rows), 1_000_000)
        self.assertEqual(rows[-1][1], 1_000_000 - 11 * 83_333)

    def test_schedule_days(self):
        rows = schedule(date(2026, 1, 15), date(2026, 3, 14), 590_000, "day", round)
        self.assertEqual(
            rows, [(date(2026, 1, 31), 170_000), (date(2026, 2, 28), 280_000), (date(2026, 3, 31), 140_000)]
        )

    def test_invoice_deferred_revenue(self):
        invoice = self._invoice(analytic_distribution={str(self.analytic.id): 100})
        deferral = invoice.athera_source_deferral_ids
        self.assertEqual(len(deferral), 1)
        self.assertEqual((deferral.kind, deferral.amount, deferral.state), ("revenue", 1_200_000, "running"))
        self.assertEqual(invoice.athera_deferral_count, 1)
        self.assertEqual(len(deferral.line_ids), 12)
        self.assertEqual(set(deferral.line_ids.mapped("amount")), {100_000})
        # deferral entry on the invoice date: revenue moved to the balance sheet
        initial = deferral.initial_move_id
        self.assertEqual(initial.date, date(2026, 1, 10))
        self.assertEqual(initial.athera_deferral_id, deferral)
        self.assertEqual(self._balance(self.acc_revenue, invoice | initial), 0)
        self.assertEqual(self._balance(self.acc_def_revenue, initial), -1_200_000)
        pnl_line = initial.line_ids.filtered(lambda line: line.account_id == self.acc_revenue)
        self.assertEqual(pnl_line.analytic_distribution, {str(self.analytic.id): 100})
        # recognition up to today (19 Dec): Jan..Nov
        deferral.with_user(self.user).action_recognize_due()
        self.assertEqual(len(deferral.line_ids.filtered("posted")), 11)
        self.assertEqual(deferral.recognized_amount, 1_100_000)
        self.assertEqual(deferral.remaining_amount, 100_000)
        moves = deferral.move_ids
        self.assertEqual(deferral.move_count, 12)
        self.assertEqual(self._balance(self.acc_revenue, invoice | moves), -1_100_000)
        self.assertEqual(self._balance(self.acc_def_revenue, moves), -100_000)
        self.assertEqual(deferral.state, "running")
        deferral.line_ids.filtered(lambda line: not line.posted).sudo()._post()
        self.assertEqual(deferral.state, "done")
        self.assertEqual(self._balance(self.acc_def_revenue, deferral.move_ids), 0)

    def test_credit_note_and_bill(self):
        refund = self._invoice("out_refund", amount=600_000, start="2026-01-01", end="2026-06-30")
        self.assertEqual(refund.athera_source_deferral_ids.amount, -600_000)
        self.assertEqual(self._balance(self.acc_def_revenue, refund.athera_source_deferral_ids.move_ids), 600_000)
        bill = self._invoice("in_invoice", amount=2_400_000, start="2026-07-01", end="2028-06-30")
        deferral = bill.athera_source_deferral_ids
        self.assertEqual((deferral.kind, deferral.amount, len(deferral.line_ids)), ("expense", 2_400_000, 24))
        self.assertEqual(self._balance(self.acc_def_expense, deferral.initial_move_id), 2_400_000)
        self.env["athera.deferral"]._cron_recognize_due()
        # July..November 2026 are due
        self.assertEqual(deferral.recognized_amount, 500_000)
        self.assertEqual(self._balance(self.acc_def_expense, deferral.move_ids), 1_900_000)

    def test_no_deferral_inside_invoice_month(self):
        invoice = self._invoice(start="2026-01-05", end="2026-01-25")
        self.assertFalse(invoice.athera_source_deferral_ids)

    def test_missing_settings_and_bad_account(self):
        with self.assertRaises(ValidationError):
            self._invoice(start="2026-01-01", end=False, post=False)
        with self.assertRaises(ValidationError):
            self._invoice(start="2026-03-01", end="2026-02-01", post=False)
        bad = self._invoice(post=False, account_id=self.acc_def_expense.id)
        with self.assertRaises(UserError):
            bad.action_post()
        self.company.athera_deferred_revenue_account_id = False
        invoice = self._invoice(post=False)
        with self.assertRaises(UserError):
            invoice.action_post()

    def test_reset_to_draft(self):
        invoice = self._invoice(day="2026-11-10", start="2026-11-01", end="2027-04-30")
        deferral = invoice.athera_source_deferral_ids
        initial = deferral.initial_move_id
        invoice.button_draft()
        self.assertEqual(deferral.state, "cancelled")
        self.assertFalse(deferral.line_ids)
        self.assertTrue(initial.reversal_move_ids)
        self.assertEqual(self._balance(self.acc_def_revenue, initial | initial.reversal_move_ids), 0)
        self.assertEqual(invoice.athera_deferral_count, 0)
        # posting again makes a new deferral
        invoice.action_post()
        new = invoice.athera_source_deferral_ids.filtered(lambda d: d.state == "running")
        self.assertEqual(len(new), 1)
        self.assertNotEqual(new, deferral)
        # refused once a month is recognised
        new.action_recognize_due()
        self.assertTrue(new.line_ids.filtered("posted"))
        with self.assertRaises(UserError):
            invoice.button_draft()
        with self.assertRaises(UserError):
            new.unlink()

    def test_recognize_needs_accounting_user(self):
        deferral = self._invoice().athera_source_deferral_ids
        with self.assertRaises(UserError):
            deferral.with_user(self.billing).action_recognize_due()

    def test_billing_user_posts_invoice(self):
        invoice = self._invoice(post=False)
        invoice.with_user(self.billing).action_post()
        self.assertEqual(invoice.sudo().athera_deferral_count, 1)

    def test_chart_template_fills_accounts(self):
        company = self.env["res.company"].create({"name": "Deferral ID Co", "country_id": self.env.ref("base.id").id})
        self.env["account.chart.template"].try_loading("id", company=company, install_demo=False)
        chart = self.env["account.chart.template"].with_company(company)
        self.assertEqual(company.athera_deferred_expense_account_id, chart.ref("l10n_id_11210040"))
        self.assertEqual(company.athera_deferred_revenue_account_id, chart.ref("l10n_id_28110030"))
        self.assertEqual(company.athera_deferred_journal_id.type, "general")

    def test_views_menus_overview(self):
        for model, views in [
            ("athera.deferral", (*VIEWS, "kanban")),
            ("athera.deferral.line", ("list", "pivot", "graph", "search")),
        ]:
            result = self.env[model].with_user(self.user).get_views([(False, v) for v in views])
            self.assertEqual(set(result["views"]), set(views), model)
        self.env["account.move"].with_user(self.user).get_views([(False, "form")])
        self.env["athera.accounting.overview"].with_user(self.user).get_views([(False, "kanban")])
        menus = self.env["ir.ui.menu"].with_user(self.user)._visible_menu_ids()
        for xmlid in ("menu_deferral_revenue", "menu_deferral_expense", "menu_deferral_line"):
            self.assertIn(self.env.ref(f"athera_account_deferred.{xmlid}").id, menus)
        for xmlid in ("action_deferral_revenue", "action_deferral_expense", "action_deferral_line"):
            action = self.env.ref(f"athera_account_deferred.{xmlid}")
            self.env[action.res_model].with_user(self.user).search([])
        self._invoice()
        self._invoice("in_invoice", amount=2_400_000, start="2026-07-01", end="2028-06-30")
        overviews = self.env["athera.accounting.overview"]
        overviews.action_open()
        overview = overviews.search([("company_id", "=", self.company.id)])
        self.assertEqual(overview.deferred_revenue, 1_200_000)
        self.assertEqual(overview.deferred_expense, 2_400_000)
        self.assertEqual(overview.deferral_due_count, 11 + 5)
        figures = overview.overview_figures()[0]
        self.assertEqual(figures["deferred_revenue"], 1_200_000)
        self.assertEqual(figures["due_count"], 16)
        self.assertEqual(overview.action_open_deferral_due()["res_model"], "athera.deferral.line")
