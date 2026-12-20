from datetime import date, datetime

from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests import new_test_user, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon

NOV = date(2026, 11, 1)
DEC = date(2026, 12, 1)


class IdPayrollCase(AccountTestInvoicingCommon):
    @classmethod
    @AccountTestInvoicingCommon.setup_country("id")
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.company_data["company"]
        cls.company.write({"athera_jkk_class": "1", "athera_bpjs_kes_floor": 5_729_876})
        cls.company._athera_id_payroll_setup()
        cls.env.user.write(
            {
                "tz": "Asia/Jakarta",
                "group_ids": [
                    Command.link(cls.env.ref("athera_payroll.group_manager").id),
                    Command.link(cls.env.ref("hr.group_hr_manager").id),
                ],
            }
        )
        cls.monthly = cls.env.ref("athera_l10n_id_payroll.structure_monthly")
        cls.daily = cls.env.ref("athera_l10n_id_payroll.structure_daily")
        cls.manager = new_test_user(
            cls.env,
            "id_pay_manager",
            groups="athera_payroll.group_manager,account.group_account_manager",
            company_id=cls.company.id,
        )
        cls.dept = {}
        cls.nik = 3171000000000000

    @classmethod
    def _employee(cls, name, wage, start, marital="single", children=0, **extra):
        cls.nik += 1
        dept = cls.env["hr.department"].create({"name": f"Dept {name}", "company_id": cls.company.id})
        cls.dept[name] = dept
        vals = {
            "name": name,
            "company_id": cls.company.id,
            "wage": wage,
            "contract_date_start": start,
            "date_version": start,
            "marital": marital,
            "children": children,
            "identification_id": str(cls.nik),
            "athera_structure_id": cls.monthly.id,
            "resource_calendar_id": cls.company.resource_calendar_id.id,
            "tz": "Asia/Jakarta",
            "department_id": dept.id,
        }
        vals.update(extra)
        return cls.env["hr.employee"].create(vals)

    def _run(self, employees, date_from, confirm=True):
        run = self.env["athera.payroll.run"].create(
            {
                "date_from": date_from,
                "company_id": self.company.id,
                "department_ids": [Command.set([self.dept[e.name].id for e in employees])],
            }
        )
        run.action_compute()
        if confirm:
            run.action_confirm()
        return run

    def _slip(self, run, employee):
        return run.slip_ids.filtered(lambda s: s.employee_id == employee)

    def _amount(self, slip, code):
        return sum(slip.line_ids.filtered(lambda line: line.code == code).mapped("amount"))


