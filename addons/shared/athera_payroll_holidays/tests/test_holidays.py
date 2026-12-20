from datetime import date

from odoo.tests import tagged

from odoo.addons.athera_payroll.tests.test_payroll import DEC, PayrollCase


@tagged("post_install", "-at_install")
class TestPayrollHolidays(PayrollCase):
    def test_unpaid_leave_deducted(self):
        self.ani.tz = "Asia/Jakarta"
        unpaid = self.env["hr.work.entry.type"].create(
            {"name": "Unpaid leave (test)", "code": "UNPAID_T", "unpaid": True, "requires_allocation": False}
        )
        paid = self.env["hr.work.entry.type"].create(
            {"name": "Paid leave (test)", "code": "PAID_T", "requires_allocation": False}
        )
        Leave = self.env["hr.leave"].with_context(leave_skip_state_check=True)
        # Wed 9 + Thu 10 Dec unpaid, Fri 11 Dec paid
        for wet, d0, d1 in (
            (unpaid, date(2026, 12, 9), date(2026, 12, 10)),
            (paid, date(2026, 12, 11), date(2026, 12, 11)),
        ):
            leave = Leave.create(
                {
                    "employee_id": self.ani.id,
                    "work_entry_type_id": wet.id,
                    "request_date_from": d0,
                    "request_date_to": d1,
                }
            )
            leave.write({"state": "validate"})
        run = self._run(DEC)
        run.action_compute()
        slip = run.slip_ids.filtered(lambda s: s.employee_id == self.ani)
        self.assertEqual(slip._athera_worked("UNPAID"), 2)
        self.assertEqual(self._line(slip, "UNPAID"), round(11_000_000 * 2 / 23, 2))
        self.assertEqual(slip.athera_leave_count, 1)
        self.assertEqual(len(self.env["hr.leave"].search(slip.action_athera_open_leaves()["domain"])), 1)
        self.env["athera.payslip"].get_view(view_type="form")
