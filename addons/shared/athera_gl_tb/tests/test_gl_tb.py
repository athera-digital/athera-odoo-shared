import io
import json
from datetime import datetime, timedelta

import openpyxl

from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, new_test_user, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged("post_install", "-at_install")
class TestGlTb(AccountTestInvoicingCommon, HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.report = cls.env["athera.gl.tb.report"]
        cls.receivable = cls.company_data["default_account_receivable"]
        cls.revenue = cls.company_data["default_account_revenue"]
        cls.expense = cls.company_data["default_account_expense"]
        cls.earnings = cls.env["account.account"].search(
            [
                *cls.env["account.account"]._check_company_domain(cls.env.company),
                ("account_type", "=", "equity_unaffected"),
            ],
            limit=1,
        )
        # Calendar fiscal year. Period under test: March 2026.
        cls._entry("2025-06-01", cls.receivable, cls.revenue, 1000)  # earlier year
        cls._entry("2026-02-01", cls.receivable, cls.revenue, 500)  # this year, before the period
        cls._entry("2026-03-10", cls.expense, cls.receivable, 200)  # in the period
        cls._entry("2026-03-15", cls.expense, cls.receivable, 300, post=False)  # draft: ignored
        cls._entry("2026-04-01", cls.expense, cls.receivable, 50)  # after the period

    @classmethod
    def _entry(cls, date, debit_account, credit_account, amount, post=True):
        move = cls.env["account.move"].create(
            {
                "move_type": "entry",
                "date": date,
                "journal_id": cls.company_data["default_journal_misc"].id,
                "line_ids": [
                    (0, 0, {"account_id": debit_account.id, "debit": amount, "credit": 0.0, "name": "dr"}),
                    (0, 0, {"account_id": credit_account.id, "debit": 0.0, "credit": amount, "name": "cr"}),
                ],
            }
        )
        if post:
            move.action_post()
        return move

    def _row(self, data, account):
        return next(row for row in data["rows"] if row["code"] == account.code)

    def test_trial_balance_balances(self):
        data = self.report.trial_balance("2026-03-01", "2026-03-31")
        totals = data["totals"]
        self.assertEqual(totals["opening_debit"], totals["opening_credit"])
        self.assertEqual(totals["debit"], totals["credit"])
        self.assertEqual(totals["closing_debit"], totals["closing_credit"])
        self.assertEqual(totals["opening_debit"], 1500)
        self.assertEqual(totals["debit"], 200)

    def test_trial_balance_rows(self):
        data = self.report.trial_balance("2026-03-01", "2026-03-31")
        receivable = self._row(data, self.receivable)
        self.assertEqual(
            [receivable[k] for k in ("opening_debit", "debit", "credit", "closing_debit", "closing_credit")],
            [1500, 0, 200, 1300, 0],
        )
        # Income starts at zero each fiscal year; the earlier year's result sits in earnings.
        revenue = self._row(data, self.revenue)
        self.assertEqual((revenue["opening_credit"], revenue["closing_credit"]), (500, 500))
        earnings = self._row(data, self.earnings)
        self.assertEqual((earnings["opening_credit"], earnings["closing_credit"]), (1000, 1000))
        expense = self._row(data, self.expense)
        self.assertEqual((expense["opening_debit"], expense["debit"], expense["closing_debit"]), (0, 200, 200))

    def test_general_ledger_running_balance(self):
        data = self.report.general_ledger("2026-03-01", "2026-03-31", account_codes=[self.receivable.code])
        [account] = data["accounts"]
        self.assertEqual(account["opening_balance"], 1500)
        self.assertEqual([line["balance"] for line in account["lines"]], [1300])
        self.assertEqual((account["credit"], account["closing_balance"]), (200, 1300))

    def test_bad_period(self):
        with self.assertRaises(UserError):
            self.report.trial_balance("2026-03-31", "2026-03-01")

    def test_needs_accounting_access(self):
        user = new_test_user(self.env, "gltb_plain", groups="base.group_user")
        with self.assertRaises(AccessError):
            self.report.with_user(user).trial_balance("2026-03-01", "2026-03-31")

    def test_xlsx_exports(self):
        wizard = self.env["athera.gl.tb.wizard"].create({"date_from": "2026-03-01", "date_to": "2026-03-31"})
        for method in ("action_trial_balance_xlsx", "action_general_ledger_xlsx"):
            action = getattr(wizard, method)()
            self.assertEqual(action["type"], "ir.actions.act_url")
            self.assertTrue(wizard.xlsx_file.content.startswith(b"PK"))  # zip = xlsx
            self.assertTrue(wizard.xlsx_name.endswith("_2026-03-01_2026-03-31.xlsx"))

    def _analytics_book(self, method):
        wizard = self.env["athera.gl.tb.wizard"].create({"date_from": "2026-03-01", "date_to": "2026-03-31"})
        getattr(wizard, method)()
        self.assertTrue(wizard.xlsx_name.startswith("analytics_"))
        book = openpyxl.load_workbook(io.BytesIO(wizard.xlsx_file.content))
        self.assertEqual(book.sheetnames, ["Data", "__meta"])
        self.assertEqual(book["__meta"].sheet_state, "hidden")
        meta = next(book["__meta"].iter_rows(values_only=True))
        return meta, list(book["Data"].iter_rows(values_only=True))

    def test_trial_balance_analytics(self):
        meta, rows = self._analytics_book("action_trial_balance_analytics")
        self.assertEqual(meta, ("trial-balance", 1))
        self.assertEqual(rows[0], ("No Akun", "Nama Akun", "Saldo Awal", "Saldo Akhir"))
        self.assertAlmostEqual(sum(row[3] for row in rows[1:]), 0)  # signed balances net to zero
        self.assertTrue(any(row[3] for row in rows[1:]))

    def test_general_ledger_analytics(self):
        meta, rows = self._analytics_book("action_general_ledger_analytics")
        self.assertEqual(meta, ("general-ledger", 2))
        self.assertEqual(rows[0][:3], ("No Jurnal", "Tgl Transaksi", "Tgl Posting"))
        self.assertEqual(len(rows[0]), 9)
        lines = rows[1:]
        self.assertTrue(lines)
        self.assertEqual(sum(row[5] for row in lines), sum(row[6] for row in lines))
        self.assertTrue(all(row[1] == row[2] and row[1].startswith("2026-03") for row in lines))

    def test_json2_api(self):
        user = self.env.user  # accounting test user from AccountTestInvoicingCommon
        key = (
            self.env["res.users.apikeys"]
            .with_user(user)
            ._generate(scope="rpc", name="gltb", expiration_date=datetime.now() + timedelta(hours=1))
        )
        response = self.url_open(
            "/json/2/athera.gl.tb.report/trial_balance",
            data=json.dumps({"date_from": "2026-03-01", "date_to": "2026-03-31", "company_id": self.env.company.id}),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
        )
        self.assertEqual(response.status_code, 200, response.text)
        totals = response.json()["totals"]
        self.assertEqual((totals["debit"], totals["credit"]), (200, 200))
