from datetime import datetime, time

import pytz

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import float_round

from .component import KINDS

STATES = [
    ("draft", "Draft"),
    ("computed", "Computed"),
    ("confirmed", "Confirmed"),
    ("paid", "Paid"),
    ("cancel", "Cancelled"),
]


class AtheraPayslip(models.Model):
    """One employee's pay for one run."""

    _name = "athera.payslip"
    _description = "Payslip"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "date_from desc, employee_id"
    _check_company_auto = True

    name = fields.Char(compute="_compute_name", store=True)
    number = fields.Char(readonly=True, copy=False)
    run_id = fields.Many2one("athera.payroll.run", required=True, ondelete="cascade", index=True, check_company=True)
    run_type = fields.Selection(related="run_id.run_type", store=True)
    company_id = fields.Many2one(related="run_id.company_id", store=True, index=True)
    currency_id = fields.Many2one(related="company_id.currency_id")
    employee_id = fields.Many2one("hr.employee", required=True, index=True, check_company=True, tracking=True)
    user_id = fields.Many2one(related="employee_id.user_id", store=True, string="Employee User")
    department_id = fields.Many2one("hr.department", readonly=True)
    job_id = fields.Many2one("hr.job", readonly=True)
    version_id = fields.Many2one("hr.version", string="Contract Version", readonly=True)
    structure_id = fields.Many2one("athera.payroll.structure", readonly=True)
    date_from = fields.Date(related="run_id.date_from", store=True)
    date_to = fields.Date(related="run_id.date_to", store=True)
    payment_date = fields.Date(related="run_id.payment_date", store=True)
    state = fields.Selection(STATES, compute="_compute_state", store=True, tracking=True, index=True)
    stage = fields.Selection(STATES[:3] + STATES[4:], default="draft", readonly=True, copy=False)
    worked_ids = fields.One2many("athera.payslip.worked", "slip_id", string="Worked Days")
    input_ids = fields.One2many("athera.payslip.input", "slip_id", string="Inputs")
    line_ids = fields.One2many("athera.payslip.line", "slip_id", string="Lines", readonly=True)
    gross = fields.Monetary(compute="_compute_totals", store=True, help="Sum of the earnings.")
    deduction = fields.Monetary(string="Deductions", compute="_compute_totals", store=True)
    net = fields.Monetary(string="Net Pay", compute="_compute_totals", store=True)
    employer_cost = fields.Monetary(compute="_compute_totals", store=True, help="Earnings + company contributions.")
    payable_line_id = fields.Many2one("account.move.line", readonly=True, copy=False)
    is_paid = fields.Boolean(compute="_compute_is_paid", store=True)
    note = fields.Text()

    _employee_run_unique = models.Constraint("UNIQUE(run_id, employee_id)", "One payslip per employee and run.")

    @api.depends("employee_id", "date_from")
    def _compute_name(self):
        for rec in self:
            period = rec.date_from and rec.date_from.strftime("%m/%Y") or ""
            rec.name = f"{rec.employee_id.name or ''} {period}".strip()

    @api.depends("line_ids.amount", "line_ids.kind")
    def _compute_totals(self):
        for rec in self:
            total = {kind: 0.0 for kind, _label in KINDS}
            for line in rec.line_ids:
                total[line.kind] += line.amount
            rec.gross = total["earning"]
            rec.deduction = total["deduction"]
            rec.net = total["earning"] - total["deduction"]
            rec.employer_cost = total["earning"] + total["company"]

    @api.depends("payable_line_id.reconciled", "payable_line_id.amount_residual", "net")
    def _compute_is_paid(self):
        for rec in self:
            line = rec.payable_line_id
            rec.is_paid = bool(line) and (line.reconciled or rec.currency_id.is_zero(line.amount_residual))

    @api.depends("stage", "is_paid")
    def _compute_state(self):
        for rec in self:
            rec.state = "paid" if rec.stage == "confirmed" and (rec.is_paid or not rec.net) else rec.stage

    # ------------------------------------------------------------------ engine
    def _athera_versions(self):
        """[(date_from, date_to, version)] in contract during the period."""
        self.ensure_one()
        periods = self.employee_id._get_version_periods(self.date_from, self.date_to, check_contract=True)
        return periods.get(self.employee_id, [])

    def _athera_working_days(self, calendar, date_from, date_to):
        """Working days of the calendar between two dates (inclusive), public holidays counted as working."""
        if not calendar:
            calendar = self.company_id.resource_calendar_id
        zone = pytz.timezone(self.employee_id.tz or self.env.user.tz or "Asia/Jakarta")
        start = zone.localize(datetime.combine(date_from, time.min))
        stop = zone.localize(datetime.combine(date_to, time.max))
        data = self.employee_id._get_work_days_data_batch(start, stop, compute_leaves=False, calendar=calendar)
        return data[self.employee_id.id]["days"]

    def _athera_unpaid_days(self, date_from, date_to):
        """Unpaid leave days in the period; a glue module with Time Off fills it."""
        return 0.0

    def _athera_prepare_worked(self, versions):
        self.ensure_one()
        last = versions[-1][2]
        month_days = self._athera_working_days(last.resource_calendar_id, self.date_from, self.date_to)
        contract_days = sum(self._athera_working_days(v.resource_calendar_id, d0, d1) for d0, d1, v in versions)
        unpaid = self._athera_unpaid_days(self.date_from, self.date_to)
        return [
            {"code": "MONTH", "name": self.env._("Working days in the month"), "days": month_days},
            {"code": "CONTRACT", "name": self.env._("Working days in contract"), "days": contract_days},
            {"code": "UNPAID", "name": self.env._("Unpaid leave"), "days": unpaid},
        ]

    def _athera_worked(self, code):
        return sum(self.worked_ids.filtered(lambda w: w.code == code).mapped("days"))

    def _athera_prorated(self, versions, getter):
        """Sum of getter(version) weighted by the working days each version covers in the month."""
        month_days = self._athera_worked("MONTH")
        if not month_days:
            return 0.0
        total = 0.0
        for d0, d1, version in versions:
            days = self._athera_working_days(version.resource_calendar_id, d0, d1)
            total += getter(version) * min(days, month_days) / month_days
        return total

    def _athera_compute_system(self, component, ctx):
        """Amount of a system component; localisation modules extend this."""
        if component.system_code == "unpaid_leave":
            unpaid = self._athera_worked("UNPAID")
            month_days = self._athera_worked("MONTH")
            if not unpaid or not month_days:
                return 0.0
            return ctx["version"]._athera_fixed_pay() * unpaid / month_days
        raise UserError(
            self.env._(
                "No rule computes the component %(name)s (%(code)s). Install the localisation module that provides it.",
                name=component.name,
                code=component.system_code,
            )
        )

    def _athera_rounding(self):
        """Rounding of payslip amounts: the currency's; localisations may round to whole units."""
        return self.currency_id.rounding or 1.0

    def _athera_line_vals(self, component, amount, ctx, quantity=0.0, rate=0.0):
        return {
            "slip_id": self.id,
            "component_id": component.id,
            "name": component.name,
            "code": component.code,
            "sequence": component.sequence,
            "kind": component.kind,
            "amount": float_round(amount, precision_rounding=self._athera_rounding()),
            "quantity": quantity,
            "rate": rate,
        }

    def _athera_compute_lines(self):
        """Compute every component of the structure in sequence order; returns line values."""
        self.ensure_one()
        versions = self._athera_versions()
        version = versions[-1][2]
        ctx = {"version": version, "versions": versions, "lines": {}, "earning": 0.0}
        result = []
        components = self.structure_id.component_ids.sorted(lambda c: (c.sequence, c.id))
        for component in components:
            mode = component.compute_mode
            if mode == "wage":
                amount = self._athera_prorated(versions, lambda v: v.wage) if component.prorate else version.wage
            elif mode == "fixed":

                def getter(v, component=component):
                    return sum(v.athera_allowance_ids.filtered(lambda a: a.component_id == component).mapped("amount"))

                amount = self._athera_prorated(versions, getter) if component.prorate else getter(version)
            elif mode == "percent":
                base = {
                    "wage": version.wage,
                    "fixed_pay": version._athera_fixed_pay(),
                    "gross": ctx["earning"],
                }[component.percent_base]
                amount = base * component.percent / 100.0
            elif mode == "input":
                amount = sum(
                    self.input_ids.filtered(lambda i, component=component: i.component_id == component).mapped("amount")
                )
            else:
                amount = self._athera_compute_system(component, ctx)
            vals = amount if isinstance(amount, dict) else self._athera_line_vals(component, amount, ctx)
            ctx["lines"][component.code] = vals
            if vals["kind"] == "earning":
                ctx["earning"] += vals["amount"]
            if vals["amount"]:
                result.append(vals)
        return result

    # Security audit 2026-12-26: `stage` moves only through the actions, which write it with sudo.
    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and (
            any(vals.get("stage", "draft") != "draft" for vals in vals_list)
            or self.env.context.get("default_stage", "draft") != "draft"
        ):
            raise AccessError(self.env._("The status is changed by the action buttons only."))
        return super().create(vals_list)

    def write(self, vals):
        if "stage" in vals and not self.env.su:
            raise AccessError(self.env._("The status is changed by the action buttons only."))
        return super().write(vals)

    def action_compute(self):
        for rec in self:
            if rec.stage not in ("draft", "computed"):
                raise UserError(self.env._("Only draft or computed payslips can be computed."))
            versions = rec._athera_versions()
            if not versions:
                raise UserError(self.env._("%(name)s has no contract in this period.", name=rec.employee_id.name))
            version = versions[-1][2]
            structure = rec._athera_structure_for(version)
            rec.write(
                {
                    "version_id": version.id,
                    "structure_id": structure.id,
                    "department_id": version.department_id.id,
                    "job_id": version.job_id.id,
                }
            )
            rec.worked_ids.unlink()
            rec.worked_ids = [fields.Command.create(vals) for vals in rec._athera_prepare_worked(versions)]
            rec.line_ids.unlink()
            self.env["athera.payslip.line"].create(rec._athera_compute_lines())
            rec.sudo().stage = "computed"
        return True

    def _athera_structure_for(self, version):
        if self.run_id.structure_id:
            return self.run_id.structure_id
        structure = version.sudo().athera_structure_id
        if not structure:
            raise UserError(
                self.env._("Set a salary structure on the contract of %(name)s.", name=self.employee_id.name)
            )
        return structure

    def action_print(self):
        return self.env.ref("athera_payroll.action_report_payslip").report_action(self)

    def action_cancel(self):
        """Cancel confirmed payslips: reverse their part of the run entry."""
        self.run_id._athera_check_manager()
        for rec in self:
            if rec.stage != "confirmed":
                rec.sudo().stage = "cancel"
                continue
            if rec.is_paid:
                raise UserError(self.env._("Unreconcile the payment of %(name)s first.", name=rec.name))
            rec.run_id._athera_reverse_slip(rec)
            rec.sudo().stage = "cancel"
        return True

    def unlink(self):
        if any(rec.stage == "confirmed" for rec in self):
            raise UserError(self.env._("Confirmed payslips cannot be deleted; cancel them."))
        return super().unlink()


