from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    athera_plt_estate = fields.Char(string="Estate Name")
    athera_plt_daily_rate = fields.Monetary(
        string="Field Labour Rate per HK", help="Estimate of one working day (HK), for the cost-per-block report only."
    )
    athera_plt_material_account_id = fields.Many2one(
        "account.account", string="Field Material Expense Account", help="Booked when material is issued to a block."
    )
    athera_plt_tbm_account_id = fields.Many2one("account.account", string="Immature Plantation (TBM) Account")
    athera_plt_tbm_contra_account_id = fields.Many2one(
        "account.account",
        string="Capitalised TBM Cost Account",
        help="Contra-expense credited when the period cost of an immature block is capitalised.",
    )
    athera_plt_advance_account_id = fields.Many2one(
        "account.account",
        string="Farmer Advance Account",
        help="Current asset (not receivable): it is credited on the farmer's vendor bill.",
    )
    athera_plt_pph22_collector = fields.Boolean(
        string="PPh 22 Collector (Plantation Produce)",
        help="Only industries and exporters buying unprocessed produce for their own industry or export collect "
        "PPh 22 (PMK 51/2025). An estate that resells TBS to a mill does not.",
    )
    athera_plt_pph22_rate = fields.Float(string="PPh 22 Rate (%)", default=0.25, digits=(16, 2))
    athera_plt_pph22_threshold = fields.Monetary(
        string="PPh 22 Threshold per Month", default=20000000, help="Purchases up to this amount per month are exempt."
    )
    athera_plt_pph22_account_id = fields.Many2one("account.account", string="PPh 22 Payable Account")
