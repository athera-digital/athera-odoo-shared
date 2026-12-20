from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import UserError


class AtheraThrWizard(models.TransientModel):
    """Create and compute a holiday allowance (THR) run."""

    _name = "athera.thr.wizard"
    _description = "Compute Holiday Allowance"

    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    holiday_date = fields.Date(required=True)
    payment_date = fields.Date(
        compute="_compute_payment_date", store=True, readonly=False, required=True, precompute=True
    )
    religion = fields.Selection(selection="_selection_religion", help="Empty: every employee.")
    department_ids = fields.Many2many("hr.department", string="Departments")
    structure_id = fields.Many2one(
        "athera.payroll.structure",
        required=True,
        domain="[('run_type', '=', 'thr')]",
        default=lambda self: self.env.ref("athera_l10n_id_payroll.structure_thr", raise_if_not_found=False),
    )

    def _selection_religion(self):
        return self.env["hr.employee"]._fields["athera_religion"].selection

    @api.depends("holiday_date")
    def _compute_payment_date(self):
        for rec in self:
            if rec.holiday_date:
                rec.payment_date = rec.holiday_date - relativedelta(days=7)

    def action_create(self):
        self.ensure_one()
        domain = [("company_id", "=", self.company_id.id)]
        if self.religion:
            domain.append(("athera_religion", "=", self.religion))
        if self.department_ids:
            domain.append(("department_id", "in", self.department_ids.ids))
        employees = self.env["hr.employee"].search(domain)
        eligible = self.env["hr.employee"]
        for employee in employees:
            version = employee._get_version(self.holiday_date).sudo()
            if version.contract_date_start and version._is_in_contract(self.holiday_date):
                months = self.env["athera.payslip"]._athera_thr_months(version, self.holiday_date)
                if months >= 1:
                    eligible |= employee
        if not eligible:
            raise UserError(self.env._("No employee has one month of service or more on the holiday date."))
        month = self.payment_date.replace(day=1)
        run = self.env["athera.payroll.run"].create(
            {
                "company_id": self.company_id.id,
                "run_type": "thr",
                "date_from": month,
                "date_to": month + relativedelta(day=31),
                "payment_date": self.payment_date,
                "athera_holiday_date": self.holiday_date,
                "structure_id": self.structure_id.id,
            }
        )
        self.env["athera.payslip"].create([{"run_id": run.id, "employee_id": e.id} for e in eligible])
        run.action_compute()
        return {"type": "ir.actions.act_window", "res_model": run._name, "res_id": run.id, "view_mode": "form"}