class AtheraPayslipLine(models.Model):
    _name = "athera.payslip.line"
    _description = "Payslip Line"
    _order = "slip_id, sequence, id"

    slip_id = fields.Many2one("athera.payslip", required=True, ondelete="cascade", index=True)
    component_id = fields.Many2one("athera.payroll.component", required=True, ondelete="restrict")
    name = fields.Char(required=True)
    code = fields.Char(required=True)
    sequence = fields.Integer()
    kind = fields.Selection(KINDS, required=True)
    amount = fields.Monetary()
    quantity = fields.Float(digits=(16, 2))
    rate = fields.Float(digits=(16, 4))
    currency_id = fields.Many2one(related="slip_id.currency_id")
    company_id = fields.Many2one(related="slip_id.company_id", store=True)
    employee_id = fields.Many2one(related="slip_id.employee_id", store=True)
    department_id = fields.Many2one(related="slip_id.department_id", store=True)
    run_id = fields.Many2one(related="slip_id.run_id", store=True)
    run_type = fields.Selection(related="slip_id.run_type", store=True)
    date_from = fields.Date(related="slip_id.date_from", store=True, string="Period")
    state = fields.Selection(related="slip_id.state", store=True)
    show_on_slip = fields.Boolean(related="component_id.show_on_slip")
    taxable = fields.Boolean(related="component_id.taxable", store=True)
    tax_deductible = fields.Boolean(related="component_id.tax_deductible", store=True)


class AtheraPayslipWorked(models.Model):
    _name = "athera.payslip.worked"
    _description = "Payslip Worked Days"
    _order = "slip_id, id"

    slip_id = fields.Many2one("athera.payslip", required=True, ondelete="cascade", index=True)
    code = fields.Char(required=True)
    name = fields.Char(required=True)
    days = fields.Float(digits=(16, 2))


class AtheraPayslipInput(models.Model):
    _name = "athera.payslip.input"
    _description = "Payslip Input"
    _order = "slip_id, id"

    slip_id = fields.Many2one("athera.payslip", required=True, ondelete="cascade", index=True)
    component_id = fields.Many2one(
        "athera.payroll.component", required=True, domain=[("compute_mode", "=", "input")], ondelete="restrict"
    )
    description = fields.Char()
    amount = fields.Monetary(required=True)
    currency_id = fields.Many2one(related="slip_id.currency_id")