@tagged("post_install", "-at_install")
class TestIdPayroll(IdPayrollCase):
    def test_rates_and_ptkp(self):
        Rate = self.env["athera.payroll.rate"]
        self.assertEqual(Rate._bracket_rate("ter_a", 5_400_000, NOV), 0)
        self.assertEqual(Rate._bracket_rate("ter_a", 5_400_001, NOV), 0.25)
        self.assertEqual(Rate._bracket_rate("ter_b", 6_200_001, NOV), 0.25)
        self.assertEqual(Rate._bracket_rate("ter_c", 1_419_000_001, NOV), 34)
        self.assertEqual(Rate._bracket_rate("ter_daily", 450_001, NOV), 0.5)
        self.assertEqual(Rate._progressive("pasal17", 300_000_000, NOV), 44_000_000)
        self.assertEqual(Rate._param("jp_cap", date(2026, 2, 28)), 10_547_400)
        self.assertEqual(Rate._param("jp_cap", date(2026, 3, 1)), 11_086_300)
        self.assertEqual(Rate._param("dtp_cap_month", date(2027, 1, 31), default=0.0), 0.0)
        budi = self._employee("PtkpBudi", 1, NOV, marital="married", children=5)
        self.assertEqual(budi.athera_ptkp, "K3")
        self.assertEqual(budi.version_id._athera_ter_table(), "ter_c")

    def test_cash_advance_account(self):
        kasbon = self.env.ref("athera_l10n_id_payroll.component_kasbon").with_company(self.company)
        self.assertEqual(kasbon.credit_account_id.code, "11210060")
        self.assertEqual(kasbon.credit_account_id.account_type, "asset_current")
        ani = self._employee("KasbonAni", 10_000_000, date(2025, 1, 1))
        run = self._run(ani, NOV, confirm=False)
        self._slip(run, ani).input_ids = [Command.create({"component_id": kasbon.id, "amount": 500_000})]
        run.action_compute()
        run.action_confirm()
        line = run.move_id.line_ids.filtered(lambda line: line.account_id == kasbon.credit_account_id)
        self.assertEqual(-sum(line.mapped("balance")), 500_000)

    def test_monthly_ter_and_bpjs(self):
        ani = self._employee("Ani", 10_000_000, date(2025, 1, 1))
        budi = self._employee("Budi", 20_000_000, date(2025, 1, 1), marital="married", children=2)
        run = self._run(ani | budi, NOV)
        a = self._slip(run, ani)
        expected = {
            "BASIC": 10_000_000,
            "JHT_ER": 370_000,
            "JKK_ER": 24_000,
            "JKM_ER": 30_000,
            "JP_ER": 200_000,
            "KES_ER": 400_000,
            "JHT_EE": 200_000,
            "JP_EE": 100_000,
            "KES_EE": 100_000,
            "PPH21": 261_350,
        }
        for code, amount in expected.items():
            self.assertEqual(self._amount(a, code), amount, code)
        self.assertEqual(a.athera_tax_gross, 10_454_000)
        self.assertEqual(a.athera_ter_rate, 2.5)
        self.assertEqual(a.net, 9_338_650)
        b = self._slip(run, budi)
        self.assertEqual(self._amount(b, "KES_ER"), 480_000)  # cap 12,000,000
        self.assertEqual(self._amount(b, "KES_EE"), 120_000)
        self.assertEqual(self._amount(b, "JP_ER"), 221_726)  # cap 11,086,300
        self.assertEqual(self._amount(b, "JP_EE"), 110_863)
        self.assertEqual(self._amount(b, "PPH21"), 1_647_040)  # TER B 8 % of 20,588,000
        # entry on the Indonesian accounts balances
        move = run.move_id
        self.assertEqual(move.state, "posted")
        pph = move.line_ids.filtered(lambda line: line.account_id.code == "21210010")
        self.assertEqual(-sum(pph.mapped("balance")), 261_350 + 1_647_040)
        tk = move.line_ids.filtered(lambda line: line.account_id.code == "25110020")
        self.assertEqual(
            -sum(tk.mapped("balance")),
            370_000
            + 24_000
            + 30_000
            + 200_000
            + 200_000
            + 100_000
            + 740_000
            + 48_000
            + 60_000
            + 221_726
            + 400_000
            + 110_863,
        )

    def test_bpjs_floor_and_flags(self):
        low = self._employee("Low", 3_000_000, date(2025, 1, 1), athera_bpjs_jp=False, athera_kes_extra_members=1)
        run = self._run(low, NOV, confirm=False)
        slip = self._slip(run, low)
        self.assertEqual(self._amount(slip, "KES_ER"), 229_195)  # 4 % of UMK 5,729,876
        self.assertEqual(self._amount(slip, "KES_EE"), 57_299 * 2)  # own 1 % + one extra member
        self.assertFalse(self._amount(slip, "JP_ER"))
        self.assertEqual(self._amount(slip, "JHT_ER"), 111_000)

    def test_december_refund_for_joiner(self):
        ani = self._employee("Joiner", 10_000_000, NOV)
        self._run(ani, NOV)
        dec = self._slip(self._run(ani, DEC, confirm=False), ani)
        self.assertTrue(dec.athera_tax_annual)
        self.assertEqual(dec.athera_year_gross, 20_908_000)
        self.assertEqual(dec.athera_year_biaya_jabatan, 1_000_000)  # 2 months × 500,000
        self.assertEqual(dec.athera_year_deductible, 600_000)
        self.assertEqual(dec.athera_year_pkp, 0)
        self.assertEqual(self._amount(dec, "PPH21"), -261_350)

    def test_december_pasal17_full_year(self):
        citra = self._employee("Citra", 50_000_000, date(2026, 1, 1))
        for month in range(1, 12):
            run = self._run(citra, date(2026, month, 1))
            self.assertEqual(self._amount(self._slip(run, citra), "PPH21"), 9_135_000)
        dec = self._slip(self._run(citra, DEC), citra)
        self.assertEqual(dec.athera_year_gross, 609_000_000)
        self.assertEqual(dec.athera_year_biaya_jabatan, 6_000_000)
        self.assertEqual(dec.athera_year_deductible, 13_319_578)
        self.assertEqual(dec.athera_year_pkp, 535_680_000)
        self.assertEqual(dec.athera_year_tax, 104_704_000)
        self.assertEqual(dec.athera_year_withheld, 100_485_000)
        self.assertEqual(self._amount(dec, "PPH21"), 4_219_000)

    def test_leaver_last_month_is_yearly(self):
        eko = self._employee("Eko", 10_000_000, date(2025, 1, 1), contract_date_end=date(2026, 11, 20))
        slip = self._slip(self._run(eko, NOV, confirm=False), eko)
        self.assertTrue(slip.athera_tax_annual)

    def test_gross_up(self):
        dewi = self._employee("Dewi", 10_000_000, date(2025, 1, 1), athera_tax_method="grossup")
        slip = self._slip(self._run(dewi, NOV, confirm=False), dewi)
        allowance = self._amount(slip, "TUNJ_PPH")
        self.assertEqual(allowance, 323_319)
        self.assertEqual(self._amount(slip, "PPH21"), allowance)
        self.assertEqual(slip.net, 10_000_000 - 400_000)  # tax fully paid by the company

    def test_dtp(self):
        self.company.athera_pph21_dtp = True
        ani = self._employee("DtpAni", 10_000_000, NOV)
        budi = self._employee("DtpBudi", 20_000_000, NOV)
        run = self._run(ani | budi, NOV)
        a, b = self._slip(run, ani), self._slip(run, budi)
        self.assertEqual(self._amount(a, "DTP"), 261_350)
        self.assertEqual(a.net, 9_600_000)
        self.assertFalse(self._amount(b, "DTP"))
        pph = run.move_id.line_ids.filtered(lambda line: line.account_id.code == "21210010")
        self.assertEqual(-sum(pph.mapped("balance")), self._amount(b, "PPH21"))
        # not in force in 2027
        self.assertFalse(self._amount(self._slip(self._run(ani, date(2027, 1, 1), confirm=False), ani), "DTP"))

    def test_thr(self):
        budi = self._employee("ThrBudi", 20_000_000, date(2025, 1, 1), marital="married", children=2)
        citra = self._employee("ThrCitra", 6_000_000, date(2026, 1, 15))
        eko = self._employee("ThrEko", 6_000_000, date(2026, 11, 1))
        self._run(budi, NOV)
        wizard = self.env["athera.thr.wizard"].create(
            {
                "company_id": self.company.id,
                "holiday_date": date(2026, 11, 20),
                "department_ids": [Command.set([self.dept[e.name].id for e in (budi | citra | eko)])],
            }
        )
        self.assertEqual(wizard.payment_date, date(2026, 11, 13))
        run = self.env["athera.payroll.run"].browse(wizard.action_create()["res_id"])
        self.assertEqual(run.run_type, "thr")
        self.assertEqual(run.slip_ids.employee_id, budi | citra)  # Eko: under one month
        b = self._slip(run, budi)
        self.assertEqual(self._amount(b, "THR"), 20_000_000)
        self.assertFalse(self._amount(b, "JHT_EE"))
        # TER on the month total 40,588,000 (B 15 %) minus the November payslip
        self.assertEqual(self._amount(b, "PPH21"), 6_088_200 - 1_647_040)
        c = self._slip(run, citra)
        self.assertEqual(self._amount(c, "THR"), 5_000_000)  # 10 months
        self.assertFalse(run.athera_thr_late)
        run.payment_date = date(2026, 11, 15)
        self.assertTrue(run.athera_thr_late)

    def test_overtime(self):
        ani = self._employee("OtAni", 10_000_000, date(2025, 1, 1))
        run = self._run(ani, NOV, confirm=False)
        slip = self._slip(run, ani)
        self.env["resource.calendar.leaves"].create(
            {
                "name": "Libur nasional uji",
                "calendar_id": self.company.resource_calendar_id.id,
                "date_from": datetime(2026, 11, 3, 17, 0),
                "date_to": datetime(2026, 11, 4, 16, 59),
            }
        )
        slip.athera_overtime_ids = [
            Command.create({"date": date(2026, 11, 5), "hours": 3}),
            Command.create({"date": date(2026, 11, 7), "hours": 10}),
            Command.create({"date": date(2026, 11, 4), "hours": 2}),
        ]
        by_date = {o.date.day: o for o in slip.athera_overtime_ids}
        work, rest, holiday = by_date[5], by_date[7], by_date[4]
        self.assertEqual((work.day_type, rest.day_type, holiday.day_type), ("workday", "rest", "holiday"))
        self.assertEqual(work.multiplied_hours, 5.5)
        self.assertEqual(rest.multiplied_hours, 23)
        self.assertEqual(holiday.multiplied_hours, 4)
        self.assertEqual(work.amount, round(10_000_000 / 173 * 5.5))
        run.action_compute()
        self.assertEqual(self._amount(slip, "LEMBUR"), work.amount + rest.amount + holiday.amount)
        with self.assertRaises(ValidationError):
            slip.athera_overtime_ids = [Command.create({"date": date(2026, 11, 6), "hours": 5})]
        ani.athera_no_overtime = True
        run.action_compute()
        self.assertFalse(self._amount(slip, "LEMBUR"))

    def test_daily_worker_and_nik(self):
        fajar = self._employee(
            "Fajar",
            0,
            date(2025, 1, 1),
            athera_structure_id=self.daily.id,
            athera_tax_category="nonpermanent_daily",
            athera_daily_wage=200_000,
        )
        slip = self._slip(self._run(fajar, NOV, confirm=False), fajar)
        self.assertEqual(self._amount(slip, "DAILY"), 4_200_000)  # 21 working days
        self.assertFalse(self._amount(slip, "PPH21"))  # daily gross under 450,000
        nonik = self._employee("NoNik", 10_000_000, date(2025, 1, 1), identification_id=False)
        with self.assertRaises(UserError):
            self._run(nonik, NOV, confirm=False)
        nonik.athera_nik_invalid = True
        slip = self._slip(self._run(nonik, NOV, confirm=False), nonik)
        self.assertEqual(self._amount(slip, "PPH21"), 313_620)  # 261,350 × 120 %

    def test_export_views_overview(self):
        ani = self._employee("ExAni", 10_000_000, date(2025, 1, 1))
        run = self._run(ani, NOV)
        action = run.with_user(self.manager).action_export_withholding()
        self.assertIn("/web/content/", action["url"])
        self.assertTrue(run.slip_ids.athera_bupot_exported)
        for model, views in (
            ("athera.payroll.rate", ("list", "search")),
            ("athera.payslip", ("form",)),
            ("athera.payroll.run", ("form",)),
            ("athera.thr.wizard", ("form",)),
            ("hr.employee", ("form",)),
        ):
            for view in views:
                self.env[model].with_user(self.manager).get_view(view_type=view)
        self.env["res.config.settings"].get_view(view_type="form")
        overview = (
            self.env["athera.payroll.overview"]
            .browse(
                self.env["athera.payroll.overview"]
                .search(self.env["athera.payroll.overview"].action_open()["domain"])
                .ids
            )
            .filtered(lambda o: o.company_id == self.company)
        )
        figures = overview.overview_figures()[0]
        self.assertEqual(figures["pph21"], 261_350)
        self.assertEqual(figures["bpjs_employer"], 370_000 + 24_000 + 30_000 + 200_000 + 400_000)
        self.assertEqual(figures["bpjs_employee"], 400_000)
