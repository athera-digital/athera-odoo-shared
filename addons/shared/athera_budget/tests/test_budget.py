from datetime import date
from unittest.mock import patch

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import new_test_user, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon

VIEWS = ("list", "form", "pivot", "graph", "search")
TODAY = date(2026, 6, 15)


@tagged("post_install", "-at_install")
class TestAtheraBudget(AccountTestInvoicingCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.company.fiscalyear_last_month = "12"
        cls.env.user.write({"group_ids": [(4, cls.env.ref("athera_budget.group_manager").id)]})
        account = cls.env["account.account"]
        cls.acc_exp = account.create({"code": "611900", "name": "Office Expense Test", "account_type": "expense"})
        cls.acc_exp2 = account.create({"code": "612900", "name": "Travel Expense Test", "account_type": "expense"})
        cls.acc_rev = account.create({"code": "411900", "name": "Service Revenue Test", "account_type": "income"})
        cls.acc_bank = cls.company_data["default_journal_bank"].default_account_id
        plan = cls.env["account.analytic.plan"].create({"name": "Department Test"})
        cls.aa1 = cls.env["account.analytic.account"].create({"name": "Sales Dept", "plan_id": plan.id})
        cls.aa2 = cls.env["account.analytic.account"].create({"name": "Ops Dept", "plan_id": plan.id})
        cls.user = new_test_user(cls.env, "budget_user", groups="athera_budget.group_user", company_id=cls.company.id)
        cls.manager = new_test_user(
            cls.env, "budget_manager", groups="athera_budget.group_manager", company_id=cls.company.id
        )

    def setUp(self):
        super().setUp()
        patcher = patch.object(fields.Date, "context_today", lambda *a, **k: TODAY)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _entry(self, day, account, amount, distribution=None, post=True):
        """Expense: debit `account`; revenue account: credit it. Counterpart = bank."""
        debit = account.internal_group != "income"
        move = self.env["account.move"].create(
            {
                "move_type": "entry",
                "date": day,
                "journal_id": self.company_data["default_journal_misc"].id,
                "line_ids": [
                    Command.create(
                        {
                            "account_id": account.id,
                            "debit": amount if debit else 0.0,
                            "credit": 0.0 if debit else amount,
                            "analytic_distribution": distribution,
                        }
                    ),
                    Command.create(
                        {
                            "account_id": self.acc_bank.id,
                            "debit": 0.0 if debit else amount,
                            "credit": amount if debit else 0.0,
                        }
                    ),
                ],
            }
        )
        if post:
            move.action_post()
        return move

    def _budget(self, lines, approve=True):
        budget = self.env["athera.budget"].create(
            {
                "name": "Budget 2026",
                "line_ids": [Command.create(vals) for vals in lines],
            }
        )
        if approve:
            budget.action_approve()
        return budget

    def test_defaults_fiscal_year(self):
        budget = self.env["athera.budget"].create({"name": "B"})
        self.assertEqual((budget.date_from, budget.date_to), (date(2026, 1, 1), date(2026, 12, 31)))
        line = self.env["athera.budget.line"].create({"budget_id": budget.id, "account_id": self.acc_rev.id})
        self.assertEqual((line.date_from, line.date_to), (budget.date_from, budget.date_to))
        self.assertEqual(line.line_type, "revenue")

    def test_account_actual(self):
        self._entry("2026-06-03", self.acc_exp, 300)
        self._entry("2026-06-20", self.acc_exp, 200)
        self._entry("2026-06-21", self.acc_exp, 999, post=False)
        self._entry("2026-07-01", self.acc_exp, 50)
        self._entry("2026-06-05", self.acc_exp2, 70)
        budget = self._budget(
            [
                {
                    "account_id": self.acc_exp.id,
                    "date_from": "2026-06-01",
                    "date_to": "2026-06-30",
                    "planned_amount": 1000,
                }
            ]
        )
        line = budget.line_ids
        self.assertEqual(line.line_type, "expense")
        self.assertEqual(line.actual_amount, 500)
        self.assertEqual(line.variance, 500)
        self.assertEqual(line.achievement, 50)
        self.assertFalse(line.overspent)
        self.assertEqual(budget.actual_amount, 500)
        action = line.action_open_actual()
        self.assertEqual(action["res_model"], "account.move.line")
        self.assertEqual(sum(self.env["account.move.line"].search(action["domain"]).mapped("balance")), 500)

    def test_revenue_sign_and_overspent(self):
        self._entry("2026-05-10", self.acc_rev, 400)
        self._entry("2026-06-10", self.acc_rev, 900)
        budget = self._budget(
            [
                {
                    "account_id": self.acc_rev.id,
                    "date_from": "2026-05-01",
                    "date_to": "2026-05-31",
                    "planned_amount": 1000,
                },
                {
                    "account_id": self.acc_rev.id,
                    "date_from": "2026-06-01",
                    "date_to": "2026-06-30",
                    "planned_amount": 1000,
                },
            ]
        )
        may, june = budget.line_ids.sorted("date_from")
        self.assertEqual((may.actual_amount, june.actual_amount), (400, 900))
        self.assertTrue(may.overspent, "revenue below plan after the period ended")
        self.assertFalse(june.overspent, "period not ended yet")

    def test_analytic_actual(self):
        self._entry("2026-06-10", self.acc_exp, 1000, {str(self.aa1.id): 60, str(self.aa2.id): 40})
        self._entry("2026-06-11", self.acc_exp2, 500, {str(self.aa1.id): 100})
        june = {"date_from": "2026-06-01", "date_to": "2026-06-30", "planned_amount": 2000}
        budget = self._budget(
            [
                {**june, "analytic_account_id": self.aa1.id},
                {**june, "analytic_account_id": self.aa1.id, "account_id": self.acc_exp.id},
                {**june, "analytic_account_id": self.aa2.id},
                {**june, "analytic_account_id": self.aa2.id, "account_id": self.acc_exp2.id},
            ]
        )
        lines = budget.line_ids.sorted("id")
        self.assertEqual(lines.mapped("actual_amount"), [1100, 600, 400, 0])
        action = lines[1].action_open_actual()
        self.assertEqual(action["res_model"], "account.analytic.line")
        self.assertEqual(-sum(self.env["account.analytic.line"].search(action["domain"]).mapped("amount")), 600)
        self.assertEqual(self.aa1.athera_budget_line_count, 2)
        self.assertEqual(
            self.aa1.action_open_athera_budget_lines()["domain"], [("analytic_account_id", "=", self.aa1.id)]
        )

    def test_theoretical(self):
        budget = self._budget(
            [
                {
                    "account_id": self.acc_exp.id,
                    "date_from": "2026-05-01",
                    "date_to": "2026-05-31",
                    "planned_amount": 3000,
                },
                {
                    "account_id": self.acc_exp.id,
                    "date_from": "2026-06-01",
                    "date_to": "2026-06-30",
                    "planned_amount": 3000,
                },
                {
                    "account_id": self.acc_exp.id,
                    "date_from": "2026-07-01",
                    "date_to": "2026-07-31",
                    "planned_amount": 3000,
                },
            ]
        )
        self.assertEqual(budget.line_ids.sorted("date_from").mapped("theoretical_amount"), [3000, 1500, 0])

    def test_generate_monthly(self):
        budget = self._budget([], approve=False)
        wizard = self.env["athera.budget.generate"].create(
            {"budget_id": budget.id, "account_ids": [Command.set(self.acc_exp.ids)], "amount": 1000}
        )
        wizard.action_generate()
        lines = budget.line_ids.sorted("date_from")
        self.assertEqual(len(lines), 12)
        self.assertAlmostEqual(sum(lines.mapped("planned_amount")), 1000, places=2)
        self.assertAlmostEqual(lines[0].planned_amount, 83.33, places=2)
        self.assertAlmostEqual(lines[-1].planned_amount, 83.37, places=2)
        self.assertEqual((lines[1].date_from, lines[1].date_to), (date(2026, 2, 1), date(2026, 2, 28)))
        wizard = self.env["athera.budget.generate"].create(
            {
                "budget_id": budget.id,
                "account_ids": [Command.set((self.acc_exp | self.acc_exp2).ids)],
                "analytic_account_ids": [Command.set((self.aa1 | self.aa2).ids)],
                "amount": 1200,
            }
        )
        wizard.action_generate()
        self.assertEqual(len(budget.line_ids), 12 + 4 * 12)
        with self.assertRaises(UserError):
            self.env["athera.budget.generate"].create({"budget_id": budget.id, "amount": 10}).action_generate()

    def test_workflow_and_revisions(self):
        empty = self._budget([], approve=False)
        with self.assertRaises(UserError):
            empty.action_approve()
        budget = self._budget(
            [{"account_id": self.acc_exp.id, "date_from": "2026-06-01", "date_to": "2026-06-30", "planned_amount": 100}]
        )
        self.assertEqual(budget.state, "open")
        with self.assertRaises(UserError):
            budget.line_ids.planned_amount = 200
        with self.assertRaises(UserError):
            budget.unlink()
        with self.assertRaises(ValidationError):
            self._budget(
                [
                    {
                        "account_id": self.acc_exp.id,
                        "date_from": "2027-01-01",
                        "date_to": "2027-01-31",
                        "planned_amount": 1,
                    }
                ],
                approve=False,
            )
        rev1 = self.env["athera.budget"].browse(budget.action_revise()["res_id"])
        self.assertEqual((budget.state, rev1.state, rev1.name), ("revised", "draft", "Budget 2026 Rev 1"))
        self.assertEqual((budget.revision_count, rev1.revision_count), (1, 1))
        self.assertEqual(rev1.origin_id, budget)
        self.assertEqual(rev1.line_ids.planned_amount, 100)
        self.assertFalse(rev1.line_ids.actual_amount)
        rev1.line_ids.planned_amount = 150
        rev1.action_approve()
        rev2 = self.env["athera.budget"].browse(rev1.action_revise()["res_id"])
        self.assertEqual(rev2.name, "Budget 2026 Rev 2")
        self.assertEqual(rev1.revision_count, 2)
        rev2.action_cancel()
        rev2.unlink()
        self.assertEqual(rev1.revision_count, 1)
        # a revised budget cannot go back to draft
        with self.assertRaises(UserError):
            rev1.action_draft()
        other = self._budget([{"account_id": self.acc_exp.id, "planned_amount": 1}])
        other.action_done()
        self.assertEqual(other.state, "done")

    def test_user_access(self):
        budget = (
            self.env["athera.budget"]
            .with_user(self.user)
            .create(
                {
                    "name": "Draft by user",
                    "line_ids": [Command.create({"account_id": self.acc_exp.id, "planned_amount": 10})],
                }
            )
        )
        with self.assertRaises(UserError):
            budget.action_approve()
        with self.assertRaises(AccessError):  # security audit 2026-12-26: no approval by RPC write
            budget.write({"state": "open"})
        with self.assertRaises(AccessError):
            budget.with_context(default_state="open").create({"name": "Pre-approved"})
        budget.with_user(self.manager).action_approve()
        self.assertEqual(budget.state, "open")
        with self.assertRaises(AccessError):  # nor back to draft to edit the lines of an approved budget
            budget.write({"state": "draft"})

    def test_refresh_cron_and_menu(self):
        budget = self._budget(
            [{"account_id": self.acc_exp.id, "date_from": "2026-06-01", "date_to": "2026-06-30", "planned_amount": 100}]
        )
        self._entry("2026-06-12", self.acc_exp, 80)
        self.assertEqual(budget.line_ids.actual_amount, 0)
        self.env["athera.budget"]._cron_refresh_actual()
        self.assertEqual(budget.line_ids.actual_amount, 80)
        self._entry("2026-06-13", self.acc_exp, 40)
        action = self.env["athera.budget.line"].with_user(self.user).action_open_analysis()
        self.assertEqual(action["res_model"], "athera.budget.line")
        self.assertEqual(budget.line_ids.actual_amount, 120)
        self.assertTrue(budget.line_ids.overspent)
        self.assertEqual(budget.overspent_count, 1)
        self._entry("2026-06-14", self.acc_exp, 5)
        budget.action_refresh_actual()
        self.assertEqual(budget.actual_amount, 125)

    def test_overview(self):
        self._entry("2026-03-03", self.acc_exp, 600)
        self._budget(
            [
                {
                    "account_id": self.acc_exp.id,
                    "date_from": "2026-03-01",
                    "date_to": "2026-03-31",
                    "planned_amount": 500,
                },
                {
                    "account_id": self.acc_exp2.id,
                    "date_from": "2026-04-01",
                    "date_to": "2026-04-30",
                    "planned_amount": 1500,
                },
            ]
        )
        self._budget([], approve=False)
        action = self.env["athera.budget.overview"].with_user(self.user).action_open()
        card = self.env["athera.budget.overview"].search(action["domain"])
        [figures] = card.overview_figures()
        self.assertEqual(
            (figures["open_count"], figures["draft_count"], figures["planned_year"], figures["actual_year"]),
            (1, 1, 2000, 600),
        )
        self.assertEqual(figures["used_percent"], 30)
        self.assertEqual(figures["overspent_count"], 1)
        self.assertEqual(self.env["athera.budget.line"].search_count(card.action_open_overspent()["domain"]), 1)
        self.assertEqual(self.env["athera.budget"].search_count(card.action_open_draft()["domain"]), 1)

    def test_views_and_menus(self):
        for model, views in [
            ("athera.budget", (*VIEWS, "kanban")),
            ("athera.budget.line", VIEWS),
            ("athera.budget.overview", ("kanban",)),
            ("athera.budget.generate", ("form",)),
        ]:
            result = self.env[model].with_user(self.user).get_views([(False, v) for v in views])
            self.assertEqual(set(result["views"]), set(views), model)
        self.env["account.analytic.account"].with_user(self.user).get_views([(False, "form")])
        self.env["athera.budget"].with_user(self.user).action_open_budgets()
        menus = self.env["ir.ui.menu"].with_user(self.user)._visible_menu_ids()
        for xmlid in ("menu_root", "menu_overview", "menu_budget", "menu_budget_line"):
            self.assertIn(self.env.ref(f"athera_budget.{xmlid}").id, menus)
        invoicing = new_test_user(self.env, "inv_only", groups="account.group_account_invoice")
        self.assertNotIn(
            self.env.ref("athera_budget.menu_root").id, self.env["ir.ui.menu"].with_user(invoicing)._visible_menu_ids()
        )
