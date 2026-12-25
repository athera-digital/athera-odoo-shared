from datetime import date

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, new_test_user, tagged

DEC = date(2026, 12, 1)  # December 2026: 23 working days Mon–Fri


class PayrollCase(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        Account = cls.env["account.account"]
        cls.acc_salary = Account.create({"code": "610001", "name": "Salary", "account_type": "expense"})
        cls.acc_pension = Account.create({"code": "610002", "name": "Pension", "account_type": "expense"})
        cls.acc_payable = Account.create(
            {"code": "210001", "name": "Salary payable", "account_type": "liability_payable", "reconcile": True}
        )
        cls.acc_loan = Account.create({"code": "110001", "name": "Advances", "account_type": "asset_current"})
        cls.acc_pension_due = Account.create(
            {"code": "210002", "name": "Pension due", "account_type": "liability_current"}
        )
        cls.company.athera_payroll_payable_account_id = cls.acc_payable
        Component = cls.env["athera.payroll.component"]
        cls.basic = cls.env.ref("athera_payroll.component_basic")
        cls.basic.debit_account_id = cls.acc_salary
        cls.unpaid = cls.env.ref("athera_payroll.component_unpaid_leave")
        cls.unpaid.credit_account_id = cls.acc_salary
        cls.allowance = Component.create(
            {
                "name": "Position allowance",
                "code": "T_POS",
                "sequence": 20,
                "compute_mode": "fixed",
                "fixed_allowance": True,
                "debit_account_id": cls.acc_salary.id,
            }
        )
        cls.advance = Component.create(
            {
                "name": "Cash advance",
                "code": "ADV",
                "sequence": 70,
                "kind": "deduction",
                "compute_mode": "input",
                "credit_account_id": cls.acc_loan.id,
            }
        )
        cls.pension = Component.create(
            {
                "name": "Pension (company)",
                "code": "PEN_ER",
                "sequence": 80,
                "kind": "company",
                "compute_mode": "percent",
                "percent": 2,
                "percent_base": "wage",
                "debit_account_id": cls.acc_pension.id,
                "credit_account_id": cls.acc_pension_due.id,
            }
        )
        cls.structure = cls.env["athera.payroll.structure"].create(
            {
                "name": "Staff",
                "component_ids": [
                    Command.set((cls.basic | cls.allowance | cls.unpaid | cls.advance | cls.pension).ids)
                ],
            }
        )
        cls.manager = new_test_user(
            cls.env, "pay_manager", groups="athera_payroll.group_manager,account.group_account_manager"
        )
        cls.officer = new_test_user(cls.env, "pay_officer", groups="athera_payroll.group_officer")
        cls.staff_user = new_test_user(cls.env, "pay_staff", groups="base.group_user")
        cls.ani = cls._employee("Ani", 10_000_000, date(2025, 1, 1), allowance=1_000_000, user=cls.staff_user)
        cls.budi = cls._employee("Budi", 8_000_000, date(2026, 12, 16))

    @classmethod
    def _employee(cls, name, wage, start, allowance=0, user=None):
        employee = cls.env["hr.employee"].create(
            {
                "name": name,
                "wage": wage,
                "contract_date_start": start,
                "date_version": start,
                "athera_structure_id": cls.structure.id,
                "resource_calendar_id": cls.company.resource_calendar_id.id,
                "user_id": user.id if user else False,
                "athera_allowance_ids": [Command.create({"component_id": cls.allowance.id, "amount": allowance})]
                if allowance
                else [],
            }
        )
        return employee

    def _run(self, date_from=DEC):
        return self.env["athera.payroll.run"].create({"date_from": date_from, "company_id": self.company.id})

    def _line(self, slip, code):
        return sum(slip.line_ids.filtered(lambda line: line.code == code).mapped("amount"))


@tagged("post_install", "-at_install")
class TestPayroll(PayrollCase):
    def test_full_month_and_joiner_prorata(self):
        run = self._run()
        run.action_compute()
        self.assertEqual(run.slip_ids.employee_id, self.ani | self.budi)
        ani = run.slip_ids.filtered(lambda s: s.employee_id == self.ani)
        self.assertEqual(len(self.ani.version_ids), 1)
        self.assertEqual(len(self.ani.version_ids.athera_allowance_ids), 1)
        self.budi.write({"athera_allowance_ids": [Command.create({"component_id": self.allowance.id, "amount": 5})]})
        self.assertEqual(len(self.budi.version_id.athera_allowance_ids), 1)
        self.budi.version_id.athera_allowance_ids.unlink()
        self.assertEqual(ani._athera_worked("MONTH"), 23)
        self.assertEqual(self._line(ani, "BASIC"), 10_000_000)
        self.assertEqual(self._line(ani, "T_POS"), 1_000_000)
        self.assertEqual(self._line(ani, "PEN_ER"), 200_000)
        self.assertEqual(ani.net, 11_000_000)
        self.assertEqual(ani.employer_cost, 11_200_000)
        budi = run.slip_ids.filtered(lambda s: s.employee_id == self.budi)
        # 16–31 Dec: 12 of 23 working days
        self.assertEqual(budi._athera_worked("CONTRACT"), 12)
        self.assertEqual(self._line(budi, "BASIC"), round(8_000_000 * 12 / 23, 2))

    def test_raise_mid_month_and_inputs(self):
        self.ani.create_version({"date_version": date(2026, 12, 16), "wage": 12_000_000})
        run = self._run()
        run.action_generate()
        ani = run.slip_ids.filtered(lambda s: s.employee_id == self.ani)
        ani.input_ids = [Command.create({"component_id": self.advance.id, "amount": 500_000})]
        run.action_compute()
        self.assertEqual(self._line(ani, "BASIC"), round(10_000_000 * 11 / 23 + 12_000_000 * 12 / 23, 2))
        # the allowance is copied to the new version: still 1,000,000 in total
        self.assertEqual(self._line(ani, "T_POS"), 1_000_000)
        self.assertEqual(self._line(ani, "ADV"), 500_000)
        self.assertEqual(ani.net, ani.gross - 500_000)
        # percentage uses the wage of the last version
        self.assertEqual(self._line(ani, "PEN_ER"), 240_000)

    def test_unpaid_leave_hook(self):
        run = self._run()
        run.action_generate()
        slip = run.slip_ids.filtered(lambda s: s.employee_id == self.ani)
        slip.__class__._athera_unpaid_days = lambda self, d0, d1: 2.0
        try:
            run.action_compute()
        finally:
            del slip.__class__._athera_unpaid_days
        self.assertEqual(self._line(slip, "UNPAID"), round(11_000_000 * 2 / 23, 2))

    def test_confirm_entry_payment_and_cancel(self):
        run = self._run()
        run.action_compute()
        with self.assertRaises(AccessError):
            run.with_user(self.officer).action_confirm()
        run.with_user(self.manager).action_confirm()
        move = run.move_id
        self.assertEqual(move.state, "posted")
        self.assertEqual(run.state, "confirmed")
        self.assertTrue(all(run.slip_ids.mapped("number")))
        self.assertAlmostEqual(sum(move.line_ids.mapped("debit")), sum(move.line_ids.mapped("credit")))
        salary = move.line_ids.filtered(lambda line: line.account_id == self.acc_salary)
        self.assertEqual(sum(salary.mapped("balance")), sum(run.slip_ids.mapped("gross")))
        pension = move.line_ids.filtered(lambda line: line.account_id == self.acc_pension_due)
        self.assertEqual(
            -sum(pension.mapped("balance")), 200_000 + round(8_000_000 * 12 / 23 * 0 + 8_000_000 * 0.02, 2)
        )
        payable = move.line_ids.filtered(lambda line: line.account_id == self.acc_payable)
        self.assertEqual(len(payable), 2)
        self.assertEqual(payable.partner_id, (self.ani | self.budi).work_contact_id)
        self.assertEqual(-sum(payable.mapped("balance")), run.net)
        with self.assertRaises(UserError):
            run.slip_ids.unlink()

        ani = run.slip_ids.filtered(lambda s: s.employee_id == self.ani)
        budi = run.slip_ids - ani
        bank = self.env["account.journal"].search(
            [("type", "=", "bank"), ("company_id", "=", self.company.id)], limit=1
        )
        wizard = (
            self.env["account.payment.register"]
            .with_context(active_model="account.move.line", active_ids=ani.payable_line_id.ids)
            .create({"journal_id": bank.id, "payment_date": date(2026, 12, 31)})
        )
        wizard._create_payments()
        self.assertEqual(ani.state, "paid")
        self.assertEqual(run.state, "confirmed")
        self.assertEqual(run.payment_count, 1)
        # a paid payslip cannot be cancelled, an unpaid one is reversed
        with self.assertRaises(UserError):
            ani.with_user(self.manager).action_cancel()
        budi.with_user(self.manager).action_cancel()
        self.assertEqual(budi.state, "cancel")
        self.assertEqual(run.move_count, 2)
        self.assertEqual(run.state, "paid")
        net_payable = self.env["account.move.line"].search(
            [("account_id", "=", self.acc_payable.id), ("partner_id", "=", self.budi.work_contact_id.id)]
        )
        self.assertTrue(self.company.currency_id.is_zero(sum(net_payable.mapped("balance"))))

    def test_transfer_file_and_send(self):
        run = self._run()
        run.action_compute()
        run.action_confirm()
        action = run.action_transfer_file()
        attachment = self.env["ir.attachment"].browse(int(action["url"].split("/")[3].split("?")[0]))
        content = attachment.raw.decode("utf-8-sig")
        self.assertIn("Ani;", content)
        self.assertIn("11000000", content)
        self.ani.work_email = "ani@example.com"
        self.budi.work_email = "budi@example.com"
        run.action_send_payslips()
        html, _type = self.env["ir.actions.report"]._render_qweb_html(
            "athera_payroll.action_report_payslip", run.slip_ids.ids
        )
        self.assertIn(b"Net pay", html)
        self.assertIn(b"Position allowance", html)
        self.assertEqual(
            self.env["mail.mail"].search_count([("model", "=", "athera.payslip"), ("res_id", "in", run.slip_ids.ids)]),
            2,
        )

    def test_access(self):
        run = self._run()
        run.action_compute()
        for rec in (run, run.slip_ids[:1]):  # security audit 2026-12-26: confirming is the manager's action
            with self.assertRaises(AccessError):
                rec.with_user(self.officer).write({"stage": "confirmed"})
        Slip = self.env["athera.payslip"].with_user(self.staff_user)
        self.assertFalse(Slip.search([]))  # computed, not confirmed yet
        run.action_confirm()
        own = Slip.search([])
        self.assertEqual(own.employee_id, self.ani)
        self.assertTrue(own.line_ids)
        other_company = self.env["res.company"].create({"name": "Other PT"})
        other_run = self.env["athera.payroll.run"].create({"date_from": DEC, "company_id": other_company.id})
        self.assertFalse(self.env["athera.payroll.run"].with_user(self.officer).search([("id", "=", other_run.id)]))
        with self.assertRaises(AccessError):
            self.env["athera.payroll.component"].with_user(self.officer).create(
                {"name": "X", "code": "X", "compute_mode": "input"}
            )

    def test_errors(self):
        self.basic.with_company(self.company).debit_account_id = False
        run = self._run()
        run.action_compute()
        with self.assertRaises(UserError):
            run.action_confirm()
        nobody = self._run(date(2024, 1, 1))
        nobody.action_generate()
        self.assertFalse(nobody.slip_ids)
        self.ani.athera_structure_id = False
        run2 = self._run(date(2026, 11, 1))
        with self.assertRaises(UserError):
            run2.action_compute()

    def test_views_menus_overview(self):
        for model, views in (
            ("athera.payroll.run", ("kanban", "list", "form", "pivot", "graph", "search")),
            ("athera.payslip", ("list", "form", "pivot", "graph", "search")),
            ("athera.payslip.line", ("list", "form", "pivot", "graph", "search")),
            ("athera.payroll.component", ("list", "form", "search")),
            ("athera.payroll.structure", ("list", "form", "search")),
            ("athera.payroll.overview", ("kanban",)),
            ("hr.employee", ("form",)),
            ("hr.department", ("form",)),
        ):
            for view in views:
                self.env[model].with_user(self.manager).get_view(view_type=view)
        self.env["res.config.settings"].get_view(view_type="form")
        for xmlid in ("action_runs", "action_payslips", "action_payroll_register", "action_cost_department"):
            action = self.env.ref(f"athera_payroll.{xmlid}")
            self.env[action.res_model].with_user(self.officer).search([], limit=1)
        self.env["athera.payslip"].with_user(self.staff_user).search([("user_id", "=", self.staff_user.id)])
        run = self._run()
        run.action_compute()
        run.action_confirm()
        self.assertEqual(self.ani.athera_payslip_count, 1)
        self.assertEqual(self.ani.action_athera_payslips()["domain"], [("employee_id", "=", self.ani.id)])
        self.assertEqual(run.action_open_payslips()["domain"], [("run_id", "=", run.id)])
        action = self.env["athera.payroll.overview"].with_user(self.officer).action_open()
        overview = self.env["athera.payroll.overview"].search(action["domain"])
        figures = overview.filtered(lambda o: o.company_id == self.company).overview_figures()[0]
        self.assertEqual(figures["employees_paid"], 2)
        self.assertEqual(figures["net"], run.net)
        self.assertEqual(figures["unpaid_count"], 2)
