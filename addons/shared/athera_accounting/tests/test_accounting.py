from odoo.exceptions import UserError
from odoo.tests import new_test_user, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.athera_accounting.hooks import MOVED_MENUS, uninstall_hook

VIEWS = ("list", "form", "pivot", "graph", "search")


@tagged("post_install", "-at_install")
class TestAtheraAccounting(AccountTestInvoicingCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.revenue = cls.company_data["default_account_revenue"]
        cls.expense = cls.company_data["default_account_expense"]
        cls.receivable = cls.company_data["default_account_receivable"]
        cls.misc = cls.company_data["default_journal_misc"]
        cls.retained = cls.env["account.account"].create(
            {"code": "399100", "name": "Retained Earnings Test", "account_type": "equity"}
        )
        cls.reserve = cls.env["account.account"].create(
            {"code": "399200", "name": "Legal Reserve Test", "account_type": "equity"}
        )
        cls.company.athera_retained_earnings_account_id = cls.retained
        # Fiscal year 2019: income 1,000,000, expense 400,000 -> result 600,000; one draft entry ignored.
        cls._entry("2019-03-01", cls.receivable, cls.revenue, 1_000_000)
        cls._entry("2019-04-01", cls.expense, cls.receivable, 400_000)
        cls._entry("2019-05-01", cls.receivable, cls.revenue, 999_000, post=False)
        cls.acc_user = new_test_user(
            cls.env, "acc_user", groups="athera_accounting.group_user", company_id=cls.company.id
        )
        cls.acc_manager = new_test_user(
            cls.env, "acc_manager", groups="athera_accounting.group_manager", company_id=cls.company.id
        )
        cls.invoicing_user = new_test_user(
            cls.env, "inv_user", groups="account.group_account_invoice", company_id=cls.company.id
        )

    @classmethod
    def _entry(cls, date, debit_account, credit_account, amount, post=True):
        move = cls.env["account.move"].create(
            {
                "move_type": "entry",
                "date": date,
                "journal_id": cls.misc.id,
                "line_ids": [
                    (0, 0, {"account_id": debit_account.id, "debit": amount}),
                    (0, 0, {"account_id": credit_account.id, "credit": amount}),
                ],
            }
        )
        if post:
            move.action_post()
        return move

    def _wizard(self, user=None, **values):
        model = self.env["athera.accounting.allocation.wizard"].with_user(user or self.acc_manager)
        return model.create({"date_from": "2019-01-01", "date_to": "2019-12-31", **values})

    # Menus -----------------------------------------------------------------
    def test_menus_moved_and_given_back(self):
        root = self.env.ref("athera_accounting.menu_root")
        for menu_xmlid in MOVED_MENUS:
            menu = self.env.ref(menu_xmlid)
            ancestors = menu.parent_path.split("/")
            self.assertIn(str(root.id), ancestors, menu_xmlid)
        uninstall_hook(self.env)
        for menu_xmlid, parent_xmlid in MOVED_MENUS.items():
            self.assertEqual(self.env.ref(menu_xmlid).parent_id, self.env.ref(parent_xmlid))

    def test_menu_visibility_per_group(self):
        root = self.env.ref("athera_accounting.menu_root")
        reports = self.env.ref("account.menu_finance_reports")
        menus = self.env["ir.ui.menu"]
        visible_acc = menus.with_user(self.acc_user)._visible_menu_ids()
        visible_inv = menus.with_user(self.invoicing_user)._visible_menu_ids()
        self.assertIn(root.id, visible_acc)
        self.assertIn(reports.id, visible_acc)
        self.assertNotIn(root.id, visible_inv)
        self.assertIn(self.env.ref("athera_accounting.menu_invoicing_analysis").id, visible_inv)
        self.assertNotIn(self.env.ref("athera_accounting.menu_closing_lock").id, visible_acc)
        self.assertIn(
            self.env.ref("athera_accounting.menu_closing_lock").id,
            menus.with_user(self.acc_manager)._visible_menu_ids(),
        )

    # Views -----------------------------------------------------------------
    def test_views_load(self):
        for model in ("account.move", "account.move.line"):
            result = self.env[model].with_user(self.acc_user).get_views([(False, v) for v in VIEWS])
            self.assertEqual(set(result["views"]), set(VIEWS), model)
        overview = self.env["athera.accounting.overview"].with_user(self.acc_user)
        self.assertIn("kanban", overview.get_views([(False, "kanban")])["views"])
        for model in ("athera.accounting.lock.wizard", "athera.accounting.allocation.wizard"):
            self.env[model].with_user(self.acc_manager).get_views([(False, "form")])
        for xmlid in ("athera_accounting.action_allocation_entries", "athera_accounting.action_lock_exception"):
            action = self.env.ref(xmlid)
            views = [(False, v) for v in action.view_mode.split(",")]
            self.env[action.res_model].with_user(self.acc_user).get_views(views)

    def test_search_filters(self):
        moves = self.env["account.move"]
        draft_2019 = moves.search([("date", ">=", "2019-01-01"), ("date", "<=", "2019-12-31"), ("state", "=", "draft")])
        self.assertEqual(len(draft_2019), 1)
        lines = self.env["account.move.line"].search(
            [
                ("date", ">=", "2019-01-01"),
                ("date", "<=", "2019-12-31"),
                ("parent_state", "=", "posted"),
                ("account_id.internal_group", "in", ("income", "expense")),
            ]
        )
        self.assertEqual(sum(lines.mapped("balance")), -600_000)

    # Overview --------------------------------------------------------------
    def test_overview(self):
        overviews = self.env["athera.accounting.overview"].with_user(self.acc_user)
        action = overviews.action_open()
        card = overviews.search(action["domain"])
        self.assertEqual(card.company_id, self.company)
        moves = self.env["account.move"]
        self.assertEqual(card.draft_count, moves.search_count(card._move_domain(card._DRAFT)))
        self.assertGreaterEqual(card.draft_count, 1)
        date_from, date_to = self.company._athera_fiscal_year(-1)
        result, allocated = self.company._athera_period_result(date_from, date_to)
        self.assertEqual(card.prior_year_unallocated, result - allocated)
        self.assertEqual(len(card.overview_figures()), 1)
        # Second open does not duplicate the card.
        overviews.action_open()
        self.assertEqual(overviews.search_count([("company_id", "=", self.company.id)]), 1)
        self.assertEqual(card.action_open_drafts()["res_model"], "account.move")

    # Lock dates ------------------------------------------------------------
    def test_lock_wizard(self):
        messages_before = len(self.company.message_ids)
        wizard = self.env["athera.accounting.lock.wizard"].with_user(self.acc_manager).create({})
        wizard.fiscalyear_lock_date = "2019-12-31"
        wizard.action_save()
        self.assertEqual(str(self.company.fiscalyear_lock_date), "2019-12-31")
        self.env.cr.precommit.run()  # CE tracking is written at commit time
        self.company.invalidate_recordset(["message_ids"])
        new_messages = self.company.message_ids[: len(self.company.message_ids) - messages_before]
        self.assertTrue(new_messages, "CE tracking logs the lock change in the company chatter")
        self.assertEqual(new_messages[0].author_id, self.acc_manager.partner_id)
        # CE keeps the locked period closed: an entry dated inside it is posted after the lock date.
        move = self._entry("2019-06-01", self.receivable, self.revenue, 1_000)
        self.assertGreater(str(move.date), "2019-12-31")

    def test_hard_lock_needs_confirmation_and_only_moves_forward(self):
        wizard = self.env["athera.accounting.lock.wizard"].with_user(self.acc_manager).create({})
        wizard.hard_lock_date = "2018-12-31"
        with self.assertRaises(UserError):
            wizard.action_save()
        wizard.hard_lock_confirmed = True
        wizard.action_save()
        self.assertEqual(str(self.company.hard_lock_date), "2018-12-31")
        back = (
            self.env["athera.accounting.lock.wizard"]
            .with_user(self.acc_manager)
            .create({"hard_lock_date": "2017-12-31", "hard_lock_confirmed": True})
        )
        with self.assertRaises(UserError):
            back.action_save()

    def test_lock_wizard_manager_only(self):
        from odoo.exceptions import AccessError

        with self.assertRaises(AccessError):
            self.env["athera.accounting.lock.wizard"].with_user(self.acc_user).create({})

    # Year-end allocation ---------------------------------------------------
    def test_allocation_profit(self):
        wizard = self._wizard()
        self.assertEqual(wizard.result, 600_000)
        self.assertEqual(wizard.to_allocate, 600_000)
        wizard.line_ids = [
            (0, 0, {"account_id": self.retained.id, "amount": 500_000}),
            (0, 0, {"account_id": self.reserve.id, "amount": 100_000}),
        ]
        action = wizard.action_create_entry()
        move = self.env["account.move"].browse(action["res_id"])
        self.assertEqual(move.state, "draft")
        self.assertEqual(str(move.date), "2019-12-31")
        self.assertEqual(str(move.athera_allocation_date_to), "2019-12-31")
        unaffected = self.company.get_unaffected_earnings_account()
        balances = {line.account_id: line.balance for line in move.line_ids}
        self.assertEqual(balances[unaffected], 600_000)
        self.assertEqual(balances[self.retained], -500_000)
        self.assertEqual(balances[self.reserve], -100_000)
        move.action_post()
        again = self._wizard()
        self.assertEqual(again.allocated, 600_000)
        self.assertEqual(again.to_allocate, 0)
        self.assertEqual(again.existing_move_id, move)
        again.line_ids = [(0, 0, {"account_id": self.retained.id, "amount": 1})]
        with self.assertRaises(UserError):
            again.action_create_entry()

    def test_allocation_loss(self):
        self._entry("2018-02-01", self.expense, self.receivable, 250_000)
        wizard = self._wizard(date_from="2018-01-01", date_to="2018-12-31")
        self.assertEqual(wizard.to_allocate, -250_000)
        wizard.line_ids = [(0, 0, {"account_id": self.retained.id, "amount": 250_000})]
        move = self.env["account.move"].browse(wizard.action_create_entry()["res_id"])
        balances = {line.account_id: line.balance for line in move.line_ids}
        self.assertEqual(balances[self.company.get_unaffected_earnings_account()], -250_000)
        self.assertEqual(balances[self.retained], 250_000)

    def test_allocation_refusals(self):
        wizard = self._wizard()
        wizard.line_ids = [(0, 0, {"account_id": self.retained.id, "amount": 599_999})]
        with self.assertRaises(UserError):
            wizard.action_create_entry()
        empty = self._wizard(date_from="2010-01-01", date_to="2010-12-31")
        empty.line_ids = [(0, 0, {"account_id": self.retained.id, "amount": 1})]
        with self.assertRaises(UserError):
            empty.action_create_entry()

    def test_allocation_default_line_from_settings(self):
        wizard = (
            self.env["athera.accounting.allocation.wizard"]
            .with_user(self.acc_manager)
            .new({"date_from": "2019-01-01", "date_to": "2019-12-31"})
        )
        wizard._onchange_default_line()
        self.assertEqual(wizard.line_ids.account_id, self.retained)
        self.assertEqual(wizard.line_ids.amount, 600_000)
