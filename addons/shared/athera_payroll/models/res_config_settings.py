from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    athera_payroll_journal_id = fields.Many2one(related="company_id.athera_payroll_journal_id", readonly=False)
    athera_payroll_payable_account_id = fields.Many2one(
        related="company_id.athera_payroll_payable_account_id", readonly=False
    )
