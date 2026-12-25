import io
import json
from datetime import datetime, timedelta

import openpyxl

from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, new_test_user, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon

M = 1_000_000


@tagged("post_install", "-at_install")
class TestPphFinal(AccountTestInvoicingCommon, HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.pph = cls.env["athera.pph.final"]
        cls.company = cls.env.company
        cls.acc = {
            key: cls.env["account.account"].create({"code": code, "name": name, "account_type": account_type})
            for key, code, name, account_type in [
                ("receivable", "981200", "Piutang PPh Uji", "asset_receivable"),
                ("revenue", "984100", "Penjualan PPh Uji", "income"),
                ("interest", "987100", "Bunga PPh Uji", "income_other"),
                ("tax_expense", "986900", "Beban PPh Final Uji", "expense"),
                ("tax_payable", "982900", "Utang PPh Final Uji", "liability_current"),
            ]
        }
        a = cls.acc
        # Fixed sample, tax year 2026: Jan 300 m, Feb 260 m - 10 m return = 250 m, Mar 100 m.
        cls._entry("2026-01-15", a["receivable"], a["revenue"], 300 * M)
        cls._entry("2026-02-10", a["receivable"], a["revenue"], 260 * M)
        cls._entry("2026-02-20", a["revenue"], a["receivable"], 10 * M)  # sales return
        cls._entry("2026-03-05", a["receivable"], a["revenue"], 100 * M)
        cls._entry("2026-03-06", a["receivable"], a["interest"], 40 * M)  # other income: not turnover
        cls._entry("2026-03-07", a["receivable"], a["revenue"], 999 * M, post=False)  # draft: ignored
        cls._entry("2025-12-31", a["receivable"], a["revenue"], 1 * M)  # previous year
        cls.company.write(
            {
                "athera_pph_final_type": "individual",
                "athera_pph_final_start_year": 2024,
                "athera_pph_final_journal_id": cls.company_data["default_journal_misc"].id,
                "athera_pph_final_expense_account_id": a["tax_expense"].id,
                "athera_pph_final_payable_account_id": a["tax_payable"].id,
            }
        )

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

    def _column(self, values, key):
        return [m[key] for m in values["months"][:4]]

    def test_individual_rp500m_exemption(self):
        values = self.pph.monthly(2026)
        self.assertEqual(self._column(values, "turnover"), [300 * M, 250 * M, 100 * M, 0])
        self.assertEqual(self._column(values, "cumulative"), [300 * M, 550 * M, 650 * M, 650 * M])
        self.assertEqual(self._column(values, "exempt"), [300 * M, 200 * M, 0, 0])
        self.assertEqual(self._column(values, "tax_base"), [0, 50 * M, 100 * M, 0])
        self.assertEqual(self._column(values, "tax"), [0, 250_000, 500_000, 0])
        # DJP example: 650 m in a year -> (650 m - 500 m) x 0.5 % = Rp750,000
        self.assertEqual(values["totals"]["tax"], 750_000)
        self.assertEqual(values["totals"]["turnover"], 650 * M)
        self.assertEqual(values["previous_year_turnover"], 1 * M)
        self.assertEqual(values["warnings"], [])

    def test_pt_perorangan_has_no_exemption(self):
        self.company.athera_pph_final_type = "pt_perorangan"
        values = self.pph.monthly(2026)
        self.assertEqual(self._column(values, "tax"), [1_500_000, 1_250_000, 500_000, 0])
        self.assertEqual(values["totals"]["tax"], 3_250_000)
        self.assertEqual(values["totals"]["exempt"], 0)

    def test_warnings(self):
        self.company.write({"athera_pph_final_type": "cooperative", "athera_pph_final_start_year": 2021})
        Year = self.env["athera.pph.final.year"]
        Year.create({"year": 2025, "outside_turnover": 4_900 * M})
        Year.create({"year": 2026, "outside_turnover": 4_500 * M})
        warnings = " | ".join(self.pph.monthly(2026)["warnings"])
        self.assertIn("di luar masa fasilitas PPh Final (2021–2024)", warnings)
        self.assertIn("Omzet tahun 2025", warnings)
        self.assertIn("tahun pajak berikutnya tidak memenuhi syarat", warnings)
        self.assertEqual(self.pph.monthly(2026)["totals"]["tax"], 3_250_000)  # warnings never change numbers
        self.company.athera_pph_final_type = False
        self.assertIn("belum diatur", self.pph.monthly(2026)["warnings"][0])

    def test_draft_entry(self):
        move = self.env["account.move"].browse(self.pph.create_draft_entry(2026, 2))
        self.assertEqual(move.state, "draft")
        self.assertEqual(str(move.date), "2026-02-28")
        self.assertEqual(move.ref, "PPh Final UMKM 2026-02")
        lines = {line.account_id: (line.debit, line.credit) for line in move.line_ids}
        self.assertEqual(lines[self.acc["tax_expense"]], (250_000, 0))
        self.assertEqual(lines[self.acc["tax_payable"]], (0, 250_000))
        with self.assertRaisesRegex(UserError, "already exists"):
            self.pph.create_draft_entry(2026, 2)
        with self.assertRaisesRegex(UserError, "No PPh Final is due"):
            self.pph.create_draft_entry(2026, 1)
        move.button_cancel()
        self.pph.create_draft_entry(2026, 2)  # a cancelled entry does not block a new one

    def test_draft_entry_needs_settings(self):
        self.company.athera_pph_final_payable_account_id = False
        with self.assertRaisesRegex(UserError, "Set the PPh Final journal"):
            self.pph.create_draft_entry(2026, 3)

    def test_bad_input_and_access(self):
        with self.assertRaises(UserError):
            self.pph.monthly("abc")
        user = new_test_user(self.env, "pph_plain", groups="base.group_user")
        with self.assertRaises(AccessError):
            self.pph.with_user(user).monthly(2026)

    def test_year_rows_per_company(self):
        other = self.setup_other_company()["company"]
        Year = self.env["athera.pph.final.year"]
        mine = Year.create({"year": 2026, "outside_turnover": 1 * M})
        theirs = Year.create({"year": 2026, "outside_turnover": 2 * M, "company_id": other.id})
        user = new_test_user(
            self.env,
            "pph_one_company",
            groups="account.group_account_manager",
            company_id=self.company.id,
            company_ids=[self.company.id],
        )
        self.assertEqual(Year.with_user(user).search([("id", "in", (mine | theirs).ids)]), mine)
        self.assertEqual(self.pph.with_user(user)._outside_turnover(self.company, 2026), 1 * M)

    def test_wizard_xlsx_screen_and_entry(self):
        wizard = self.env["athera.pph.final.wizard"].create({"year": 2026, "month": "3"})
        wizard.action_xlsx()
        self.assertEqual(wizard.xlsx_name, "pph_final_2026.xlsx")
        rows = list(openpyxl.load_workbook(io.BytesIO(wizard.xlsx_file.content)).active.iter_rows(values_only=True))
        self.assertEqual(rows[-1][0], "Total")
        self.assertEqual(rows[-1][5], 750_000)
        action = wizard.action_show()
        html, _type = self.env["ir.actions.report"]._render_qweb_html(
            "athera_l10n_id_pph_final.report_pph_final", wizard.ids, data=action["data"]
        )
        self.assertIn("PPh Final UMKM 2026", html.decode())
        self.assertIn("Februari", html.decode())
        entry = wizard.action_draft_entry()
        self.assertEqual(self.env["account.move"].browse(entry["res_id"]).amount_total, 500_000)

    def test_json2_api(self):
        key = (
            self.env["res.users.apikeys"]
            .with_user(self.env.user)
            ._generate(scope="rpc", name="pph", expiration_date=datetime.now() + timedelta(hours=1))
        )
        response = self.url_open(
            "/json/2/athera.pph.final/monthly",
            data=json.dumps({"year": 2026, "company_id": self.company.id}),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["totals"]["tax"], 750_000)
