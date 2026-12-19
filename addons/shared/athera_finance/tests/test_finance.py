from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.athera_finance.hooks import ARCHIVED_MENUS, MOVED_MENUS, uninstall_hook


@tagged("post_install", "-at_install")
class TestAtheraFinance(AccountTestInvoicingCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.bank = cls.company_data["default_journal_bank"]
        cls.cash = cls.company_data["default_journal_cash"]
        cls.fin_user = new_test_user(cls.env, "fin_user", groups="athera_finance.group_user", company_id=cls.company.id)
        cls.fin_manager = new_test_user(
            cls.env, "fin_manager", groups="athera_finance.group_manager", company_id=cls.company.id
        )
        cls.invoicing_user = new_test_user(
            cls.env, "inv_user2", groups="account.group_account_invoice", company_id=cls.company.id
        )
        if not cls.company.transfer_account_id:
            cls.company.transfer_account_id = cls.env["account.account"].create(
                {"code": "109900", "name": "Transfer Test", "account_type": "asset_current", "reconcile": True}
            )
        cls.statement_line = cls.env["account.bank.statement.line"].create(
            {"journal_id": cls.bank.id, "date": "2026-01-10", "payment_ref": "Setoran tunai", "amount": 750_000}
        )

    def _transfer(self, user=None, **values):
        wizard = (
            self.env["athera.finance.transfer.wizard"]
            .with_user(user or self.fin_user)
            .create({"journal_from_id": self.bank.id, "journal_to_id": self.cash.id, "amount": 1_000_000, **values})
        )
        return wizard

    # Menus -----------------------------------------------------------------
    def test_menus(self):
        root = self.env.ref("athera_finance.menu_root")
        for menu_xmlid in MOVED_MENUS:
            self.assertIn(str(root.id), self.env.ref(menu_xmlid).parent_path.split("/"), menu_xmlid)
        for menu_xmlid in ARCHIVED_MENUS:
            self.assertFalse(self.env.ref(menu_xmlid).active, menu_xmlid)
        menus = self.env["ir.ui.menu"]
        visible = menus.with_user(self.fin_user)._visible_menu_ids()
        for xmlid in (
            "athera_finance.menu_root",
            "athera_finance.menu_payments_inbound",
            "athera_bank_statement_import.menu_athera_bank_statement_import",
            "athera_bank_reconcile.menu_athera_bank_reconcile",
        ):
            self.assertIn(self.env.ref(xmlid).id, visible, xmlid)
        self.assertNotIn(self.env.ref("account.menu_action_move_journal_line_form").id, visible)
        self.assertNotIn(self.env.ref("athera_finance.menu_configuration").id, visible)
        self.assertNotIn(root.id, menus.with_user(self.invoicing_user)._visible_menu_ids())
        uninstall_hook(self.env)
        for menu_xmlid, parent_xmlid in MOVED_MENUS.items():
            self.assertEqual(self.env.ref(menu_xmlid).parent_id, self.env.ref(parent_xmlid))
        for menu_xmlid in ARCHIVED_MENUS:
            self.assertTrue(self.env.ref(menu_xmlid).active)

    # Views -----------------------------------------------------------------
    def test_views_load(self):
        for model, views in (
            ("account.payment", ("list", "kanban", "form", "pivot", "graph", "search")),
            ("account.bank.statement.line", ("pivot", "graph", "search")),
        ):
            result = self.env[model].with_user(self.fin_user).get_views([(False, v) for v in views])
            self.assertEqual(set(result["views"]), set(views), model)
        for xmlid in (
            "athera_finance.action_bank_transactions",
            "athera_finance.action_payments_transfers",
            "athera_finance.action_liquidity_journals",
            "account.action_account_payments_transfer",
        ):
            action = self.env.ref(xmlid)
            user = self.fin_manager if xmlid.endswith("journals") else self.fin_user
            self.env[action.res_model].with_user(user).get_views([(False, v) for v in action.view_mode.split(",")])
        self.env["athera.finance.overview"].with_user(self.fin_user).get_views([(False, "kanban")])
        self.env["athera.finance.transfer.wizard"].with_user(self.fin_user).get_views([(False, "form")])

    # Access to the bank modules --------------------------------------------
    def test_finance_user_can_reconcile(self):
        line = self.statement_line.with_user(self.fin_user)
        action = line.action_athera_open_match()
        self.assertEqual(action["res_model"], "athera.bank.reconcile.wizard")
        for model in ("athera.bank.statement.import.wizard", "athera.bank.reconcile.wizard"):
            self.env[model].with_user(self.fin_user).check_access("create")
        with self.assertRaises(AccessError):
            self.statement_line.with_user(self.invoicing_user).action_athera_open_match()

    # Internal transfer ---------------------------------------------------
    def test_transfer(self):
        action = self._transfer().action_transfer()
        payments = self.env["account.payment"].browse(action["domain"][0][2])
        outbound = payments.filtered(lambda p: p.payment_type == "outbound")
        inbound = payments - outbound
        self.assertEqual(outbound.journal_id, self.bank)
        self.assertEqual(inbound.journal_id, self.cash)
        self.assertEqual(outbound.paired_internal_transfer_payment_id, inbound)
        self.assertEqual(inbound.paired_internal_transfer_payment_id, outbound)
        self.assertTrue(all(p.state not in ("draft", "canceled") for p in payments))
        transfer_account = self.company.transfer_account_id
        transfer_lines = payments.move_id.line_ids.filtered(lambda line: line.account_id == transfer_account)
        self.assertEqual(sum(transfer_lines.mapped("balance")), 0)
        self.assertTrue(all(transfer_lines.mapped("reconciled")))
        self.assertEqual(outbound.action_open_paired_payment()["res_id"], inbound.id)
        transfers = self.env["account.payment"].search([("paired_internal_transfer_payment_id", "!=", False)])
        self.assertEqual(transfers & payments, payments)

    def test_transfer_refusals(self):
        with self.assertRaises(UserError):
            self._transfer(journal_to_id=self.bank.id).action_transfer()
        with self.assertRaises(UserError):
            self._transfer(amount=0).action_transfer()
        wizard = self._transfer()
        self.company.transfer_account_id = False
        with self.assertRaises(UserError):
            wizard.action_transfer()

    # Overview --------------------------------------------------------------
    def test_overview(self):
        overviews = self.env["athera.finance.overview"].with_user(self.fin_user)
        card = overviews.search(overviews.action_open()["domain"])
        self.assertEqual(card.company_id, self.company)
        self.assertEqual(
            card.unreconciled_count, self.env["account.bank.statement.line"].search_count(card._unreconciled_domain())
        )
        self.assertGreaterEqual(card.unreconciled_count, 1)
        accounts = (self.bank | self.cash).default_account_id | card._liquidity_journals().default_account_id
        lines = self.env["account.move.line"].search(
            [("account_id", "in", accounts.ids), ("parent_state", "=", "posted")]
        )
        self.assertAlmostEqual(card.cash_balance, sum(lines.mapped("balance")))
        self.assertAlmostEqual(card.cash_balance, 750_000)
        invoice = self.init_invoice("out_invoice", amounts=[500_000], post=True)
        card.invalidate_recordset()
        self.assertAlmostEqual(card.receivable_open, invoice.amount_residual)
        self.assertEqual(card.action_open_unreconciled()["res_model"], "account.bank.statement.line")
        self.assertEqual(len(card.overview_figures()), 1)
        overviews.action_open()
        self.assertEqual(overviews.search_count([("company_id", "=", self.company.id)]), 1)
