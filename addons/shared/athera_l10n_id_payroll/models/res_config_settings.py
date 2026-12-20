from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    athera_jkk_class = fields.Selection(related="company_id.athera_jkk_class", readonly=False)
    athera_bpjs_kes_floor = fields.Monetary(related="company_id.athera_bpjs_kes_floor", readonly=False)
    athera_pph21_dtp = fields.Boolean(related="company_id.athera_pph21_dtp", readonly=False)

    def action_athera_id_payroll_setup(self):
        self.company_id._athera_id_payroll_setup()
        return True
