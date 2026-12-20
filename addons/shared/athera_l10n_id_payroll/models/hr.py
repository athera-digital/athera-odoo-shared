from odoo import api, fields, models

GROUPS = "athera_payroll.group_officer"
PTKP = [
    ("TK0", "TK/0"),
    ("TK1", "TK/1"),
    ("TK2", "TK/2"),
    ("TK3", "TK/3"),
    ("K0", "K/0"),
    ("K1", "K/1"),
    ("K2", "K/2"),
    ("K3", "K/3"),
]
TER_CATEGORY = {"TK0": "a", "TK1": "a", "K0": "a", "TK2": "b", "TK3": "b", "K1": "b", "K2": "b", "K3": "c"}


class HrVersion(models.Model):
    _inherit = "hr.version"

    athera_tax_category = fields.Selection(
        [
            ("permanent", "Permanent Employee"),
            ("nonpermanent_monthly", "Non-permanent, Paid Monthly"),
            ("nonpermanent_daily", "Non-permanent, Paid Daily"),
        ],
        string="Tax Category",
        default="permanent",
        groups=GROUPS,
        tracking=True,
    )
    athera_ptkp = fields.Selection(
        PTKP,
        string="PTKP Status",
        compute="_compute_athera_ptkp",
        store=True,
        readonly=False,
        groups=GROUPS,
        tracking=True,
        help="Proposed from marital status and dependent children (max 3); the status at the start of the year counts.",
    )
    athera_tax_method = fields.Selection(
        [("gross", "Gross (employee bears the tax)"), ("grossup", "Gross-up (company pays a tax allowance)")],
        string="Tax Method",
        default="gross",
        groups=GROUPS,
        tracking=True,
    )
    athera_nik_invalid = fields.Boolean(
        string="NIK Not Validated", groups=GROUPS, help="The NIK is not valid at the tax office: 20 % higher PPh 21."
    )
    athera_daily_wage = fields.Monetary(string="Daily Wage", groups=GROUPS, tracking=True)
    athera_bpjs_tk = fields.Boolean(string="BPJS Ketenagakerjaan", default=True, groups=GROUPS)
    athera_bpjs_tk_number = fields.Char(string="BPJS TK Number", groups=GROUPS)
    athera_bpjs_jp = fields.Boolean(string="Pension (JP)", default=True, groups=GROUPS)
    athera_bpjs_kes = fields.Boolean(string="BPJS Kesehatan", default=True, groups=GROUPS)
    athera_bpjs_kes_number = fields.Char(string="BPJS Kesehatan Number", groups=GROUPS)
    athera_kes_extra_members = fields.Integer(
        string="Extra Family Members (BPJS Kesehatan)", groups=GROUPS, help="Each adds 1 % paid by the employee."
    )
    athera_no_overtime = fields.Boolean(string="No Overtime Pay", groups=GROUPS, help="E.g. managerial positions.")

    @api.depends("marital", "children")
    def _compute_athera_ptkp(self):
        for rec in self:
            prefix = "K" if rec.marital == "married" else "TK"
            rec.athera_ptkp = f"{prefix}{min(rec.children or 0, 3)}"

    def _athera_ter_table(self):
        self.ensure_one()
        return "ter_" + TER_CATEGORY[self.athera_ptkp or "TK0"]


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    athera_religion = fields.Selection(
        [
            ("islam", "Islam"),
            ("kristen", "Christian (Protestant)"),
            ("katolik", "Catholic"),
            ("hindu", "Hindu"),
            ("buddha", "Buddhist"),
            ("konghucu", "Confucian"),
            ("other", "Other"),
        ],
        string="Religion (THR)",
        groups="hr.group_hr_user",
        help="Only used to pick the holiday of the holiday allowance (THR).",
    )
