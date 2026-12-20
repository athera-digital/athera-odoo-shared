from datetime import datetime, time

from odoo import api, fields, models
from odoo.exceptions import ValidationError

# PP 35/2021 Pasal 31: (hours, multiplier) slices
TABLES = {
    "workday": [(1, 1.5), (3, 2.0)],
    "rest5": [(8, 2.0), (1, 3.0), (3, 4.0)],
    "rest6": [(7, 2.0), (1, 3.0), (3, 4.0)],
    "rest6_short": [(5, 2.0), (1, 3.0), (3, 4.0)],
}


def multiplied_hours(hours, table):
    """Sum of hours × multiplier over the slices of the table."""
    total, left = 0.0, hours
    for size, factor in TABLES[table]:
        part = min(left, size)
        total += part * factor
        left -= part
        if left <= 0:
            break
    if left > 1e-9:
        raise ValidationError(f"Overtime of {hours} hours exceeds the legal maximum for this day type.")
    return total


class AtheraPayslipOvertime(models.Model):
    """Overtime hours of one day on a payslip, paid per PP 35/2021."""

    _name = "athera.payslip.overtime"
    _description = "Payslip Overtime"
    _order = "slip_id, date"

    slip_id = fields.Many2one("athera.payslip", required=True, ondelete="cascade", index=True)
    date = fields.Date(required=True)
    hours = fields.Float(required=True, digits=(16, 2))
    day_type = fields.Selection(
        [("workday", "Working Day"), ("rest", "Rest Day"), ("holiday", "Public Holiday")],
        compute="_compute_day_type",
        store=True,
        readonly=False,
        required=True,
        precompute=True,
    )
    table = fields.Char(compute="_compute_amount", store=True)
    multiplied_hours = fields.Float(compute="_compute_amount", store=True, digits=(16, 2))
    amount = fields.Monetary(compute="_compute_amount", store=True)
    currency_id = fields.Many2one(related="slip_id.currency_id")
    source = fields.Char(help="Where the hours come from, e.g. attendance.")

    def _calendar(self):
        version = self.slip_id.version_id or self.slip_id.employee_id.version_id
        return version.sudo().resource_calendar_id or self.slip_id.company_id.resource_calendar_id

    @api.depends("date", "slip_id")
    def _compute_day_type(self):
        for rec in self:
            if not rec.date or not rec.slip_id:
                rec.day_type = "workday"
                continue
            calendar = rec._calendar()
            start = datetime.combine(rec.date, time.min)
            stop = datetime.combine(rec.date, time.max)
            holiday = (
                self.env["resource.calendar.leaves"]
                .sudo()
                .search_count(
                    [
                        ("resource_id", "=", False),
                        ("calendar_id", "in", [calendar.id, False]),
                        ("date_from", "<=", stop),
                        ("date_to", ">=", start),
                    ]
                )
            )
            weekdays = set(calendar.attendance_ids.mapped("dayofweek"))
            if holiday:
                rec.day_type = "holiday"
            elif str(rec.date.weekday()) in weekdays:
                rec.day_type = "workday"
            else:
                rec.day_type = "rest"

    def _athera_table(self):
        if self.day_type == "workday":
            return "workday"
        calendar = self._calendar()
        hours = {}
        for att in calendar.attendance_ids:
            hours[att.dayofweek] = hours.get(att.dayofweek, 0.0) + att.duration_hours
        if len(hours) < 6:
            return "rest5"
        shortest = min(hours, key=hours.get)
        if self.day_type == "holiday" and str(self.date.weekday()) == shortest:
            return "rest6_short"
        return "rest6"

    @api.depends("hours", "day_type", "slip_id.version_id")
    def _compute_amount(self):
        Rate = self.env["athera.payroll.rate"]
        for rec in self:
            version = (rec.slip_id.version_id or rec.slip_id.employee_id.version_id).sudo()
            if not rec.date or not version:
                rec.table, rec.multiplied_hours, rec.amount = False, 0.0, 0.0
                continue
            rec.table = rec._athera_table()
            rec.multiplied_hours = multiplied_hours(rec.hours, rec.table)
            hourly = version._athera_fixed_pay() / Rate._param("ot_divisor", rec.date)
            rec.amount = round(hourly * rec.multiplied_hours)

    @api.constrains("hours")
    def _check_hours(self):
        for rec in self:
            if rec.hours <= 0:
                raise ValidationError(self.env._("Overtime hours must be positive."))
