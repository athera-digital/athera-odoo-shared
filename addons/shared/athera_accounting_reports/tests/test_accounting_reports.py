from odoo.tests import new_test_user, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged("post_install", "-at_install")
class TestAccountingReports(AccountTestInvoicingCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.acc_user = new_test_user(
            cls.env, "acc_rep_user", groups="athera_accounting.group_user", company_id=cls.company.id
        )
        cls.bank = cls.company_data["default_journal_bank"]
        cls.cash = cls.company_data["default_journal_cash"]
        cls.misc = cls.company_data["default_journal_misc"]
        account = cls.env["account.account"]
        cls.fixed = account.create({"code": "151099", "name": "Equipment Test", "account_type": "asset_fixed"})
        cls.capital = account.create({"code": "311099", "name": "Capital Test", "account_type": "equity"})

    @classmethod
    def _entry(cls, date, lines, journal=None):
        move = cls.env["account.move"].create(
            {
                "move_type": "entry",
                "date": date,
                "journal_id": (journal or cls.misc).id,
                "line_ids": [(0, 0, {"account_id": acc.id, "balance": bal}) for acc, bal in lines],
            }
        )
        move.action_post()
        return move

    def _statement(self, date_from, date_to):
        wizard = (
            self.env["athera.accounting.cash.flow"]
            .with_user(self.acc_user)
            .create({"date_from": date_from, "date_to": date_to})
        )
        wizard.action_generate()
        return wizard

    def test_cash_flow_sections_tie_out(self):
        bank_acc = self.bank.default_account_id
        cash_acc = self.cash.default_account_id
        self._entry("2026-02-10", [(bank_acc, 100_000), (self.capital, -100_000)])  # before the period: opening
        self._entry("2026-03-02", [(bank_acc, 2_000_000), (self.capital, -2_000_000)])  # financing in
        self._entry("2026-03-05", [(self.fixed, 400_000), (bank_acc, -400_000)])  # investing out
        self._entry("2026-03-06", [(cash_acc, 50_000), (bank_acc, -50_000)])  # transfer: no cash movement
        invoice = self.init_invoice("out_invoice", invoice_date="2026-03-03", amounts=[1_000_000], post=True)
        self.env["account.payment.register"].with_context(active_model="account.move", active_ids=invoice.ids).create(
            {"payment_date": "2026-03-10", "journal_id": self.bank.id}
        )._create_payments()  # operating in (receivable side)
        self.env["account.bank.statement.line"].create(
            {"journal_id": self.bank.id, "date": "2026-03-15", "payment_ref": "Unknown", "amount": 75_000}
        )  # suspense: unreconciled
        result = self._statement("2026-03-01", "2026-03-31")
        self.assertAlmostEqual(result.financing, 2_000_000)
        self.assertAlmostEqual(result.investing, -400_000)
        self.assertAlmostEqual(result.operating, invoice.amount_total)
        self.assertAlmostEqual(result.unreconciled, 75_000)
        self.assertAlmostEqual(result.net_change, 2_000_000 - 400_000 + invoice.amount_total + 75_000)
        self.assertAlmostEqual(result.opening_cash + result.net_change, result.closing_cash)
        self.assertAlmostEqual(result.opening_cash, 100_000)
        self.assertAlmostEqual(sum(result.line_ids.mapped("amount")), result.net_change)
        fixed_line = result.line_ids.filtered(lambda line: line.account_id == self.fixed)
        self.assertEqual(fixed_line.section, "investing")
        items = self.env["account.move.line"].search(fixed_line.action_open_items()["domain"])
        self.assertAlmostEqual(sum(items.mapped("balance")), 400_000)

    def test_tax_summary(self):
        invoice = self.init_invoice(
            "out_invoice", invoice_date="2026-04-05", amounts=[1_000_000], taxes=self.tax_sale_a, post=True
        )
        bill = self.init_invoice(
            "in_invoice", invoice_date="2026-04-06", amounts=[400_000], taxes=self.tax_purchase_a, post=True
        )
        self.env.flush_all()
        rows = (
            self.env["athera.accounting.tax.summary"]
            .with_user(self.acc_user)
            .search([("move_id", "in", (invoice | bill).ids)])
        )
        output = rows.filtered(lambda r: r.type_tax_use == "sale")
        tax_input = rows.filtered(lambda r: r.type_tax_use == "purchase")
        self.assertAlmostEqual(sum(output.mapped("tax_amount")), invoice.amount_tax)
        self.assertAlmostEqual(sum(tax_input.mapped("tax_amount")), -bill.amount_tax)
        self.assertAlmostEqual(sum(output.mapped("base_amount")), 1_000_000)
        self.assertAlmostEqual(sum(tax_input.mapped("base_amount")), -400_000)

    def test_views_and_menus(self):
        for model, views in (
            ("athera.accounting.tax.summary", ("list", "pivot", "graph", "search")),
            ("athera.accounting.cash.flow.line", ("list", "pivot", "graph", "search")),
            ("athera.accounting.cash.flow", ("form",)),
        ):
            result = self.env[model].with_user(self.acc_user).get_views([(False, v) for v in views])
            self.assertEqual(set(result["views"]), set(views), model)
        menus = self.env["ir.ui.menu"].with_user(self.acc_user)._visible_menu_ids()
        root = self.env.ref("athera_accounting.menu_root")
        for xmlid in ("menu_cash_flow", "menu_tax_summary"):
            menu = self.env.ref(f"athera_accounting_reports.{xmlid}")
            self.assertIn(menu.id, menus)
            self.assertIn(str(root.id), menu.parent_path.split("/"))
