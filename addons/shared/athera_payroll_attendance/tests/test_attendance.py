from datetime import date, datetime

from odoo.tests import tagged

from odoo.addons.athera_l10n_id_payroll.tests.test_id_payroll import NOV, IdPayrollCase


@tagged("post_install", "-at_install")
class TestPayrollAttendance(IdPayrollCase):
    def test_attendance_overtime_on_payslip(self):
        ani = self._employee("AttAni", 10_000_000, date(2025, 1, 1), tz="UTC")
        att_type = self.company._get_default_attendance_work_entry_type()
        ot_type = self.env["hr.work.entry.type"].sudo().create({"name": "Overtime (test)", "code": "OT_PAY_TEST"})
        self.env["hr.time.rule"].sudo().search([]).write({"active": False})
        self.env["hr.time.rule"].sudo().create(
            {
                "name": "Schedule overtime (test)",
                "calendar_source": "employee",
                "quantity_period": "day",
                "work_entry_type_id": ot_type.id,
                "condition_work_entry_type_ids": [(4, att_type.id)],
            }
        )
        # Thursday 5 Nov 2026: 8:00-19:00 with the lunch hour = 2 hours overtime on a working day
        self.env["hr.attendance"].sudo().create(
            {"employee_id": ani.id, "check_in": datetime(2026, 11, 5, 8, 0), "check_out": datetime(2026, 11, 5, 19, 0)}
        )
        overtime = (
            self.env["hr.attendance"].sudo().search([("employee_id", "=", ani.id), ("time_rule_id", "!=", False)])
        )
        self.assertTrue(overtime)
        overtime.write({"state": "draft"})
        run = self._run(ani, NOV, confirm=False)
        slip = self._slip(run, ani)
        self.assertFalse(slip.athera_overtime_ids)  # not validated yet
        overtime.write({"state": "validated"})
        run.action_compute()
        line = slip.athera_overtime_ids
        self.assertEqual(line.source, "attendance")
        self.assertEqual(line.date, date(2026, 11, 5))
        self.assertEqual(line.hours, round(sum(overtime.mapped("worked_hours")), 2))
        self.assertEqual(self._amount(slip, "LEMBUR"), line.amount)
        # recompute does not duplicate
        run.action_compute()
        self.assertEqual(len(slip.athera_overtime_ids), 1)
