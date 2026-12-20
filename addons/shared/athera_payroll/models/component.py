from odoo import api, fields, models
from odoo.exceptions import ValidationError

KINDS = [
    ("earning", "Earning"),
    ("deduction", "Deduction"),
    ("company", "Company Contribution"),
    ("info", "Information"),
]
MODES = [
    ("wage", "Contract Wage"),
    ("fixed", "Fixed Amount From Contract"),
    ("percent", "Percentage"),
    ("input", "Payslip Input"),
    ("system", "Computed By The System"),
]
BASES = [
    ("wage", "Contract Wage"),
    ("fixed_pay", "Wage + Fixed Allowances"),
    ("gross", "Earnings So Far"),
]


class AtheraPayrollComponent(models.Model):
    """One salary component: how its amount is found and where it is booked."""

    _name = "athera.payroll.component"
    _description = "Salary Component"
    _order = "sequence, id"

    name = fields.Char(required=True, translate=True)
    code = fields.Char(required=True, help="Short unique code, used by the localisation and in reports.")
    sequence = fields.Integer(default=100, help="Components are computed in this order.")
    active = fields.Boolean(default=True)
    company_id = fields.Many2one("res.company", help="Empty: shared by every company.")
    kind = fields.Selection(KINDS, required=True, default="earning")
    compute_mode = fields.Selection(MODES, string="Computation", required=True, default="fixed")
    percent = fields.Float(string="Percentage (%)", digits=(16, 4))
    percent_base = fields.Selection(BASES, string="Percentage Of", default="wage")
    system_code = fields.Char(help="Name of the rule a localisation module computes, e.g. pph21.")
    taxable = fields.Boolean(
        string="Taxable Income",
        help="Earnings and company contributions: count in the gross income for income tax. Deductions: lower it.",
    )
    tax_deductible = fields.Boolean(help="Deducted from the yearly gross income for income tax (e.g. pension).")
    bpjs_base = fields.Boolean(string="Social Security Base", help="Counts in the wage for social security.")
    fixed_allowance = fields.Boolean(
        help="Fixed pay: counts for the overtime, holiday allowance and unpaid leave base."
    )
    prorate = fields.Boolean(default=True, help="Joiners, leavers and raises in the month pay a share by working days.")
    show_on_slip = fields.Boolean(string="Show On Payslip", default=True)
    debit_account_id = fields.Many2one("account.account", company_dependent=True)
    credit_account_id = fields.Many2one("account.account", company_dependent=True)
    partner_id = fields.Many2one(
        "res.partner", string="Payable To", help="Partner on the credit line, e.g. the tax office."
    )
    note = fields.Text(translate=True)

    _code_company_unique = models.UniqueIndex("(code, COALESCE(company_id, 0))", "The code must be unique.")

    @api.constrains("compute_mode", "percent_base", "system_code")
    def _check_mode(self):
        for rec in self:
            if rec.compute_mode == "percent" and not rec.percent_base:
                raise ValidationError(self.env._("A percentage needs a base."))
            if rec.compute_mode == "system" and not rec.system_code:
                raise ValidationError(self.env._("A computed component needs a system code."))


class AtheraPayrollStructure(models.Model):
    """The components a payslip computes, for one structure type."""

    _name = "athera.payroll.structure"
    _description = "Salary Structure"
    _order = "name"

    name = fields.Char(required=True, translate=True)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one("res.company")
    run_type = fields.Selection(
        [("monthly", "Monthly"), ("thr", "Holiday Allowance")], required=True, default="monthly"
    )
    structure_type_id = fields.Many2one("hr.payroll.structure.type", help="CE salary structure type of the contracts.")
    component_ids = fields.Many2many("athera.payroll.component", string="Components")
    component_count = fields.Integer(compute="_compute_component_count")

    @api.depends("component_ids")
    def _compute_component_count(self):
        for rec in self:
            rec.component_count = len(rec.component_ids)


class AtheraPayrollAllowance(models.Model):
    """A fixed amount of one component for one contract version (e.g. position allowance)."""

    _name = "athera.payroll.allowance"
    _description = "Contract Allowance"
    _order = "version_id, sequence, id"

    version_id = fields.Many2one("hr.version", required=True, ondelete="cascade", index=True)
    component_id = fields.Many2one(
        "athera.payroll.component", required=True, domain=[("compute_mode", "=", "fixed")], ondelete="restrict"
    )
    sequence = fields.Integer(related="component_id.sequence")
    amount = fields.Monetary(required=True, currency_field="currency_id")
    currency_id = fields.Many2one(related="version_id.currency_id")
