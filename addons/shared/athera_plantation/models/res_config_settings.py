from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    athera_plt_estate = fields.Char(related="company_id.athera_plt_estate", readonly=False)
    athera_plt_daily_rate = fields.Monetary(related="company_id.athera_plt_daily_rate", readonly=False)
    athera_plt_material_account_id = fields.Many2one(
        related="company_id.athera_plt_material_account_id", readonly=False
    )
    athera_plt_tbm_account_id = fields.Many2one(related="company_id.athera_plt_tbm_account_id", readonly=False)
    athera_plt_tbm_contra_account_id = fields.Many2one(
        related="company_id.athera_plt_tbm_contra_account_id", readonly=False
    )
    athera_plt_advance_account_id = fields.Many2one(related="company_id.athera_plt_advance_account_id", readonly=False)
    athera_plt_pph22_collector = fields.Boolean(related="company_id.athera_plt_pph22_collector", readonly=False)
    athera_plt_pph22_rate = fields.Float(related="company_id.athera_plt_pph22_rate", readonly=False)
    athera_plt_pph22_threshold = fields.Monetary(related="company_id.athera_plt_pph22_threshold", readonly=False)
    athera_plt_pph22_account_id = fields.Many2one(related="company_id.athera_plt_pph22_account_id", readonly=False)
