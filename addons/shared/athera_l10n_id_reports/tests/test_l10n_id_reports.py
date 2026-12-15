import io
import json
from datetime import datetime, timedelta

import openpyxl

from odoo.exceptions import AccessError, UserError
from odoo.tests import Form, HttpCase, new_test_user, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged("post_install", "-at_install")
class TestL10nIdReports(AccountTestInvoicingCommon, HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.report = cls.env["athera.l10n.id.report"]
        cls.acc = {
            key: cls.env["account.account"].create({"code": code, "name": name, "account_type": account_type})
            for key, code, name, account_type in [
                ("cash", "991100", "Kas Uji", "asset_cash"),
                ("receivable", "991200", "Piutang Uji", "asset_receivable"),
                ("payable", "992100", "Utang Uji", "liability_payable"),
                ("capital", "993100", "Modal Uji", "equity"),
                ("revenue", "994100", "Penjualan Uji", "income"),
                ("cogs", "995100", "HPP Uji", "expense_direct_cost"),
                ("opex", "996100", "Beban Gaji Uji", "expense"),
                ("other_income", "997100", "Bunga Bank Uji", "income_other"),
                ("other_expense", "998100", "Beban Lain Uji", "expense_other"),
            ]
        }
        a = cls.acc
        # Calendar fiscal year. Period under test: March 2026; comparison: June-July 2025.
        cls._entry("2025-06-01", a["receivable"], a["revenue"], 1000)
        cls._entry("2025-07-01", a["cogs"], a["cash"], 400)
        cls._entry("2026-01-05", a["cash"], a["capital"], 5000)
        cls._entry("2026-03-10", a["receivable"], a["revenue"], 2000)
        cls._entry("2026-03-11", a["cogs"], a["cash"], 800)
        cls._entry("2026-03-12", a["opex"], a["payable"], 300)
        cls._entry("2026-03-13", a["cash"], a["other_income"], 50)
        cls._entry("2026-03-14", a["other_expense"], a["cash"], 20)
        cls._entry("2026-03-15", a["receivable"], a["revenue"], 999, post=False)  # draft: ignored
        cls._entry("2026-04-01", a["opex"], a["cash"], 70)  # after the period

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

    def _line(self, data, label):
        return next(line for line in data["lines"] if line["label"] == label)

    def test_profit_loss_layout(self):
        data = self.report.profit_loss("2026-03-01", "2026-03-31")
        totals = data["totals"]
        self.assertEqual(totals["revenue"], [2000])
        self.assertEqual(totals["cost_of_revenue"], [800])
        self.assertEqual(totals["gross_profit"], [1200])
        self.assertEqual(totals["operating_expense"], [300])
        self.assertEqual(totals["operating_profit"], [900])
        self.assertEqual((totals["other_income"], totals["other_expense"]), ([50], [20]))
        self.assertEqual(totals["net_profit"], [930])
        self.assertEqual(self._line(data, "Penjualan Uji")["amounts"], [2000])

    def test_profit_loss_matches_trial_balance(self):
        tb = self.env["athera.gl.tb.report"].trial_balance("2026-03-01", "2026-03-31")
        income_types = ("income", "income_other")
        expense_types = ("expense", "expense_other", "expense_depreciation", "expense_direct_cost")
        income = sum(r["credit"] - r["debit"] for r in tb["rows"] if r["account_type"] in income_types)
        expense = sum(r["debit"] - r["credit"] for r in tb["rows"] if r["account_type"] in expense_types)
        data = self.report.profit_loss("2026-03-01", "2026-03-31")
        self.assertEqual(data["totals"]["net_profit"], [income - expense])

    def test_profit_loss_comparison(self):
        data = self.report.profit_loss("2026-03-01", "2026-03-31", None, "2025-06-01", "2025-07-31")
        self.assertEqual([c["label"] for c in data["columns"]], ["01/03/2026 – 31/03/2026", "01/06/2025 – 31/07/2025"])
        self.assertEqual(data["totals"]["net_profit"], [930, 600])
        self.assertEqual(self._line(data, "Beban Gaji Uji")["amounts"], [300, 0])

    def test_balance_sheet_balances(self):
        data = self.report.balance_sheet("2026-03-31", None, "2025-12-31")
        totals = data["totals"]
        self.assertEqual(totals["total_assets"], totals["total_liabilities_equity"])
        self.assertEqual(totals["total_assets"], [6830, 600])
        self.assertEqual(totals["total_liabilities"], [300, 0])
        self.assertEqual(self._line(data, "Kas Uji")["amounts"], [3830, -400])
        self.assertEqual(self._line(data, "Modal Uji")["amounts"], [5000, 0])
        # This year's result is one line; the 2025 result sits on the current year earnings account.
        self.assertEqual(self._line(data, "Laba (Rugi) Tahun Berjalan")["amounts"], [930, 600])
        earnings = self.env["account.account"].search(
            [
                *self.env["account.account"]._check_company_domain(self.env.company),
                ("account_type", "=", "equity_unaffected"),
            ],
            limit=1,
        )
        self.assertEqual(next(line for line in data["lines"] if line["code"] == earnings.code)["amounts"], [600, 0])

    def test_balance_sheet_assets_equal_liabilities_equity_and_result(self):
        data = self.report.balance_sheet("2026-03-31")
        totals = data["totals"]
        result = self._line(data, "Laba (Rugi) Tahun Berjalan")["amounts"][0]
        self.assertEqual(result, self.report.profit_loss("2026-01-01", "2026-03-31")["totals"]["net_profit"][0])
        self.assertEqual(totals["total_assets"][0], totals["total_liabilities"][0] + totals["equity"][0])

    def test_bad_input(self):
        with self.assertRaises(UserError):
            self.report.profit_loss("2026-03-31", "2026-03-01")
        with self.assertRaises(UserError):
            self.report.balance_sheet(False)

    def test_needs_accounting_access(self):
        user = new_test_user(self.env, "l10nid_plain", groups="base.group_user")
        with self.assertRaises(AccessError):
            self.report.with_user(user).profit_loss("2026-03-01", "2026-03-31")
        with self.assertRaises(AccessError):
            self.report.with_user(user).balance_sheet("2026-03-31")

    def test_wizard_xlsx(self):
        for report, prefix in (("profit_loss", "laba_rugi"), ("balance_sheet", "neraca")):
            form = Form(self.env["athera.l10n.id.report.wizard"])
            form.date_from = "2026-03-01"  # before report: the field is hidden for the balance sheet
            form.report = report
            form.date_to = "2026-03-31"
            form.compare = True  # onchange fills the same dates one year earlier
            wizard = form.save()
            self.assertEqual(str(wizard.compare_date_to), "2025-03-31")
            action = wizard.action_xlsx()
            self.assertEqual(action["type"], "ir.actions.act_url")
            self.assertEqual(wizard.xlsx_name, f"{prefix}_2026-03-31.xlsx")
            book = openpyxl.load_workbook(io.BytesIO(wizard.xlsx_file.content))
            rows = list(book.active.iter_rows(values_only=True))
            self.assertEqual(rows[3][:2], ("Kode", "Keterangan"))
            self.assertEqual(len(rows[3]), 4)  # code, label, period, comparison
            last = "Laba (Rugi) Bersih" if report == "profit_loss" else "Total Liabilitas dan Ekuitas"
            self.assertEqual(rows[-1][1], last)
            self.assertEqual(rows[-1][2], 930 if report == "profit_loss" else 6830)

    def test_wizard_screen(self):
        wizard = self.env["athera.l10n.id.report.wizard"].create({"report": "balance_sheet", "date_to": "2026-03-31"})
        action = wizard.action_show()
        self.assertEqual(action["report_type"], "qweb-html")
        html, _type = self.env["ir.actions.report"]._render_qweb_html(
            "athera_l10n_id_reports.report_financial_statement", wizard.ids, data=action["data"]
        )
        html = html.decode()
        self.assertIn("Laporan Posisi Keuangan (Neraca)", html)
        self.assertIn("Total Liabilitas dan Ekuitas", html)
        self.assertIn("Kas Uji", html)

    def test_json2_api(self):
        key = (
            self.env["res.users.apikeys"]
            .with_user(self.env.user)
            ._generate(scope="rpc", name="l10nid", expiration_date=datetime.now() + timedelta(hours=1))
        )
        response = self.url_open(
            "/json/2/athera.l10n.id.report/balance_sheet",
            data=json.dumps({"date_to": "2026-03-31", "company_id": self.env.company.id}),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["totals"]["total_assets"], [6830])
