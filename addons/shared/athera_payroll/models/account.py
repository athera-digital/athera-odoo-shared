from odoo import fields, models


class AccountMove(models.Model):
    _inherit = "account.move"

    athera_payroll_run_id = fields.Many2one("athera.payroll.run", string="Payroll Run", readonly=True, copy=False)
