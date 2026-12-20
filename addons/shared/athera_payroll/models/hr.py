from odoo import api, fields, models

PAYROLL_GROUPS = "athera_payroll.group_officer"


class HrVersion(models.Model):
    _inherit = "hr.version"

    athera_structure_id = fields.Many2one(
        "athera.payroll.structure",
        string="Salary Structure",
        domain="[('run_type', '=', 'monthly'), ('company_id', 'in', [company_id, False])]",
        groups=PAYROLL_GROUPS,
        tracking=True,
    )
    athera_allowance_ids = fields.One2many(
        "athera.payroll.allowance", "version_id", string="Fixed Allowances", copy=True, groups=PAYROLL_GROUPS
    )

    @api.onchange("structure_type_id")
    def _onchange_athera_structure_type(self):
        if self.structure_type_id and not self.athera_structure_id:
            self.athera_structure_id = self.env["athera.payroll.structure"].search(
                [("structure_type_id", "=", self.structure_type_id.id), ("run_type", "=", "monthly")], limit=1
            )

    def _athera_fixed_pay(self):
        """Contract wage + fixed allowances flagged as fixed pay (overtime / THR / unpaid leave base)."""
        self.ensure_one()
        return self.wage + sum(self.athera_allowance_ids.filtered("component_id.fixed_allowance").mapped("amount"))


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    athera_payslip_ids = fields.One2many("athera.payslip", "employee_id", groups=PAYROLL_GROUPS)

    @api.model_create_multi
    def create(self, vals_list):
        # One2many values of the delegated hr.version would be applied twice (version create + employee create)
        allowances = [vals.pop("athera_allowance_ids", None) for vals in vals_list]
        employees = super().create(vals_list)
        for employee, commands in zip(employees, allowances, strict=True):
            if commands:
                employee.version_id.athera_allowance_ids = commands
        return employees

    athera_payslip_count = fields.Integer(compute="_compute_athera_payslip_count", groups=PAYROLL_GROUPS)

    def _compute_athera_payslip_count(self):
        counts = dict(
            self.env["athera.payslip"]._read_group([("employee_id", "in", self.ids)], ["employee_id"], ["__count"])
        )
        for rec in self:
            rec.athera_payslip_count = counts.get(rec, 0)

    def action_athera_payslips(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id("athera_payroll.action_payslips")
        action["domain"] = [("employee_id", "=", self.id)]
        action["context"] = {"default_employee_id": self.id}
        return action


class HrDepartment(models.Model):
    _inherit = "hr.department"

    athera_analytic_account_id = fields.Many2one(
        "account.analytic.account",
        string="Payroll Analytic Account",
        groups=PAYROLL_GROUPS,
        help="Salary costs of this department are booked on this analytic account.",
    )
