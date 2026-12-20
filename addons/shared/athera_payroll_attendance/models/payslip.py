from collections import defaultdict

from odoo import fields, models

SOURCE = "attendance"


class AtheraPayslip(models.Model):
    _inherit = "athera.payslip"

    def _athera_attendance_overtime(self):
        """{date: hours} of validated overtime from the attendance time rules in the period."""
        self.ensure_one()
        records = (
            self.env["hr.attendance"]
            .sudo()
            .search(
                [
                    ("employee_id", "=", self.employee_id.id),
                    ("time_rule_id", "!=", False),
                    ("state", "=", "validated"),
                    ("date", ">=", self.date_from),
                    ("date", "<=", self.date_to),
                ]
            )
        )
        hours = defaultdict(float)
        for attendance in records:
            hours[attendance.date] += attendance.worked_hours
        return {day: value for day, value in hours.items() if value > 0}

    def action_compute(self):
        for rec in self.filtered(lambda s: s.stage in ("draft", "computed")):
            rec.athera_overtime_ids.filtered(lambda line: line.source == SOURCE).unlink()
            manual = set(rec.athera_overtime_ids.mapped("date"))
            rec.athera_overtime_ids = [
                fields.Command.create({"date": day, "hours": round(hours, 2), "source": SOURCE})
                for day, hours in sorted(rec._athera_attendance_overtime().items())
                if day not in manual
            ]
        return super().action_compute()
