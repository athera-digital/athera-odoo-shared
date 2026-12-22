import io

import openpyxl

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import freeze_time, new_test_user, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon

ACCOUNTS = [
    ("cash", "991100", "Kas Uji", "asset_cash"),
    ("receivable", "991200", "Piutang Uji", "asset_receivable"),
    ("investment", "991500", "Investasi Entitas Anak Uji", "asset_non_current"),
    ("payable", "992100", "Utang Uji", "liability_payable"),
    ("capital", "993100", "Modal Uji", "equity"),
    ("revenue", "994100", "Penjualan Uji", "income"),
    ("expense", "996100", "Beban Uji", "expense"),
]


@tagged("post_install", "-at_install")
class TestConsolidation(AccountTestInvoicingCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids |= cls.env.ref("athera_consolidation.group_manager")
        cls.parent = cls.company_data["company"]
        cls.data = {cls.parent: cls.company_data}
        for attr, name in (("sub1", "Anak A"), ("sub2", "Anak B")):
            data = cls.setup_other_company(name=name)
            setattr(cls, attr, data["company"])
            cls.data[data["company"]] = data
        cls.acc = {
            company: {
                key: cls.env["account.account"]
                .with_company(company)
                .create({"code": code, "name": name, "account_type": account_type})
                for key, code, name, account_type in ACCOUNTS
            }
            for company in (cls.parent, cls.sub1, cls.sub2)
        }
        cls.customer = cls.env["res.partner"].create({"name": "Pelanggan Luar"})
        p, s1, s2 = cls.parent, cls.sub1, cls.sub2
        # Capital and investments: P invests 500 in S1 (= S1 capital) and 400 in S2 (S2 capital only 300).
        cls._entry(p, "2026-01-05", "cash", "capital", 1000)
        cls._entry(p, "2026-01-06", "investment", "cash", 500, s1.partner_id)
        cls._entry(s1, "2026-01-06", "cash", "capital", 500)
        cls._entry(p, "2026-01-07", "investment", "cash", 400, s2.partner_id)
        cls._entry(s2, "2026-01-07", "cash", "capital", 300)
        # Inter-company: P sells 200 to S1 (both sides booked), management fee 150 to S2 (S2 books only 120).
        cls._entry(p, "2026-03-10", "receivable", "revenue", 200, s1.partner_id)
        cls._entry(s1, "2026-03-10", "expense", "payable", 200, p.partner_id)
        cls._entry(p, "2026-03-20", "receivable", "revenue", 150, s2.partner_id)
        cls._entry(s2, "2026-03-21", "expense", "payable", 120, p.partner_id)
        # Outside customer of S1: never eliminated. Draft entry: ignored.
        cls._entry(s1, "2026-04-01", "receivable", "revenue", 1000, cls.customer)
        cls._entry(s1, "2026-04-02", "receivable", "revenue", 999, cls.customer, post=False)
        cls.group = cls.env["athera.consolidation.group"].create({"name": "Grup Uji", "company_id": p.id})
        cls.env["athera.consolidation.member"].create(
            [
                {"group_id": cls.group.id, "company_id": s1.id, "investment_account_id": cls.acc[p]["investment"].id},
                {"group_id": cls.group.id, "company_id": s2.id, "investment_account_id": cls.acc[p]["investment"].id},
            ]
        )
        cls.report = cls.env["athera.consolidation.report"]
        cls.user = new_test_user(
            cls.env,
            "konsolidasi_user",
            groups="athera_consolidation.group_user",
            company_id=p.id,
            company_ids=[p.id, s1.id, s2.id],
        )

    @classmethod
    def _entry(cls, company, date, debit, credit, amount, partner=None, post=True):
        acc = cls.acc[company]
        move = (
            cls.env["account.move"]
            .with_company(company)
            .create(
                {
                    "move_type": "entry",
                    "date": date,
                    "journal_id": cls.data[company]["default_journal_misc"].id,
                    "line_ids": [
                        (0, 0, {"account_id": acc[debit].id, "debit": amount, "partner_id": partner and partner.id}),
                        (0, 0, {"account_id": acc[credit].id, "credit": amount, "partner_id": partner and partner.id}),
                    ],
                }
            )
        )
        if post:
            move.action_post()
        return move

    def _row(self, data, code):
        return next(row for row in data["rows"] if row["code"] == code)

    def _line(self, data, label):
        return next(line for line in data["lines"] if line["label"] == label)

    def _adjustment(self, date, lines, confirm=True):
        p = self.acc[self.parent]
        adjustment = self.env["athera.consolidation.adjustment"].create(
            {
                "name": "Laba belum terealisasi",
                "group_id": self.group.id,
                "date": date,
                "line_ids": [
                    (0, 0, {"account_id": p[key].id, "debit": debit, "credit": credit}) for key, debit, credit in lines
                ],
            }
        )
        if confirm:
            adjustment.action_confirm()
        return adjustment

    # ------------------------------------------------------------- group setup
    def test_group_members(self):
        self.assertEqual(self.group.member_ids.filtered("is_parent").company_id, self.parent)
        self.assertEqual(len(self.group.member_ids), 3)
        with self.assertRaises(ValidationError):
            self.env["athera.consolidation.member"].create({"group_id": self.group.id, "company_id": self.sub1.id})
        with self.assertRaises(ValidationError):
            self.group.member_ids.filtered("is_parent").investment_account_id = self.acc[self.parent]["investment"]
        with self.assertRaises(ValidationError):
            self.group.member_ids.filtered(lambda m: m.company_id == self.sub1).investment_account_id = self.acc[
                self.sub1
            ]["investment"]
        lonely = self.env["athera.consolidation.group"].create({"name": "Sendiri", "company_id": self.sub2.id})
        with self.assertRaises(UserError):
            self.report.trial_balance(lonely.id, "2026-01-01", "2026-12-31")

    # ---------------------------------------------------------------- reports
    def test_trial_balance(self):
        data = self.report.with_user(self.user).trial_balance(self.group.id, "2026-01-01", "2026-12-31")
        self.assertEqual(
            [c["label"] for c in data["columns"]],
            [self.parent.name, "Anak A", "Anak B", "Eliminasi", "Penyesuaian", "Konsolidasi"],
        )
        self.assertEqual(self._row(data, "991100")["amounts"], [100, 500, 300, 0, 0, 900])
        self.assertEqual(self._row(data, "991200")["amounts"], [350, 1000, 0, -350, 0, 1000])
        self.assertEqual(self._row(data, "991500")["amounts"], [900, 0, 0, -900, 0, 0])
        self.assertEqual(self._row(data, "992100")["amounts"], [0, -200, -120, 320, 0, 0])
        self.assertEqual(self._row(data, "993100")["amounts"], [-1000, -500, -300, 800, 0, -1000])
        self.assertEqual(self._row(data, "994100")["amounts"], [-350, -1000, 0, 350, 0, -1000])
        self.assertEqual(self._row(data, "IC-LABARUGI")["amounts"], [0, 0, 0, -30, 0, -30])
        self.assertEqual(self._row(data, "IC-NERACA")["amounts"], [0, 0, 0, 30, 0, 30])
        self.assertEqual(self._row(data, "INV-SELISIH")["amounts"], [0, 0, 0, 100, 0, 100])
        self.assertEqual(data["totals"], [0, 0, 0, 0, 0, 0])
        self.assertEqual(len(data["warnings"]), 3)

    def test_profit_loss(self):
        data = self.report.profit_loss(self.group.id, "2026-01-01", "2026-12-31")
        totals = data["totals"]
        self.assertEqual(totals["revenue"], [350, 1000, 0, -350, 0, 1000])
        self.assertEqual(totals["operating_expense"], [0, 200, 120, -320, 0, 0])
        self.assertEqual(totals["other_expense"], [0, 0, 0, -30, 0, -30])
        # consolidated profit = sum of member profits; the unmatched 30 stays visible
        self.assertEqual(totals["net_profit"], [350, 800, -120, 0, 0, 1030])
        self.assertNotIn("991200", [line["code"] for line in data["lines"]])
        self.assertEqual(self.report.profit_loss(self.group.id, "2026-05-01", "2026-12-31")["totals"]["revenue"][-1], 0)

    def test_balance_sheet(self):
        data = self.report.balance_sheet(self.group.id, "2026-12-31")
        totals = data["totals"]
        self.assertEqual(totals["total_assets"], [1350, 1500, 300, -1250, 0, 1900])
        self.assertEqual(totals["total_assets"], totals["total_liabilities_equity"])
        self.assertEqual(totals["total_liabilities"], [0, 200, 120, -350, 0, -30])
        self.assertEqual(self._line(data, "Laba (Rugi) Tahun Berjalan")["amounts"], [350, 800, -120, 0, 0, 1030])
        self.assertEqual(self._line(data, "Selisih eliminasi investasi")["amounts"], [0, 0, 0, -100, 0, -100])
        # before the investments: nothing to eliminate, no difference
        early = self.report.balance_sheet(self.group.id, "2026-01-05")
        self.assertEqual(early["totals"]["total_assets"], [1000, 0, 0, 0, 0, 1000])

    def test_intercompany(self):
        rows = self.report.intercompany(self.group.id, "2026-01-01", "2026-12-31")["rows"]
        self.assertEqual(
            [(r["company_b"], r["side"], r["amount_a"], r["amount_b"], r["difference"]) for r in rows],
            [
                ("Anak A", "balance", 200, -200, 0),
                ("Anak A", "pl", -200, 200, 0),
                ("Anak B", "balance", 150, -120, 30),
                ("Anak B", "pl", -150, 120, -30),
            ],
        )
        self.assertTrue(all(r["company_a"] == self.parent.name for r in rows))

    def test_intercompany_tagged_account(self):
        loan = {
            c: self.env["account.account"]
            .with_company(c)
            .create(
                {
                    "code": "991700",
                    "name": "Pinjaman Antar Perusahaan",
                    "account_type": "asset_current" if c == self.parent else "liability_current",
                    "tag_ids": [(4, self.env.ref("athera_consolidation.tag_intercompany").id)],
                }
            )
            for c in (self.parent, self.sub1)
        }
        self.acc[self.parent]["loan"] = loan[self.parent]
        self.acc[self.sub1]["loan"] = loan[self.sub1]
        self._entry(self.parent, "2026-05-01", "loan", "cash", 50, self.sub1.partner_id)
        self._entry(self.sub1, "2026-05-01", "cash", "loan", 50, self.parent.partner_id)
        data = self.report.trial_balance(self.group.id, "2026-01-01", "2026-12-31")
        self.assertEqual(self._row(data, "991700")["amounts"], [50, -50, 0, 0, 0, 0])
        self.assertEqual(self._row(data, "IC-NERACA")["amounts"][-1], 30)

    def test_adjustments(self):
        self._adjustment("2026-06-30", [("expense", 50, 0), ("receivable", 0, 50)])
        self._adjustment("2026-06-30", [("expense", 999, 0), ("receivable", 0, 999)], confirm=False)  # draft
        self._adjustment("2027-01-31", [("expense", 7, 0), ("receivable", 0, 7)])  # later period
        pl = self.report.profit_loss(self.group.id, "2026-01-01", "2026-12-31")["totals"]
        self.assertEqual(pl["operating_expense"][-2:], [50, 50])
        self.assertEqual(pl["net_profit"][-1], 980)
        bs = self.report.balance_sheet(self.group.id, "2026-12-31")["totals"]
        self.assertEqual(bs["total_assets"][-1], 1850)
        self.assertEqual(bs["total_assets"], bs["total_liabilities_equity"])
        unbalanced = self._adjustment("2026-06-30", [("expense", 10, 0), ("receivable", 0, 9)], confirm=False)
        with self.assertRaises(UserError):
            unbalanced.action_confirm()
        confirmed = self.group.adjustment_ids.filtered(lambda a: a.state == "confirmed")[0]
        with self.assertRaises(UserError):
            confirmed.line_ids[0].debit = 1
        with self.assertRaises(UserError):
            confirmed.date = "2026-07-01"
        confirmed.action_draft()
        confirmed.line_ids[0].debit = 50
        action = confirmed.action_copy_next_period()
        copy = self.env["athera.consolidation.adjustment"].browse(action["res_id"])
        self.assertEqual((copy.state, len(copy.line_ids)), ("draft", 2))
        self.assertEqual(copy.date.month, confirmed.date.month % 12 + 1)
        with self.assertRaises(ValidationError):
            self.env["athera.consolidation.adjustment.line"].create(
                {"adjustment_id": copy.id, "account_id": self.acc[self.sub1]["cash"].id, "debit": 1}
            )

    # ----------------------------------------------------------------- access
    def test_access(self):
        partial = new_test_user(
            self.env,
            "konsolidasi_sebagian",
            groups="athera_consolidation.group_user",
            company_id=self.parent.id,
            company_ids=[self.parent.id, self.sub1.id],
        )
        small = self.env["athera.consolidation.group"].create({"name": "Grup Kecil", "company_id": self.parent.id})
        self.env["athera.consolidation.member"].create({"group_id": small.id, "company_id": self.sub1.id})
        groups = self.env["athera.consolidation.group"].with_user(partial).search([])
        self.assertEqual(groups, small)
        with self.assertRaises(AccessError):
            self.report.with_user(partial).trial_balance(self.group.id, "2026-01-01", "2026-12-31")
        self.assertTrue(self.report.with_user(partial).trial_balance(small.id, "2026-01-01", "2026-12-31")["rows"])
        self.assertFalse(self.env["athera.consolidation.adjustment"].with_user(partial).search([]))
        reader = new_test_user(self.env, "akuntan_saja", groups="account.group_account_readonly")
        with self.assertRaises(AccessError):
            self.report.with_user(reader).trial_balance(small.id, "2026-01-01", "2026-12-31")
        with self.assertRaises(AccessError):
            self.env["athera.consolidation.group"].with_user(self.user).create({"name": "X"})

    # -------------------------------------------------------- outputs and UI
    def test_wizard_outputs(self):
        for report in ("trial_balance", "profit_loss", "balance_sheet", "intercompany"):
            wizard = (
                self.env["athera.consolidation.report.wizard"]
                .with_user(self.user)
                .create(
                    {"group_id": self.group.id, "report": report, "date_from": "2026-01-01", "date_to": "2026-12-31"}
                )
            )
            action = wizard.action_xlsx()
            self.assertIn("download=true", action["url"])
            book = openpyxl.load_workbook(io.BytesIO(wizard.xlsx_file))
            self.assertIn("Grup Uji", book.active["A2"].value)
            html, _kind = (
                self.env["ir.actions.report"]
                .with_user(self.user)
                ._render_qweb_html("athera_consolidation.report_consolidation", wizard.ids, data=wizard._data())
            )
            self.assertIn(b"Grup Uji", html)
            self.assertEqual(wizard.action_show()["report_name"], "athera_consolidation.report_consolidation")
            self.assertEqual(wizard.action_pdf()["report_type"], "qweb-pdf")

    @freeze_time("2026-12-31")
    def test_overview(self):
        [figures] = self.group.with_user(self.user).overview_figures()
        self.assertEqual(figures["group"], "Grup Uji")
        self.assertEqual(figures["mismatch_total"], 60)
        self.assertEqual(self.group.with_user(self.user).mismatch_total, 60)

    def test_views_and_menus(self):
        manager = new_test_user(
            self.env,
            "konsolidasi_manager",
            groups="athera_consolidation.group_manager",
            company_id=self.parent.id,
            company_ids=[self.parent.id, self.sub1.id, self.sub2.id],
        )
        for user in (self.user, manager):
            for model, views in [
                ("athera.consolidation.group", ("list", "form", "kanban", "search")),
                ("athera.consolidation.adjustment", ("list", "form", "search")),
                ("athera.consolidation.report.wizard", ("form",)),
            ]:
                result = self.env[model].with_user(user).get_views([(False, v) for v in views])
                self.assertEqual(set(result["views"]), set(views), model)
        menus = self.env["ir.ui.menu"].with_user(self.user)._visible_menu_ids()
        for xmlid in ("menu_root", "menu_overview", "menu_reports", "menu_adjustments"):
            self.assertIn(self.env.ref(f"athera_consolidation.{xmlid}").id, menus)
        self.assertNotIn(self.env.ref("athera_consolidation.menu_groups").id, menus)
        self.assertIn(
            self.env.ref("athera_consolidation.menu_groups").id,
            self.env["ir.ui.menu"].with_user(manager)._visible_menu_ids(),
        )
        self.group.with_user(self.user).action_open_report()
        self.group.with_user(self.user).action_open_adjustments()
