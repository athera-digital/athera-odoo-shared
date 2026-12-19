from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    athera_barcode_users_apply = fields.Boolean(
        string="Users May Apply Counts",
        help="Inventory users (not only administrators) may apply the stock counts they scanned.",
    )


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    athera_barcode_users_apply = fields.Boolean(related="company_id.athera_barcode_users_apply", readonly=False)
