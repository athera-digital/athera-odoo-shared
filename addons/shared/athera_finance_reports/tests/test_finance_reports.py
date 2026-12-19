from datetime import timedelta

from odoo import fields
from odoo.tests import new_test_user, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged("post_install", "-at_install")
class TestFinanceReports(AccountTestInvoicingCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.today = fields.Date.today()
        cls.fin_user = new_test_user(
            cls.env, "fin_rep_user", groups="athera_finance.group_user", company_id=cls.env.company.id
        )
        cls.customer = cls.env["res.partner"].create({"name": "Aged Customer"})
        cls.vendor = cls.env["res.partner"].create({"name": "Aged Vendor"})
        cls.invoices = {}
        for days, amount in ((-5, 100), (10, 200), (45, 300), (75, 400), (100, 500), (200, 600)):
            day = cls.today - timedelta(days=days)
            invoice = cls.init_invoice("out_invoice", partner=cls.customer, invoice_date=day, amounts=[amount])
            invoice.invoice_payment_term_id = False
            invoice.invoice_date_due = day
            invoice.action_post()
            cls.invoices[days] = invoice
        cls.bill = cls.init_invoice(
            "in_invoice", partner=cls.vendor, invoice_date=cls.today - timedelta(days=40), amounts=[1000], post=True
        )
        cls.env.flush_all()

    def _aged(self, kind, partner):
        return (
            self.env["athera.finance.aged"]
            .with_user(self.fin_user)
            .search([("kind", "=", kind), ("partner_id", "=", partner.id)])
        )

    def test_aged_buckets(self):
        rows = self._aged("receivable", self.customer)
        expected = {
            -5: "not_due",
            10: "1_30",
            45: "31_60",
            75: "61_90",
            100: "91_120",
            200: "over_120",
        }
        for days, bucket in expected.items():
            invoice = self.invoices[days]
            row = rows.filtered(lambda r, inv=invoice: r.move_id == inv)
            self.assertEqual(row.bucket, bucket, days)
            self.assertAlmostEqual(row.amount, invoice.amount_residual)
            self.assertAlmostEqual(row[f"amount_{bucket}"], invoice.amount_residual)
        self.assertAlmostEqual(sum(rows.mapped("amount")), sum(inv.amount_residual for inv in self.invoices.values()))
        bucket_total = sum(
            sum(rows.mapped(f"amount_{key}")) for key in ("not_due", "1_30", "31_60", "61_90", "91_120", "over_120")
        )
        self.assertAlmostEqual(bucket_total, sum(rows.mapped("amount")))

    def test_aged_payable_positive_and_partial_payment(self):
        bill_row = self._aged("payable", self.vendor)
        self.assertAlmostEqual(bill_row.amount, self.bill.amount_residual)
        self.assertGreater(bill_row.amount, 0)
        invoice = self.invoices[10]
        self.env["account.payment.register"].with_context(active_model="account.move", active_ids=invoice.ids).create(
            {"amount": 50}
        )._create_payments()
        self.env.flush_all()
        row = self._aged("receivable", self.customer).filtered(lambda r: r.move_id == invoice)
        self.assertAlmostEqual(row.amount, invoice.amount_residual)
        self.assertAlmostEqual(row.amount, invoice.amount_total - 50)

    def test_partner_ledger(self):
        partner = self.env["res.partner"].create({"name": "Ledger Partner"})
        self.init_invoice("out_invoice", partner=partner, invoice_date="2025-12-15", amounts=[1000], post=True)
        invoice = self.init_invoice("out_invoice", partner=partner, invoice_date="2026-01-10", amounts=[500], post=True)
        self.env["account.payment.register"].with_context(active_model="account.move", active_ids=invoice.ids).create(
            {"amount": 300, "payment_date": "2026-01-20"}
        )._create_payments()
        ledger = (
            self.env["athera.finance.partner.ledger"]
            .with_user(self.fin_user)
            .create(
                {
                    "date_from": "2026-01-01",
                    "date_to": "2026-01-31",
                    "kind": "receivable",
                    "partner_ids": [(6, 0, partner.ids)],
                }
            )
        )
        action = ledger.action_generate()
        line = self.env["athera.finance.partner.ledger.line"].with_user(self.fin_user).search(action["domain"])
        before = self.env["account.move.line"].search(
            ledger._domain() + [("partner_id", "=", partner.id), ("date", "<", "2026-01-01")]
        )
        self.assertAlmostEqual(line.opening, sum(before.mapped("balance")))
        self.assertGreater(line.debit, 0)
        self.assertAlmostEqual(line.closing, line.opening + line.debit - line.credit)
        items = self.env["account.move.line"].search(line.action_open_items()["domain"])
        self.assertAlmostEqual(sum(items.mapped("debit")), line.debit)
        self.assertAlmostEqual(sum(items.mapped("credit")), line.credit)

    def test_views_and_overview_link(self):
        for model, views in (
            ("athera.finance.aged", ("list", "pivot", "graph", "search")),
            ("athera.finance.partner.ledger.line", ("list", "pivot", "graph", "search")),
            ("athera.finance.partner.ledger", ("form",)),
        ):
            result = self.env[model].with_user(self.fin_user).get_views([(False, v) for v in views])
            self.assertEqual(set(result["views"]), set(views), model)
        overview = self.env["athera.finance.overview"].with_user(self.fin_user)
        card = overview.search(overview.action_open()["domain"])
        action = card.action_open_receivable()
        self.assertEqual(action["res_model"], "athera.finance.aged")
        aged = self.env["athera.finance.aged"].with_user(self.fin_user).search(action["domain"])
        self.assertAlmostEqual(sum(aged.mapped("amount")), card.receivable_open)
        menus = self.env["ir.ui.menu"].with_user(self.fin_user)._visible_menu_ids()
        for xmlid in ("menu_aged_receivable", "menu_aged_payable", "menu_partner_ledger"):
            self.assertIn(self.env.ref(f"athera_finance_reports.{xmlid}").id, menus)
