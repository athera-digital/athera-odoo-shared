from datetime import datetime, time

import pytz

from odoo import fields, models


class AtheraPayslip(models.Model):
    _inherit = "athera.payslip"

    athera_leave_count = fields.Integer(string="Unpaid Leaves", compute="_compute_athera_leave_count")

    def _athera_unpaid_leaves(self):
        self.ensure_one()
        zone = pytz.timezone(self.employee_id.tz or "Asia/Jakarta")
        start = zone.localize(datetime.combine(self.date_from, time.min)).astimezone(pytz.utc).replace(tzinfo=None)
        stop = zone.localize(datetime.combine(self.date_to, time.max)).astimezone(pytz.utc).replace(tzinfo=None)
        leaves = (
            self.env["hr.leave"]
            .sudo()
            .search(
                [
                    ("employee_id", "=", self.employee_id.id),
                    ("state", "=", "validate"),
                    ("work_entry_type_id.unpaid", "=", True),
                    ("date_from", "<=", stop),
                    ("date_to", ">=", start),
                ]
            )
        )
        return leaves, start, stop

    def _athera_unpaid_days(self, date_from, date_to):
        days = super()._athera_unpaid_days(date_from, date_to)
        leaves, start, stop = self._athera_unpaid_leaves()
        calendar = self.employee_id.resource_calendar_id or self.company_id.resource_calendar_id
        for leave in leaves:
            begin = pytz.utc.localize(max(leave.date_from, start))
            end = pytz.utc.localize(min(leave.date_to, stop))
            data = self.employee_id._get_work_days_data_batch(begin, end, compute_leaves=False, calendar=calendar)
            days += data[self.employee_id.id]["days"]
        return days

    def _compute_athera_leave_count(self):
        for rec in self:
            rec.athera_leave_count = len(rec._athera_unpaid_leaves()[0]) if rec.employee_id and rec.date_from else 0

    def action_athera_open_leaves(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": "hr.leave",
            "name": self.env._("Unpaid Leaves"),
            "view_mode": "list,form",
            "domain": [("id", "in", self._athera_unpaid_leaves()[0].ids)],
        }
