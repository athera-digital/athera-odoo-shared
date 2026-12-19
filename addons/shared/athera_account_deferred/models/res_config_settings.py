from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    athera_deferred_revenue_account_id = fields.Many2one(
        related="company_id.athera_deferred_revenue_account_id", readonly=False
    )
    athera_deferred_expense_account_id = fields.Many2one(
        related="company_id.athera_deferred_expense_account_id", readonly=False
    )
    athera_deferred_journal_id = fields.Many2one(related="company_id.athera_deferred_journal_id", readonly=False)
    athera_deferred_method = fields.Selection(related="company_id.athera_deferred_method", readonly=False)
